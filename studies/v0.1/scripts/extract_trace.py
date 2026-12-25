"""Reduce the SemiAnalysis Claude Code traces to numeric routing features.

Input: traces.jsonl of semianalysisai/cc-traces-weka-with-subagents-060526
(Apache-2.0) at the pinned revision. Output: one CSV row per model request.
Block ids are chained, so a block seen before implies its whole prefix was
seen: `lcp` is the leading run already seen in the session and `parent` the
latest earlier request holding that run. No text exists in the source.
"""
import csv, gzip, hashlib, json, multiprocessing as mp, sys

SHA = "954157040cbae47fef3bec70532bdb3406c75ed894e207e502461d70fa06639c"
COLS = ["session", "stream", "idx", "t", "dur", "tokens_in", "tokens_out", "parent", "lcp", "model"]


def flatten(d):
    rows = []
    for r in d["requests"]:
        inner = r.get("requests")
        if inner is not None:
            sid = str(r.get("agent_id") or r.get("id") or f"sub{len(rows)}")
            for q in inner:
                rows.append((sid, q))
        else:
            rows.append(("main", r))
    return rows


def one(line):
    d = json.loads(line)
    bs = d["block_size"]
    rows = flatten(d)
    # Inner request times may be relative to their group; keep file order if absent.
    rows = [r for r in rows if r[1].get("hash_ids") is not None]
    rows.sort(key=lambda r: r[1]["t"])
    owner, out = {}, []
    for i, (stream, r) in enumerate(rows):
        ids = r["hash_ids"]
        n = 0
        for h in ids:
            if h not in owner:
                break
            n += 1
        parent = owner[ids[n - 1]] if n else -1
        out.append([d["id"], stream, i, r["t"], r.get("api_time", 0), r["in"], r["out"],
                    parent, min(n * bs, r["in"]), r["model"]])
        for h in ids:
            owner[h] = i
    return out


def main(src, dst):
    h = hashlib.sha256()
    with open(src, "rb") as f:
        while b := f.read(1 << 24):
            h.update(b)
    if h.hexdigest() != SHA:
        sys.exit(f"unexpected trace hash {h.hexdigest()}")
    with open(src) as f, mp.Pool(6) as pool, gzip.GzipFile(dst, "wb", mtime=0) as gz:
        import io
        text = io.TextIOWrapper(gz, newline="")
        w = csv.writer(text, lineterminator="\n")
        w.writerow(COLS)
        n = 0
        for rows in pool.imap(one, f, chunksize=4):
            w.writerows(rows)
            n += len(rows)
        text.flush()
    print("requests", n)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
