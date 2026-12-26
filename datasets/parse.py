"""Reduce agent session logs to one numeric row per model request.

No text is kept: token counts as billed, times, flags and character counts.
"""
import hashlib, json, re
from datetime import datetime, timezone

COLS = ["session", "cluster", "idx", "t", "dur", "tokens_in", "tokens_out", "cached", "written", "start", "compact", "pre",
        "results", "fails", "chars", "interrupted", "model", "day", "call", "hour_cache", "reads", "again", "rebuilt", "rebuilt_chars"]
# compact: 0 none, 1 automatic, 2 asked for by the user, 3 tool results cleared
# call: hash of the provider's message id, which copies of a session share
# hour_cache: written tokens kept for an hour rather than five minutes
# reads: files read; again: files read before; rebuilt: of those, read before
# the last compaction and for the first time since
OVERFLOW = re.compile(r"prompt is too long|too long for|context.{0,12}(window|limit|length)|maximum context|conversation too long", re.I)
INJECTED = re.compile(r"\s*(<(command-|local-command|task-notification|system-reminder|bash-)|Caveat: The messages below)")


def hid(text):
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def when(stamp):
    if isinstance(stamp, (int, float)):
        return stamp / 1000 if stamp > 1e11 else float(stamp)
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()


def size(content):
    if isinstance(content, str):
        return len(content)
    if isinstance(content, dict):
        content = [content]
    total = 0
    for block in content or []:
        if isinstance(block, str):
            total += len(block)
        elif isinstance(block, dict):
            for key in ("text", "content", "thinking"):
                if key in block:
                    total += size(block[key])
    return total


class Session:
    """Collects what happened since the last request and files each request."""

    def __init__(self, session, cluster):
        self.session, self.cluster, self.rows, self.calls = hid(session), cluster, [], {}
        self.t0 = None
        self.events, self.empty = [], 0  # empty: answers that report no input
        self.paths, self.seen, self.fresh, self.seen_at = {}, set(), set(), 0.0
        self.clear()

    def clear(self):
        self.start = self.compact = self.pre = self.results = self.fails = self.chars = self.interrupted = 0
        self.reads = self.again = self.rebuilt = self.rebuilt_chars = 0
        self.asked = None

    def at(self, t):
        self.t0 = t if self.t0 is None else self.t0
        return round(t - self.t0, 3)

    def compacted(self, kind, pre, t, summary):
        """Files a compaction; the wait counts from the latest record before it."""
        self.compact, self.pre, self.fresh = kind, pre, set()
        self.events.append(dict(kind="compact", why=kind, next=len(self.rows), pre=pre, summary=summary, loop=int(self.results > 0 and not self.start),
                                wait=round(t - self.seen_at, 3) if t and self.seen_at else None))

    def error(self, text, status=0):
        kind = "overflow" if OVERFLOW.search(text or "") else "limit" if re.search(r"limit|429|overloaded|529|capacity", text or "", re.I) else "other"
        self.events.append(dict(kind="error", why=kind, next=len(self.rows)))

    def read(self, call, content):
        """A tool result: count it when it returns a file read earlier."""
        path = self.paths.pop(call, None)
        if path is None:
            return
        self.reads += 1
        if path in self.seen:
            self.again += 1
            if path not in self.fresh and any(e["kind"] == "compact" for e in self.events):
                self.rebuilt += 1
                self.rebuilt_chars += size(content)
        self.seen.add(path)
        self.fresh.add(path)

    def request(self, key, t, tin, out, cached, written, model, hour=0):
        """A model answer; later blocks of the same answer only complete it."""
        if key in self.calls:
            row = self.rows[self.calls[key]]
            row[6] = max(row[6], out)
            row[4] = round(max(row[4], self.at(t) - row[3]), 3)
            return
        if tin <= 0:
            self.empty += 1
            return
        asked = min(self.asked if self.asked is not None else t, t)
        begun = self.at(asked)
        self.calls[key] = len(self.rows)
        self.rows.append([self.session, self.cluster, len(self.rows), begun, round(self.at(t) - begun, 3), tin, out, cached, written,
                          int(self.start or not self.rows), self.compact, self.pre, self.results, self.fails, self.chars, self.interrupted, model,
                          datetime.fromtimestamp(asked, timezone.utc).strftime("%Y-%m-%d"), hid(str(key)) if isinstance(key, str) else "", hour,
                          self.reads, self.again, self.rebuilt, self.rebuilt_chars])
        self.clear()


def claude(lines, s):
    side = 0
    for r in lines:
        kind = r.get("type")
        if r.get("isSidechain"):
            side += kind == "assistant"
            continue
        if kind == "system":
            meta = r.get("compactMetadata")
            if r.get("subtype") == "compact_boundary":
                s.compacted(1 if (meta or {}).get("trigger") == "auto" else 2, (meta or {}).get("preTokens") or 0, when(r["timestamp"]) if r.get("timestamp") else None, 0)
            elif r.get("subtype") == "microcompact_boundary" and not s.compact:
                s.compact, s.pre = 3, (r.get("microcompactMetadata") or {}).get("preTokens") or 0
            elif r.get("subtype") == "api_error":
                s.events.append(dict(kind="error", why="retry", next=len(s.rows)))
            continue
        message = r.get("message")
        if not isinstance(message, dict) or not r.get("timestamp"):
            continue
        t = when(r["timestamp"])
        if kind == "user":
            content = message.get("content")
            blocks = content if isinstance(content, list) else [{"type": "text", "text": content or ""}]
            s.asked = t
            for b in blocks:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_result":
                    s.read(b.get("tool_use_id"), b.get("content"))
                    s.results += 1
                    s.fails += bool(b.get("is_error"))
                    s.chars += size(b.get("content"))
                elif b.get("type") == "text":
                    text = b.get("text") or ""
                    s.chars += len(text)
                    if r.get("isCompactSummary") and s.events and not s.events[-1].get("summary"):
                        s.events[-1]["summary"] = len(text)
                    if text.startswith("[Request interrupted"):
                        s.interrupted = 1
                    elif not (r.get("isMeta") or r.get("isCompactSummary") or INJECTED.match(text)):
                        s.start = 1
        elif kind == "assistant":
            u = message.get("usage") or {}
            read, write = u.get("cache_read_input_tokens") or 0, u.get("cache_creation_input_tokens") or 0
            if str(message.get("model", "")).startswith("<"):
                text = " ".join(b.get("text", "") for b in message.get("content") or [] if isinstance(b, dict))
                if r.get("isApiErrorMessage") or "API Error" in text or OVERFLOW.search(text):
                    s.error(text)
                continue
            for b in message.get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "Read":
                    s.paths[b.get("id")] = hid(str((b.get("input") or {}).get("file_path")))
            s.request(message.get("id"), t, (u.get("input_tokens") or 0) + read + write, u.get("output_tokens") or 0, read, write, message.get("model", ""),
                      (u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0)
        s.seen_at = max(s.seen_at, t)
    return side


def codex(lines, s):
    model, last = "", None
    for r in lines:
        p = r.get("payload")
        if not isinstance(p, dict):
            continue
        kind, sub = r.get("type"), p.get("type")
        t = when(r["timestamp"]) if r.get("timestamp") else None
        if kind == "turn_context":
            model = p.get("model") or model
        elif kind == "compacted":
            s.compacted(1, s.rows[-1][5] if s.rows else 0, t, size(p.get("message") or ""))
        elif kind == "event_msg" and sub == "error":
            s.error(str(p.get("message")))
        elif kind == "event_msg" and sub == "user_message":
            s.start, s.asked = 1, t
            s.chars += size(p.get("message"))
        elif kind == "event_msg" and sub == "turn_aborted":
            s.interrupted = 1
        elif kind == "response_item" and sub in ("function_call_output", "custom_tool_call_output"):
            out = p.get("output")
            s.results += 1
            s.chars += size(out if isinstance(out, (str, list)) else json.dumps(out))
            s.asked = t
        elif kind == "event_msg" and sub == "token_count" and p.get("info"):
            total, u = p["info"].get("total_token_usage"), p["info"].get("last_token_usage") or {}
            if total == last:  # the same count, reported again
                continue
            last = total
            s.request(len(s.calls), t, u.get("input_tokens") or 0, u.get("output_tokens") or 0, u.get("cached_input_tokens") or 0, 0, model)
        s.seen_at = max(s.seen_at, t or 0)
    return 0


def pi(lines, s):
    for r in lines:
        kind, message = r.get("type"), r.get("message")
        if kind == "compaction":
            s.compacted(1, r.get("tokensBefore") or 0, when(r["timestamp"]) if r.get("timestamp") else None, size(r.get("summary") or ""))
        if kind != "message" or not isinstance(message, dict):
            continue
        t, role = when(r["timestamp"]), message.get("role")
        if role == "user":
            s.start, s.asked = 1, t
            s.chars += size(message.get("content"))
        elif role == "toolResult":
            s.asked = t
            s.read(message.get("toolCallId"), message.get("content"))
            s.results += 1
            s.fails += bool(message.get("isError"))
            s.chars += size(message.get("content"))
        elif role == "assistant":
            u = message.get("usage") or {}
            read, write = u.get("cacheRead") or 0, u.get("cacheWrite") or 0
            s.request(r.get("id"), t, (u.get("input") or 0) + read + write, u.get("output") or 0, read, write, message.get("model", ""))
            for b in message.get("content") or []:
                if isinstance(b, dict) and b.get("type") == "toolCall" and b.get("name") == "read":
                    s.paths[b.get("id")] = hid(str((b.get("arguments") or {}).get("path")))
            if message.get("stopReason") == "aborted":
                s.interrupted = 1
            elif message.get("stopReason") == "error":
                s.error(str(message.get("errorMessage")))
        s.seen_at = max(s.seen_at, t)
    return 0


def parse(text, session, cluster):
    """Rows of one JSONL log, whichever of the three formats it has."""
    lines, bad = [], 0
    for line in text.split("\n"):
        if line.strip():
            try:
                r = json.loads(line)
            except ValueError:
                bad += 1
                continue
            if isinstance(r, dict):
                lines.append(r)
    kinds = {r.get("type") for r in lines[:50]}
    read = codex if "session_meta" in kinds or "event_msg" in kinds else pi if "session" in kinds else claude
    s = Session(session, cluster)
    side = read(lines, s)
    return s.rows, dict(format=read.__name__, lines=len(lines), bad=bad, empty=s.empty, sidechain=side, events=s.events)
