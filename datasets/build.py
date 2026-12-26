"""Clean the fetched rows, assign splits, and write the feature files.

Usage: build.py count|write. `count` prints dates and group sizes only, which
is all that the split rule was chosen on. Identifiers in the output are
sequence numbers; the mapping to hashed names stays in datasets/raw.
"""
import collections, csv, gzip, hashlib, io, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import parse

HERE = Path(__file__).parent
RAW = HERE / "raw"
C = {n: i for i, n in enumerate(parse.COLS)}
# Chosen among 464 seeds, cutoffs and shares on group counts, set sizes and
# dates alone, so that no repository group dominates a set.
SPLIT_SEED = "actr-split-v19"
CUTOFF = "2026-03-11"  # train and dev end before this day, validation and test begin on it
SHARES = [("train", .40), ("dev", .55), ("validation", .70), ("test", 1.01)]
OUT = ["session", "group", "split", "idx", "t", "dur", "tokens_in", "tokens_out", "out_recorded", "cached", "written", "hour_cache", "lcp", "start",
       "compact", "pre", "results", "fails", "chars", "interrupted", "reads", "again", "rebuilt", "rebuilt_chars", "model", "day"]


def load(name):
    """Sessions as (meta, rows) in file-name order."""
    out = []
    if name == "agentlogs":
        by = collections.OrderedDict()
        for p in sorted((RAW / name).glob("*.csv.gz")):
            for r in csv.reader(gzip.open(p, "rt")):
                by.setdefault(r[0], []).append(r + ["", 0, 0, 0, 0, 0])
        out = [(dict(sha256=k, rows=len(v), events=[], bad=0, empty=0, lines=0, format="agentlogs", sidechain=0, bytes=0), v) for k, v in by.items()]
    else:
        for p in sorted((RAW / name).glob("*.csv")):
            with open(p) as f:
                meta = json.loads(f.readline())
                out.append((meta, list(csv.reader(f))))
    for meta, rows in out:
        for r in rows:
            for k in ("idx", "tokens_in", "tokens_out", "cached", "written", "start", "compact", "pre", "results", "fails", "chars", "interrupted",
                      "hour_cache", "reads", "again", "rebuilt", "rebuilt_chars"):
                r[C[k]] = int(r[C[k]])
            r[C["t"]], r[C["dur"]] = float(r[C["t"]]), float(r[C["dur"]])
        meta["name"] = parse.hid(meta["path"].rsplit("/", 1)[-1].removesuffix(".jsonl")) if "path" in meta else meta["sha256"]
        meta["day"] = rows[0][C["day"]] if rows else ""
    return out


def groups(table):
    """Connected repositories, owners and developers."""
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for r in table:
        for k in ("owner", "user"):
            if r[k]:
                a, b = find((k, r[k])), find(("repo", r["repo"]))
                if a != b:
                    parent[max(a, b)] = min(a, b)
    return {r["session"]: parse.hid("|".join(find(("repo", r["repo"])))) for r in table}


def clean(name, sessions, group):
    """Drops empty logs, copies of logs, and requests copied from another session."""
    n = collections.Counter(logs=len(sessions), bytes=sum(m["bytes"] for m, _ in sessions), lines=sum(m["lines"] for m, _ in sessions),
                            malformed_lines=sum(m["bad"] for m, _ in sessions), answers_without_usage=sum(m["empty"] for m, _ in sessions),
                            requests_parsed=sum(len(r) for _, r in sessions))
    seen_log, seen_call, seen_run, out = set(), {}, set(), []
    for meta, rows in sorted(sessions, key=lambda s: (s[0]["day"], s[0]["name"])):
        if not rows:
            n["logs_without_requests"] += 1
            continue
        if meta["sha256"] in seen_log:
            n["duplicate_logs"] += 1
            n["duplicate_requests"] += len(rows)
            continue
        seen_log.add(meta["sha256"])
        keep = []
        prints = [(r[C["tokens_in"]], r[C["tokens_out"]], r[C["cached"]], r[C["written"]], r[C["model"]]) for r in rows]
        for i, r in enumerate(rows):
            # Without a message id, three equal requests in a row are a copy.
            key = r[C["call"]] or (tuple(prints[max(0, i - 2):i + 1]) if name != "agentlogs" and i >= 2 else None)
            if key and seen_call.get(key, meta["name"]) != meta["name"]:
                n["copied_requests"] += 1
                continue
            if key:
                seen_call[key] = meta["name"]
            keep.append(r)
        if len(keep) < len(rows):
            n["sessions_with_copies"] += 1
        if not keep:
            n["logs_of_copies_only"] += 1
            continue
        back = sum(b[C["t"]] < a[C["t"]] for a, b in zip(keep, keep[1:]))
        n["requests_out_of_time_order"] += back
        keep.sort(key=lambda r: (r[C["t"]], r[C["idx"]]))
        shift = {r[C["idx"]]: i for i, r in enumerate(keep)}
        keep[0][C["start"]] = 1
        meta["events"] = [dict(e, next=shift[e["next"]]) for e in meta["events"] if e["next"] in shift]
        meta["group"] = group(meta, keep)
        out.append((meta, keep))
    n["sessions"], n["requests"] = len(out), sum(len(r) for _, r in out)
    return out, n


def repair(rows, exact):
    """Shared prefixes, and output tokens where the log only has partial counts."""
    lcp, out = [], []
    for i, r in enumerate(rows):
        tin, cached = r[C["tokens_in"]], r[C["cached"]]
        if i == 0:
            shared = 0
        else:
            p = rows[i - 1]
            before = p[C["tokens_in"]]
            broke = p[C["model"]] == r[C["model"]] and r[C["t"]] - p[C["t"]] - p[C["dur"]] < 240 and cached * 2 < before
            shared = min(cached, before, tin) if r[C["compact"]] or tin < before or broke else before
        lcp.append(shared)
        got = r[C["tokens_out"]]
        if not exact and i + 1 < len(rows) and not rows[i + 1][C["compact"]]:
            grown = rows[i + 1][C["tokens_in"]] - tin - rows[i + 1][C["chars"]] / 3.5
            got = int(max(got, min(grown, max(60, 100 * r[C["dur"]]))))
        out.append(got)
    return lcp, out


def assign(sessions):
    """Whole groups in a seeded order fill the shares; dates then cut them."""
    size = collections.Counter(m["group"] for m, _ in sessions)
    order = sorted(size, key=lambda g: hashlib.sha256(f"{SPLIT_SEED}/{g}".encode()).hexdigest())
    total, run, where = sum(size.values()), 0, {}
    for g in order:
        where[g] = next(s for s, upto in SHARES if (run + size[g] / 2) / total < upto)
        run += size[g]
    for m, _ in sessions:
        s, late = where[m["group"]], m["day"] >= CUTOFF
        m["split"] = {("train", True): "test-later", ("dev", True): "test-later", ("validation", False): "unused", ("test", False): "test-early"}.get((s, late), s)


def trim(sessions, n):
    """Ends train and dev sessions at the cutoff."""
    for m, rows in sessions:
        if m["split"] in ("train", "dev"):
            keep = [r for r in rows if r[C["day"]] < CUTOFF]
            n["requests_after_cutoff"] += len(rows) - len(keep)
            rows[:] = keep
            m["events"] = [e for e in m["events"] if e["next"] < len(keep)]


def table():
    return list(csv.DictReader(open(RAW / "swechat_sessions.csv")))


def everything():
    t = table()
    g = groups(t)
    yield "swechat", *clean("swechat", load("swechat"), lambda m, r: g.get(m["name"], "unmapped-" + m["name"]))
    yield "pi", *clean("pi", load("pi"), lambda m, r: parse.hid(m["repo"]))
    yield "agentlogs", *clean("agentlogs", load("agentlogs"), lambda m, r: r[0][C["cluster"]])


def count():
    for name, sessions, n in everything():
        print(name, dict(n))
        print("  half-months", sorted(collections.Counter(m["day"][:7] + ("a" if m["day"][8:] < "15" else "b") for m, _ in sessions).items()))
        if name == "swechat":
            assign(sessions)
            for s in sorted({m["split"] for m, _ in sessions}):
                part = [(m, r) for m, r in sessions if m["split"] == s]
                print("  ", s, "groups", len({m["group"] for m, _ in part}), "sessions", len(part), "requests", sum(len(r) for _, r in part))


def totals(part, repo):
    """The figures the report lists for a set of sessions."""
    t = collections.Counter(groups=len({m["group"] for m, _ in part}), repositories=len({repo(m) for m, _ in part}), sessions=len(part))
    for m, rows in part:
        for r in rows:
            t["requests"] += 1
            for k in ("tokens_in", "tokens_out", "cached", "results", "fails", "start"):
                t[{"start": "instructions", "results": "tool_results", "fails": "failed_tool_results"}.get(k, k)] += r[C[k]]
            t["requests_after_a_failure"] += r[C["fails"]] > 0
            t["tokens_out_repaired"] += r[-1]
        for e in m["events"]:
            t[{"compact": f"compactions_{['', 'automatic', 'manual'][e['why']]}"}[e["kind"]] if e["kind"] == "compact" else f"errors_{e['why']}"] += 1
        t["tool_result_clearings"] += sum(r[C["compact"]] == 3 for r in rows)
    return dict(sorted(t.items()))


def write():
    repo_of = {r["session"]: r["repo"] for r in table()}
    manifest = dict(split_rule=dict(seed=SPLIT_SEED, cutoff=CUTOFF, shares=SHARES), revisions=json.loads((HERE / "revisions.json").read_text()), sets={})
    feats = HERE / "features"
    feats.mkdir(exist_ok=True)
    events = [["dataset", "session", "group", "split", "kind", "why", "next", "loop", "wait", "pre", "summary_chars"]]
    for name, sessions, n in everything():
        if name == "swechat":
            assign(sessions)
            trim(sessions, n)
        else:
            for m, _ in sessions:
                m["split"] = "ood"
        gid, lines = {}, []
        sessions.sort(key=lambda s: hashlib.sha256(f"{SPLIT_SEED}/{s[0]['name']}".encode()).hexdigest())
        for k, (m, rows) in enumerate(sessions):
            sid, g = f"{name[0]}{k:05}", gid.setdefault(m["group"], f"{name[0]}g{len(gid):04}")
            m["id"] = sid
            lcp, out = repair(rows, exact=name != "swechat")
            for i, r in enumerate(rows):
                lines.append([sid, g, m["split"], i, r[C["t"]] - rows[0][C["t"]], r[C["dur"]], r[C["tokens_in"]], out[i], r[C["tokens_out"]], r[C["cached"]], r[C["written"]],
                              r[C["hour_cache"]], lcp[i], r[C["start"]], r[C["compact"]], r[C["pre"]], r[C["results"]], r[C["fails"]], r[C["chars"]], r[C["interrupted"]],
                              r[C["reads"]], r[C["again"]], r[C["rebuilt"]], r[C["rebuilt_chars"]], r[C["model"]], r[C["day"]]])
                r.append(out[i])
            events += [[name, sid, g, m["split"], e["kind"], e["why"], e["next"], e.get("loop", ""), e.get("wait", ""), e.get("pre", ""), e.get("summary", "")] for e in m["events"]]
        body = io.StringIO()
        w = csv.writer(body, lineterminator="\n")
        w.writerow(OUT)
        for l in lines:
            l[4] = round(l[4], 3)
            w.writerow(l)
        path = feats / f"{name}.csv.gz"
        with open(path, "wb") as f, gzip.GzipFile("", "wb", 9, f, mtime=0) as z:
            z.write(body.getvalue().encode())
        repo = (lambda m: repo_of[m["name"]]) if name == "swechat" else (lambda m: m["group"])
        manifest["sets"][name] = dict(cleaning=dict(n), all=totals(sessions, repo), splits={s: totals([x for x in sessions if x[0]["split"] == s], repo) for s in sorted({m["split"] for m, _ in sessions})},
                                      file=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest(), bytes=path.stat().st_size)
        with open(RAW / f"{name}_ids.csv", "w") as f:
            csv.writer(f, lineterminator="\n").writerows([["id", "name"]] + [[m["id"], m["name"]] for m, _ in sessions])
        print(name, "written", len(lines), flush=True)
    with open(HERE / "events.csv", "w") as f:
        csv.writer(f, lineterminator="\n").writerows(events)
    manifest["events_sha256"] = hashlib.sha256((HERE / "events.csv").read_bytes()).hexdigest()
    (HERE / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")


if __name__ == "__main__":
    {"count": count, "write": write}[sys.argv[1]]()
