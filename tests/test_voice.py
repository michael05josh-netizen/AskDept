import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import voice
from core.render import ask_which_option, render_courses


class FakeLLM:
    def __init__(self, text=None, error=None):
        self.text, self.error, self.called = text, error, False

    def invoke(self, messages):
        self.called = True
        if self.error:
            raise self.error

        class Reply:
            pass

        r = Reply()
        r.content = self.text
        return r


block = render_courses("300", "first")
qi = {"intent": "list_courses", "level": "300", "semester": "first", "option": None}
q = "300 level first semester courses"

# the safety checks on model-written lines
assert voice._ok("Here you go.", q)
assert not voice._ok("Take COEN301 next", q)
assert not voice._ok("You will take 19 units", q)
assert not voice._ok("**Here** you go", q)
assert not voice._ok("Yes, that is right.", q)
assert not voice._ok("two\nlines", q)
assert not voice._ok("a" * 300, q)

# 1. good model output is used, and the facts block is untouched
voice.VOICE_MODE = "llm"
voice.llm_voice = FakeLLM(
    "LEAD: Sure, here's how first semester looks for that level.\nNEXT: Want the second semester too?"
)
out = voice.add_voice(q, qi, block)
assert out.startswith("Sure, here's how first semester"), out
assert block in out
assert out.endswith("Want the second semester too?")

# 2. unsafe lines are replaced by templates; the block is still there
for bad, phrase in [
    ("LEAD: COEN303 is the one to watch.\nNEXT:", "COEN303 is the one to watch"),
    ("LEAD: You will take 19 units.\nNEXT:", "You will take 19 units"),
    ("LEAD: **Here** you go\nNEXT:", "Here** you go"),
    ("LEAD: Yes, that is right.\nNEXT:", "Yes, that is right"),
]:
    voice.llm_voice = FakeLLM(bad)
    out = voice.add_voice(q, qi, block)
    assert block in out and phrase not in out, (bad, out)

# 3. model failure falls back to templates
voice.llm_voice = FakeLLM(error=RuntimeError("down"))
out = voice.add_voice(q, qi, block)
assert block in out and out != block

# 4. clarification questions are left alone
ask = ask_which_option("500", None, ["AI", "Computer Systems & Network", "Control & Intelligent Systems"])
voice.llm_voice = FakeLLM("LEAD: Sure.\nNEXT:")
assert voice.add_voice("500 level courses", {"intent": "list_courses", "level": "500"}, ask) == ask

# 5. modes: off returns the block; templates never call the model
voice.VOICE_MODE = "off"
assert voice.add_voice(q, qi, block) == block
voice.VOICE_MODE = "templates"
fake = FakeLLM("LEAD: should not be used\nNEXT:")
voice.llm_voice = fake
out = voice.add_voice(q, qi, block)
assert block in out and not fake.called

# 6. the same question always gets the same template
assert voice.add_voice(q, qi, block) == voice.add_voice(q, qi, block)

print("All voice tests passed")