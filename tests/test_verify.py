import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.verify import unknown_codes

# real codes pass
assert unknown_codes("COEN435 is Machine Learning Fundamentals.", "tell me about it") == []
assert unknown_codes("Take COEN 435 and ENGG498.", "x") == []

# an invented code is caught
assert unknown_codes("Take COEN999 and COEN 435.", "x") == ["COEN999"]

# a refusal that repeats the user's own code is not blocked
assert unknown_codes("COEN301 is not in my records.", "what is COEN301") == []
assert unknown_codes("COEN 301 is not in my records.", "what is coen301?") == []

# ordinary text is left alone
assert unknown_codes("You need 176 credit units; the 2026 session starts soon.", "x") == []
assert unknown_codes("Part 400 of the handbook says level 300 students...", "x") == []

print("All verifier tests passed")