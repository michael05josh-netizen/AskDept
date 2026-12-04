"""WhatsApp Cloud API helpers. No FastAPI or LLM imports here."""
import hashlib
import hmac
import logging
import os
import re
import threading
import time
from collections import OrderedDict, deque

import httpx

log = logging.getLogger("askdept.whatsapp")

MAX_CHARS = 3500   # WhatsApp's text limit is 4096; stay well under it


# -----------------------------------------------------
# FORMATTING: markdown -> WhatsApp (no tables on WhatsApp)
# -----------------------------------------------------
_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _is_table_line(line: str) -> bool:
    s = line.strip()
    return s.startswith("|") and s.endswith("|") and s.count("|") >= 2


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _blank(v: str) -> bool:
    return v.strip() in ("", "-", "–", "—")


def _convert_table(rows: list[list[str]]) -> list[str]:
    raw_header = rows[0]
    header = [h.lower() for h in raw_header]
    is_course = "code" in header and "title" in header
    out = []

    for r in rows[1:]:
        r = r + [""] * (len(header) - len(r))
        d = dict(zip(header, r))
        if is_course:
            line = f"• *{d.get('code', '')}* – {d.get('title', '')}"
            bits = []
            if not _blank(d.get("units", "")):
                bits.append(f"{d['units']} units")
            if not _blank(d.get("status", "")):
                bits.append(d["status"])
            if not _blank(d.get("prerequisite", "")):
                bits.append(f"Prereq: {d['prerequisite']}")
            opt = d.get("option(s)") or d.get("option") or ""
            if not _blank(opt):
                bits.append(opt)
            if bits:
                line += "\n   " + " · ".join(bits)
            out.append(line)
        else:
            parts = [f"{h}: {v}" for h, v in zip(raw_header, r) if not _blank(v)]
            out.append("• " + " | ".join(parts))
    return out


def to_whatsapp(text: str) -> str:
    lines = text.replace("\r\n", "\n").split("\n")
    out, i = [], 0
    while i < len(lines):
        if _is_table_line(lines[i]):
            block = []
            while i < len(lines) and _is_table_line(lines[i]):
                block.append(lines[i])
                i += 1
            rows = [_cells(l) for l in block if not _SEP_RE.match(l)]
            if len(rows) >= 2:
                out.extend(_convert_table(rows))
            else:
                out.extend(" ".join(r) for r in rows)
            continue
        out.append(lines[i])
        i += 1

    text = "\n".join(out)
    text = re.sub(r"^#{1,6}\s*(.+?)\s*$", r"*\1*", text, flags=re.M)   # headings
    text = re.sub(r"\*\*(.+?)\*\*", r"*\1*", text)                      # bold
    text = re.sub(r"__(.+?)__", r"*\1*", text)
    text = re.sub(r"^\s*[-*]\s+", "• ", text, flags=re.M)               # bullets
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_message(text: str, limit: int = MAX_CHARS) -> list[str]:
    if len(text) <= limit:
        return [text]
    parts, current = [], ""
    for block in text.split("\n\n"):
        candidate = f"{current}\n\n{block}" if current else block
        if len(candidate) <= limit:
            current = candidate
            continue
        if current:
            parts.append(current)
            current = ""
        while len(block) > limit:           # one huge block: cut at a line break
            cut = block.rfind("\n", 0, limit)
            if cut <= 0:
                cut = limit
            parts.append(block[:cut])
            block = block[cut:].lstrip("\n")
        current = block
    if current:
        parts.append(current)
    return parts


# -----------------------------------------------------
# SECURITY
# -----------------------------------------------------
def valid_signature(app_secret: str, raw_body: bytes, header: str | None) -> bool:
    """Check Meta's X-Hub-Signature-256 header so only Meta can call the webhook."""
    if not app_secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.split("=", 1)[1])


# -----------------------------------------------------
# PER-USER STATE (in memory only; resets when the server restarts)
# -----------------------------------------------------
class SessionStore:
    """Short chat history per user, keyed by a hash of the phone number."""

    def __init__(self, ttl: int = 3600, max_turns: int = 4, max_users: int = 2000):
        self.ttl, self.max_turns, self.max_users = ttl, max_turns, max_users
        self._data: "OrderedDict[str, tuple[float, list[dict]]]" = OrderedDict()
        self._lock = threading.Lock()

    @staticmethod
    def key(phone: str) -> str:
        return hashlib.sha256(phone.encode()).hexdigest()[:16]

    def get(self, key: str) -> list[dict]:
        with self._lock:
            item = self._data.get(key)
            if not item:
                return []
            ts, turns = item
            if time.time() - ts > self.ttl:
                del self._data[key]
                return []
            return list(turns)

    def add(self, key: str, user: str, assistant: str) -> None:
        with self._lock:
            ts, turns = self._data.get(key, (0.0, []))
            if time.time() - ts > self.ttl:
                turns = []
            turns = (turns + [{"user": user, "assistant": assistant[:600]}])[-self.max_turns:]
            self._data[key] = (time.time(), turns)
            self._data.move_to_end(key)
            while len(self._data) > self.max_users:
                self._data.popitem(last=False)


class RateLimiter:
    def __init__(self, limit: int = 20, window: int = 3600):
        self.limit, self.window = limit, window
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.time()
        with self._lock:
            q = self._hits.setdefault(key, deque())
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True


class SeenIds:
    """Meta can deliver the same message more than once; answer each only once."""

    def __init__(self, max_items: int = 5000):
        self.max_items = max_items
        self._ids: "OrderedDict[str, None]" = OrderedDict()
        self._lock = threading.Lock()

    def check_and_add(self, msg_id: str) -> bool:
        """Return True if this id was already seen."""
        with self._lock:
            if msg_id in self._ids:
                return True
            self._ids[msg_id] = None
            while len(self._ids) > self.max_items:
                self._ids.popitem(last=False)
            return False


# -----------------------------------------------------
# META API
# -----------------------------------------------------
def extract_messages(payload: dict) -> list[dict]:
    found = []
    for entry in payload.get("entry", []) or []:
        for change in entry.get("changes", []) or []:
            value = change.get("value", {}) or {}
            for m in value.get("messages", []) or []:
                found.append({
                    "id": m.get("id"),
                    "from": m.get("from"),
                    "type": m.get("type"),
                    "text": (m.get("text") or {}).get("body", ""),
                })
    return found


def send_text(to: str, body: str) -> None:
    token = os.getenv("WHATSAPP_ACCESS_TOKEN")
    phone_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
    version = os.getenv("WHATSAPP_API_VERSION", "v23.0")
    if not token or not phone_id:
        log.error("WHATSAPP_ACCESS_TOKEN or WHATSAPP_PHONE_NUMBER_ID is not set")
        return

    url = f"https://graph.facebook.com/{version}/{phone_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"preview_url": False, "body": body},
    }
    try:
        r = httpx.post(url, json=payload, headers={"Authorization": f"Bearer {token}"}, timeout=20)
        if r.status_code >= 400:
            log.error("WhatsApp send failed: %s %s", r.status_code, r.text[:300])
    except Exception as e:
        log.error("WhatsApp send error: %s: %s", type(e).__name__, e)