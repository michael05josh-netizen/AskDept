import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.render import render_courses
from core.routing import analyze_query, detect_level, detect_semester

# typos and spelling variants that must still find the level
for text, level in [
    ("400lvll courses", "400"), ("400 lvl courses", "400"), ("400lvl", "400"),
    ("400 level", "400"), ("400-level courses", "400"), ("400l courses", "400"),
    ("L400 courses", "400"), ("lvl400", "400"), ("level 400", "400"),
    ("levle 400 courses", "400"), ("300 levle courses", "300"),
    ("100 lvels", "100"), ("500 courses", "500"), ("200 Level", "200"),
]:
    assert detect_level(text) == level, (text, detect_level(text))

# things that must NOT be read as a level
for text in [
    "what is COEN 400", "how many units to graduate", "400 lecturers",
    "400 labs", "all 300", "where is the lab", "hello",
]:
    assert detect_level(text) is None, (text, detect_level(text))

# semesters, typos included
for text, sem in [
    ("first semester", "first"), ("1st sem", "first"), ("first semster", "first"),
    ("second semester", "second"), ("2nd semester", "second"), ("second semisters", "second"),
]:
    assert detect_semester(text) == sem, (text, detect_semester(text))
for text in ["first year", "second hand", "semester"]:
    assert detect_semester(text) is None, text

# the original bug: a typo must still ask which option
qi = analyze_query("400lvll courses")
assert (qi["intent"], qi["level"]) == ("list_courses", "400"), qi
assert render_courses("400", qi["semester"], qi["option"]).startswith("Which option")

qi = analyze_query("300 level first semster courses")
assert (qi["intent"], qi["level"], qi["semester"]) == ("list_courses", "300", "first"), qi

print("All routing-typo tests passed")