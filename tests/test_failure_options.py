import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.data import applies_to_option, get_failure_impacts
from core.render import render_failure_impact, render_for_intent
from core.routing import analyze_query, is_fail_query

NET = "Computer Systems & Network"
CTRL = "Control & Intelligent Systems"

# which options take which course
assert applies_to_option("COEN543", "AI") and not applies_to_option("COEN543", NET)
assert applies_to_option("COEN435", "AI") and applies_to_option("COEN435", NET)
assert applies_to_option("MATH241", "AI") and applies_to_option("MATH241", CTRL)

# COEN435: only the AI option has a dependent course
groups = get_failure_impacts("COEN435")
assert len(groups) == 2, groups
ai = next(imp for labels, imp in groups if labels == ["AI"])
assert [m["code"] for m in ai["moved"]] == ["COEN543"] and ai["past_end"]
other = next(imp for labels, imp in groups if "AI" not in labels)
assert other["moved"] == [] and not other["past_end"]

# naming an option shows only that option's timetable
out = render_failure_impact("COEN435", NET)
assert "COEN543" not in out and "Network option" in out, out
out = render_failure_impact("COEN435", "AI")
assert "COEN543" in out and "past 500L" in out, out
assert "isn't one of the courses" in render_failure_impact("COEN543", NET)

# no option named: separate answers per option
out = render_failure_impact("COEN435")
assert "For the AI option" in out, out
assert "For the Computer Systems & Network and Control & Intelligent Systems options" in out, out

# common courses give one answer for everyone
assert len(get_failure_impacts("MATH241")) == 1
assert "For the" not in render_failure_impact("MATH241")

# an option only counts when the student says option / stream / track
qi = analyze_query("if I fail COEN435 in the AI option")
assert (qi["intent"], qi["option"]) == ("dependents", "AI"), qi
assert analyze_query("what if I fail COEN463 control engineering")["option"] is None

# the general question is answered from exact handbook points
for q in [
    "If I fail a course that is a prerequisite does that mean additional one year?",
    "what happens if I fail a 300 level course",
    "what is a carry over",
]:
    assert analyze_query(q)["intent"] == "fail_general", q
out = render_for_intent(analyze_query(
    "If I fail a course that is a prerequisite does that mean additional one year?"))
assert "Handbook, PDF page 10" in out and "Handbook, PDF page 14" in out and "MATH241" in out, out
assert not is_fail_query("what courses do students fail most")
assert not is_fail_query("what is the grading method")

print("All failure-option tests passed")