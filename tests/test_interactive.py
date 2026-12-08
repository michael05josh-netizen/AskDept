import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import whatsapp as wa
from core.render import ask_which_option
from core.suggestions import SUGGESTIONS, parse_options, suggestion_question

# --- suggestions fit WhatsApp's limits ---
ids = [s[0] for s in SUGGESTIONS]
assert len(ids) == len(set(ids)) and len(ids) <= 10
for sid, label, desc, q in SUGGESTIONS:
    assert 0 < len(label) <= 24, label
    assert len(desc) <= 72, desc
    assert q.strip()
assert suggestion_question("q:grad").startswith("how many credit")
assert suggestion_question("nope") is None

# --- option parsing ---
opts = ["AI", "Computer Systems & Network", "Control & Intelligent Systems"]
assert parse_options(ask_which_option("500", None, opts)) == opts
assert parse_options("Hello there") == []

# --- titles are shortened to fit ---
assert wa.short_title("Computer Systems & Network") == "Systems & Network"
assert wa.short_title("AI") == "AI"
assert len(wa.short_title("A very long option name indeed", 20)) <= 20

# --- button payload: max 3 buttons, titles <= 20, body <= 1024 ---
p = wa.build_buttons_payload("2348000000000", "Pick one",
                             [("opt:a", "A"), ("opt:b", "B"), ("opt:c", "C"), ("opt:d", "D")])
btns = p["interactive"]["action"]["buttons"]
assert len(btns) == 3 and btns[0]["reply"]["id"] == "opt:a"
big = wa.build_buttons_payload("1", "x" * 2000, [("i", "T" * 50)])
assert len(big["interactive"]["body"]["text"]) <= 1024
assert len(big["interactive"]["action"]["buttons"][0]["reply"]["title"]) <= 20

# --- list payload: max 10 rows, trimmed titles and descriptions ---
rows = [{"id": f"r{i}", "title": "T" * 40, "description": "D" * 100} for i in range(15)]
lp = wa.build_list_payload("1", "body", "A button label that is too long", rows)
sec = lp["interactive"]["action"]["sections"][0]["rows"]
assert len(sec) == 10 and len(sec[0]["title"]) <= 24 and len(sec[0]["description"]) <= 72
assert len(lp["interactive"]["action"]["button"]) <= 20

# --- typing indicator request ---
assert wa.typing_payload("wamid.XYZ") == {
    "messaging_product": "whatsapp",
    "status": "read",
    "message_id": "wamid.XYZ",
    "typing_indicator": {"type": "text"},
}

# --- taps arrive as interactive messages ---
payload = {"entry": [{"changes": [{"value": {"messages": [
    {"id": "m1", "from": "2348000000000", "type": "interactive",
     "interactive": {"type": "button_reply", "button_reply": {"id": "opt:AI", "title": "AI"}}},
    {"id": "m2", "from": "2348000000000", "type": "interactive",
     "interactive": {"type": "list_reply",
                     "list_reply": {"id": "q:grad", "title": "Graduation credits"}}},
    {"id": "m3", "from": "2348000000000", "type": "text", "text": {"body": "hello"}},
]}}]}]}
m = wa.extract_messages(payload)
assert (m[0]["reply_id"], m[0]["reply_title"]) == ("opt:AI", "AI")
assert (m[1]["reply_id"], m[1]["reply_title"]) == ("q:grad", "Graduation credits")
assert m[2]["text"] == "hello" and m[2]["reply_id"] == ""

print("All interactive tests passed")