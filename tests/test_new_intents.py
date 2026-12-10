import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import voice
from core.data import canonical_code, get_dependents, get_options, is_known_code
from core.render import render_for_intent
from core.routing import analyze_query
from core.verify import listed_codes

# --- "maths 241" is MATH241, and we can see what depends on it ---
assert canonical_code("maths", "241") == "MATH241"
assert is_known_code("MATH241")
assert "MATH341" in [d["code"] for d in get_dependents("MATH241")]

qi = analyze_query("if i failed maths 241 will it affect any future course")
assert (qi["intent"], qi["course_code"]) == ("dependents", "MATH241"), qi
out = render_for_intent(qi)
assert "MATH341" in out and "Handbook" in out, out

# asking for a course's OWN prerequisite still goes to the single-course lookup
assert analyze_query("what is the prerequisite for COEN543")["intent"] == "find_course"

# --- options in the department ---
qi = analyze_query("what are the options in computer engineering")
assert qi["intent"] == "list_options", qi
out = render_for_intent(qi)
assert "AI" in out and "Control" in out and "COEN3" not in out, out
info = get_options()
assert "AI" in info["options"] and "400" in info["levels"], info

# normal questions are not hijacked
assert analyze_query("400 level AI option second semester courses")["intent"] == "list_courses"
assert analyze_query("500 level electives")["intent"] == "list_electives"
assert analyze_query("what is the grading method")["intent"] == "grading"

# --- opinion questions get an honest refusal, not a course dump ---
for q in ["What's the hardest course In 300lvl", "which is the easiest option", "who is the best lecturer"]:
    assert analyze_query(q)["intent"] == "opinion", q
out = render_for_intent(analyze_query("What's the hardest course In 300lvl"))
assert "can't tell you" in out and "300 level" in out and "COEN3" not in out, out

# --- the voice may not claim human experience or opinions ---
q = "300 level courses"
assert voice._ok("Here you go.", q)
assert not voice._ok("A lot of us find it the toughest one.", q)
assert not voice._ok("This is the easiest year.", q)
assert not voice._ok("In my experience it is fine.", q)

# --- model-written course lists are caught ---
assert len(listed_codes("COEN302 Micro, COEN304 OOP, COEN306 Networks", "x")) == 3
assert listed_codes("COEN435 needs COEN433", "tell me about COEN435") == ["COEN433"]

print("All new-intent tests passed")