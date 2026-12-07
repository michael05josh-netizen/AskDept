import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.followup import resolve_followup
from core.render import render_courses
from core.routing import analyze_query

# 500 level has three options, so a bare question must ask
ask = render_courses("500")
assert ask.startswith("Which option"), ask
assert "1. AI" in ask and "3. Control & Intelligent Systems" in ask, ask
assert "COEN541" not in ask

# 400 level second semester is shared by all options: no question needed
r = render_courses("400", "second")
assert "ENGG498" in r and not r.startswith("Which option"), r

# 100-300 level never asks
assert not render_courses("300").startswith("Which option")

# short replies are combined with the original question
hist = [{"user": "500lvl courses", "assistant": ask}]
assert resolve_followup("1", hist) == "500lvl courses AI"
assert resolve_followup("2", hist) == "500lvl courses Computer Systems & Network"
assert resolve_followup("control", hist) == "500lvl courses Control & Intelligent Systems"

# a different, longer question is left alone
other = "where is Dr Ore-Ajayi's office"
assert resolve_followup(other, hist) == other
assert resolve_followup("1", []) == "1"
assert resolve_followup("1", [{"user": "hi", "assistant": "Hello!"}]) == "1"

# the combined question routes correctly
qi = analyze_query(resolve_followup("1", hist))
assert (qi["intent"], qi["level"], qi["option"]) == ("list_courses", "500", "AI"), qi

full = render_courses("500", None, "AI")
assert "COEN541" in full and "COEN542" in full and "COEN555" not in full

print("All follow-up tests passed")