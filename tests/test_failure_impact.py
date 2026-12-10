import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.data import _next_run, _slot, get_failure_impact, slot_label
from core.render import render_for_intent
from core.routing import analyze_query

# slot arithmetic
assert _slot("200", "first") == 3 and _slot("300", "first") == 5 and _slot("500", "second") == 10
assert _slot("100", "electives") is None
assert slot_label(7) == "400L first semester" and slot_label(4) == "200L second semester"
assert slot_label(11).startswith("after 500L")

# a course only runs in its own semester each year
assert _next_run(5, 5) == 5 and _next_run(5, 6) == 7 and _next_run(5, 8) == 9
assert _next_run(6, 7) == 8 and _next_run(5, 9) == 9 and _next_run(5, 3) == 5

# the MATH241 example: MATH341 moves from 300L to 400L, and nothing runs past 500L
imp = get_failure_impact("MATH241")
assert imp is not None, "MATH241 has no level/semester in the curriculum files"
m341 = [m for m in imp["moved"] if m["code"] == "MATH341"]
assert m341 and m341[0]["to"] - m341[0]["from"] == 2, imp
assert slot_label(m341[0]["from"]).startswith("300L")
assert slot_label(m341[0]["to"]).startswith("400L")
assert imp["retake"] == imp["start"] + 2
assert not imp["past_end"], imp

# failing a final-year course can't be absorbed
for code in ("ENGG597", "ENGG598"):
    assert get_failure_impact(code)["past_end"] is True, code

# unknown or elective-only codes have no timing
assert get_failure_impact("COEN999") is None
assert get_failure_impact("COEN571") is None

# the answers students see
out = render_for_intent(analyze_query("if i failed maths 241 will it affect any future course"))
assert "If you fail MATH241" in out and "MATH341" in out, out
assert "400L first semester" in out and "wouldn't add a year" in out, out
assert "Handbook" in out and "Department office" in out, out

out = render_for_intent(analyze_query("what happens if i fail ENGG597"))
assert "past 500L" in out, out

print("All failure-impact tests passed")