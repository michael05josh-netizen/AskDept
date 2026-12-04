import hashlib
import hmac
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import whatsapp as wa

# --- tables become readable lists, markdown becomes WhatsApp style ---
sample = """**500-level restricted electives**

Students must choose 4 units from these restricted electives.

| Code | Title | Units | Status | Prerequisite |
|------|-------|-------|--------|--------------|
| COEN571 | Computer Graphics & Animation | 2 | Restricted | – |
| COEN543 | Deep Learning Fundamentals | 2 | Core | COEN435 |
"""
out = wa.to_whatsapp(sample)
assert "|" not in out, out
assert "*500-level restricted electives*" in out, out
assert "**" not in out, out
assert "• *COEN571* – Computer Graphics & Animation" in out, out
assert "2 units · Restricted" in out, out
assert "Prereq: COEN435" in out, out
assert "Prereq: –" not in out, out

# --- a non-course table still comes out readable ---
grades = "| Score | Grade |\n|---|---|\n| 70-100 | A |\n| 60-69 | B |"
g = wa.to_whatsapp(grades)
assert "• Score: 70-100 | Grade: A" in g, g

# --- long answers are split under the limit ---
long_text = "\n\n".join(f"Paragraph {i} " + "x" * 200 for i in range(60))
parts = wa.split_message(long_text)
assert len(parts) > 1
assert all(len(p) <= wa.MAX_CHARS for p in parts)

# --- signature check ---
secret = "test-secret"
body = b'{"a": 1}'
good = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
assert wa.valid_signature(secret, body, good)
assert not wa.valid_signature(secret, b'{"a": 2}', good)
assert not wa.valid_signature(secret, body, None)
assert not wa.valid_signature("", body, good)

# --- duplicate delivery and rate limit ---
seen = wa.SeenIds()
assert seen.check_and_add("m1") is False
assert seen.check_and_add("m1") is True
rl = wa.RateLimiter(limit=2, window=60)
assert rl.allow("u") and rl.allow("u") and not rl.allow("u")

print("All WhatsApp helper tests passed")