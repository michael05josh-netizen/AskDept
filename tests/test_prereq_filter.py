import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import voice
from core.data import get_courses
from core.followup import resolve_followup
from core.render import LEVEL_PREFIX, ask_which_level, render_for_intent
from core.routing import analyze_query, is_prereq_list_query
from core.suggestions import parse_options

# the filter really filters
all_300 = get_courses("300", None)
pre_300 = get_courses("300", None, None, only_prereq=True)
assert 0 < len(pre_300) < len(all_300)
assert all(str(c.get("prerequisite", "")).strip() not in ("", "-", "–", "—") for c in pre_300)

qi = analyze_query("What 300 lvl courses have prerequisites")
assert (qi["intent"], qi["level"], qi.get("only_prereq")) == ("list_courses", "300", True), qi
out = render_for_intent(qi)
assert "with prerequisites" in out and "MATH341" in out and "COEN303" not in out, out

# no level -> ask which level, with tap options
qi = analyze_query("What are the courses with prerequisites?")
assert qi["intent"] == "need_level", qi
ask = render_for_intent(qi)
assert ask.startswith(LEVEL_PREFIX)
assert parse_options(ask) == ["100 level", "200 level", "300 level", "400 level", "500 level"]
assert ask == ask_which_level()

# every way of answering the level question works
hist = [{"user": "What are the courses with prerequisites?", "assistant": ask}]
for reply in ["3", "300", "300 level", "level 300", "300lvl"]:
    resolved = resolve_followup(reply, hist)
    qi = analyze_query(resolved)
    assert (qi["intent"], qi["level"], qi.get("only_prereq")) == ("list_courses", "300", True), \
        (reply, resolved, qi)

# a policy question is not mistaken for a list question
assert not is_prereq_list_query(
    "If I fail a course that is a prerequisite does that mean additional one year?"
)

# lead-ins can no longer characterise the block
assert not voice._ok("Here are the courses that have prerequisites.", "300 level courses")
assert voice._ok("Sure, here's how first semester looks.", "300 level courses")

print("All prerequisite-filter tests passed")