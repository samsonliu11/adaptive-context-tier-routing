"""Read the usage columns of ten evenly spaced AgentLogs parts.

Only the listed numeric columns are requested, by HTTP range; no prompt,
answer or tool text is downloaded. A session is one developer request to a
cloud agent, so it is one tool loop.
"""
import csv, gzip, io, json, os, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).parent))
import parse

REPO = "risenlab/agentlogs"
SHA = json.loads((Path(__file__).parent / "revisions.json").read_text())[REPO]
BASE = f"https://huggingface.co/datasets/{REPO}/resolve/{SHA}/"
PARTS = [25 + 50 * k for k in range(10)]
U = "data.usage."
COLUMNS = ["session.id", "entry_index", "data.created", "data.model", "data.agentId", "data.role", U + "prompt_tokens", U + "completion_tokens",
           U + "prompt_tokens_details.cached_tokens"]


class Remote(io.RawIOBase):
    def __init__(self, url):
        self.url, self.pos, self.got = url, 0, 0
        with self.open(0, 0) as r:
            self.size = int(r.headers["Content-Range"].split("/")[1])

    def open(self, a, b):
        return urllib.request.urlopen(urllib.request.Request(self.url, headers={"User-Agent": "dataset-fetch/1", "Range": f"bytes={a}-{b}"}), timeout=120)

    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos

    def seek(self, offset, whence=0):
        self.pos = [0, self.pos, self.size][whence] + offset
        return self.pos

    def read(self, n=-1):
        n = self.size - self.pos if n < 0 else min(n, self.size - self.pos)
        if n <= 0:
            return b""
        with self.open(self.pos, self.pos + n - 1) as r:
            body = r.read()
        self.pos += len(body)
        self.got += len(body)
        return body


def repos():
    """Session id to repository id."""
    out = {}
    for k in range(3):
        f = pq.ParquetFile(Remote(BASE + f"agent_sessions/part_{k:05}_of_00003.parquet"))
        repo = next(c for c in ("repository.id", "repository.full_name", "task.id") if any(f.metadata.row_group(0).column(i).path_in_schema == c for i in range(f.metadata.num_columns)))
        t = f.read(columns=["id", repo]).flatten()
        out.update(zip(t.column(0).to_pylist(), map(str, t.column(1).to_pylist())))
    return out


def part(k, repo, out):
    dst = out / f"part_{k:05}.csv.gz"
    if dst.exists():
        return f"{k} kept"
    src = Remote(BASE + f"agent_session_logs/part_{k:05}_of_00505.parquet")
    f = pq.ParquetFile(src, pre_buffer=False)
    sessions, order = {}, []
    for g in range(f.num_row_groups):
        t = f.read_row_group(g, columns=COLUMNS).flatten()
        while any(str(c.type).startswith("struct") for c in t.columns):
            t = t.flatten()
        d = {n: t.column(n).to_pylist() for n in t.column_names}
        for i, sid in enumerate(d["session.id"]):
            if sid not in sessions:
                sessions[sid] = []
                order.append(sid)
            tin = d[U + "prompt_tokens"][i]
            if tin:
                sessions[sid].append((d["entry_index"][i], d["data.created"][i], tin, d[U + "completion_tokens"][i] or 0,
                                      d[U + "prompt_tokens_details.cached_tokens"][i] or 0, d["data.model"][i] or "", d["data.agentId"][i]))
    rows = []
    for sid in order[1:-1]:  # the first and last may continue in another part
        s = parse.Session(str(sid), parse.hid(repo.get(sid, str(sid))))
        for index, at, tin, out_, cached, model, agent in sorted(sessions[sid], key=lambda r: r[0]):
            if agent or at is None:  # a subagent's call has a history of its own
                continue
            s.request(index, at.timestamp(), tin, out_, cached, 0, model)
        rows += s.rows
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    tmp = dst.with_suffix(".tmp")
    with gzip.GzipFile(tmp, "wb", mtime=0) as z:
        z.write(buf.getvalue().encode())
    os.replace(tmp, dst)
    return f"part {k}: {len(rows)} requests, {len(order) - 2} sessions, {src.got / 1e6:.1f} of {src.size / 1e6:.0f} MB read"


if __name__ == "__main__":
    out = Path(__file__).parent / "raw" / "agentlogs"
    out.mkdir(parents=True, exist_ok=True)
    names = repos()
    print(len(names), "sessions known", flush=True)
    with ThreadPoolExecutor(3) as pool:
        for line in pool.map(lambda k: part(k, names, out), PARTS):
            print(line, flush=True)
