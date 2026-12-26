"""Read the SWE-chat session table: which repository, owner and developer.

Identifiers are hashed at once; no name, path or text is stored.
"""
import csv, json, sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).parent))
import fetch, parse
from fetch_agentlogs import Remote

REPO = "cfahlgren1/SWE-chat"
COLUMNS = ["session_id", "repo_id", "owner_id", "user_id", "created_at", "agent", "content_hash", "session_success"]

if __name__ == "__main__":
    src = Remote(f"{fetch.HUB}/datasets/{REPO}/resolve/{fetch.REVISIONS[REPO]}/sessions.parquet")
    t = pq.ParquetFile(src).read(columns=COLUMNS)
    t = t.set_column(4, "created_at", t["created_at"].cast(pa.timestamp("s", tz="UTC"), safe=False))
    out = Path(__file__).parent / "raw" / "swechat_sessions.csv"
    with open(out, "w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["session", "repo", "owner", "user", "created", "agent", "content", "success"])
        for r in sorted(t.to_pylist(), key=lambda r: r["session_id"]):
            h = lambda k: parse.hid(r[k]) if r[k] else ""
            w.writerow([h("session_id"), h("repo_id"), h("owner_id"), h("user_id"), r["created_at"].strftime("%Y-%m-%dT%H:%M:%SZ") if r["created_at"] else "",
                        r["agent"], h("content_hash"), r["session_success"] or ""])
    print(t.num_rows, "sessions")
