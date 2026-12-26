"""Download session logs from Hugging Face, keep only their numeric rows.

Usage: fetch.py swechat|pi. Resumes where it stopped: one row file per log
in datasets/raw/<name>/. Each log is hashed, compared with the hash the hub
states and with any earlier download, reduced in memory and dropped.
"""
import csv, hashlib, io, json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import parse

HUB = "https://huggingface.co"
# Pinned revisions, all read on 2026-12-25.
SOURCES = {
    "swechat": [("cfahlgren1/SWE-chat", "traces/")],
    "pi": [(f"thomasmustier/{n}-sessions", "") for n in
           ("pi-mono", "pi-for-excel", "pi-extensions", "pine-of-glass", "pinet", "pi-nes", "clean-slides", "economist-tui")]
          + [("dacorvo/transformers-coding-session-pi-traces", ""), ("moikapy/0xKobolds", "")],
}
REVISIONS = json.loads((Path(__file__).parent / "revisions.json").read_text())


def pause(e):
    """Seconds until the hub's request quota renews, as its header states."""
    found = re.search(r"\bt=(\d+)", e.headers.get("RateLimit") or "")
    return int(found.group(1)) + 2 if found else int(e.headers.get("Retry-After") or 60)


def get(url, tries=6):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "dataset-fetch/1"}), timeout=120) as r:
                return r.read(), r.headers.get("Link")
        except Exception as e:
            if k == tries - 1:
                raise
            time.sleep(pause(e) if getattr(e, "code", 0) == 429 else 1 + k)


def files(repo):
    url, out = f"{HUB}/api/datasets/{repo}/tree/{REVISIONS[repo]}?recursive=true&limit=1000", []
    while url:
        body, link = get(url)
        out += [x for x in json.loads(body) if x["type"] == "file"]
        url = link.split("<")[1].split(">")[0] if link and 'rel="next"' in link else None
    return out


def head(path):
    with open(path) as f:
        return json.loads(f.readline())


def one(job):
    repo, path, dst, want = job
    body, _ = get(f"{HUB}/datasets/{repo}/resolve/{REVISIONS[repo]}/{urllib.request.quote(path)}")
    digest = hashlib.sha256(body).hexdigest()
    blob = want[1] or hashlib.sha1(b"blob %d\0" % len(body) + body).hexdigest()
    if len(body) != want[2] or (digest if want[1] else blob) != (want[1] or want[0]) or dst.exists() and head(dst)["sha256"] != digest:
        raise ValueError(f"hash differs: {dst.name}")
    rows, info = parse.parse(body.decode("utf-8", "replace"), path.rsplit("/", 1)[-1].removesuffix(".jsonl"), parse.hid(repo))
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    tmp = dst.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(repo=repo, path=path, sha256=digest, bytes=len(body), rows=len(rows), **info)) + "\n" + buf.getvalue())
    os.replace(tmp, dst)
    return len(body)


def main(name):
    out = Path(__file__).parent / "raw" / name
    out.mkdir(parents=True, exist_ok=True)
    jobs = []
    for repo, prefix in SOURCES[name]:
        for f in files(repo):
            if f["path"].startswith(prefix) and f["path"].endswith(".jsonl"):
                dst = out / (parse.hid(repo + "/" + f["path"]) + ".csv")
                if not dst.exists() or "empty" not in head(dst):
                    jobs.append((repo, f["path"], dst, (f["oid"], (f.get("lfs") or {}).get("oid"), f["size"])))
    print(name, len(jobs), "logs to fetch", flush=True)
    done = size = failed = 0
    with ThreadPoolExecutor(6) as pool:
        for f in as_completed([pool.submit(one, j) for j in jobs]):
            try:
                size += f.result()
                done += 1
            except Exception as e:
                failed += 1
                print("failed", type(e).__name__, e, flush=True)
            if done % 250 == 0:
                print(done, f"{size / 1e6:.0f} MB", time.strftime("%H:%M:%S"), flush=True)
    print("done", done, "failed", failed, flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
