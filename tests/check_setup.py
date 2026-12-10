"""Is every piece we added actually in your code?     python tests/check_setup.py"""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

EXPECTED = {
    "core.data": ["policies_db", "canonical_code", "get_dependents", "get_options", "is_known_code", "applies_to_option", "get_failure_impacts", "get_failure_impact", "slot_label"],
    "core.routing": ["detect_level", "detect_semester", "detect_option", "is_grading_query",
                     "is_dependents_query", "is_opinion_query", "is_fail_query", "is_options_query","is_prereq_list_query"],
    "core.render": ["render_grading", "render_dependents", "render_options", "render_opinion",
                    "render_for_intent", "render_fail_general", "CLARIFY_PREFIX", "ask_which_level", "LEVEL_PREFIX", "render_failure_impact"],
    "core.verify": ["unknown_codes", "listed_codes", "SAFE_REPLY", "LIST_REPLY"],
    "core.voice": ["add_voice", "VOICE_MODE", "_CLAIMS"],
    "core.answer": ["prepare_answer", "answer_question", "finalize_answer"],
    "core.suggestions": ["SUGGESTIONS", "parse_options", "suggestion_question"],
    "core.followup": ["resolve_followup"],
    "core.whatsapp": ["build_buttons_payload", "build_list_payload", "send_typing", "short_title"],
    "core.llm": ["llm_voice"],
}

missing = 0
for module, names in EXPECTED.items():
    try:
        mod = importlib.import_module(module)
    except Exception as e:
        print(f"[BROKEN] {module}: {type(e).__name__}: {e}")
        missing += 1
        continue
    for n in names:
        if not hasattr(mod, n):
            print(f"[MISSING] {module}.{n}")
            missing += 1

if missing == 0:
    print("Everything is in place.")
sys.exit(1 if missing else 0)