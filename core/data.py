"""Data loading and structured lookups. No Streamlit imports here."""
import json
import logging
import os
import re

from core.config import CURRICULUM_DIR, STRUCTURED_DIR

log = logging.getLogger("askdept.data")

COMMON_MARKERS = {None, "", "common", "all", "general"}


def _is_common(opt) -> bool:
    return opt is None or str(opt).strip().lower() in COMMON_MARKERS


def _norm_code(s) -> str:
    return re.sub(r"[\s\-]", "", str(s)).upper()


# -----------------------------------------------------
# LOADERS
# -----------------------------------------------------
def load_curriculum() -> dict:
    """
    Load all curriculum JSON files, keyed by (level, semester, option).
    Files with no specific option (e.g. 400_second_common.json) are also
    registered under every real option at the same level, so a lookup like
    (400, second, AI) finds the shared courses.
    """
    curriculum = {}
    if not os.path.isdir(CURRICULUM_DIR):
        log.warning("Curriculum folder not found: %s", CURRICULUM_DIR)
        return curriculum

    for filename in sorted(os.listdir(CURRICULUM_DIR)):
        if not filename.lower().endswith(".json"):
            continue
        path = os.path.join(CURRICULUM_DIR, filename)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            level    = str(data.get("level", "")).strip()
            semester = str(data.get("semester", "")).strip().lower()
            option   = data.get("option", None)
            if level and semester:
                curriculum[(level, semester, option)] = data
        except Exception as e:
            log.warning("Could not load %s: %s", filename, e)

    options_by_level = {}
    for (lvl, sem, opt) in list(curriculum.keys()):
        if not _is_common(opt):
            options_by_level.setdefault(lvl, set()).add(opt)

    for (lvl, sem, opt), data in list(curriculum.items()):
        if sem == "electives":      # read through its own key, no sharing needed
            continue
        if _is_common(opt):
            for real_opt in options_by_level.get(lvl, []):
                curriculum.setdefault((lvl, sem, real_opt), data)

    return curriculum


def _load_json_list(filename: str, key: str) -> list:
    path = os.path.join(STRUCTURED_DIR, filename)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f).get(key, [])
    except Exception as e:
        log.warning("Could not load %s: %s", filename, e)
        return []
def _load_policies() -> dict:
    path = os.path.join(STRUCTURED_DIR, "policies.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        log.warning("Could not load policies.json: %s", e)
        return {}

# Loaded once when the module is first imported
curriculum_db = load_curriculum()
classrooms_db = _load_json_list("classrooms.json", "rooms")
offices_db    = _load_json_list("offices.json", "offices")
policies_db = _load_policies()


def curriculum_stats() -> tuple[int, int]:
    """(number of curriculum files, number of courses), counting shared files once."""
    unique = {id(d): d for d in curriculum_db.values()}
    return len(unique), sum(len(d.get("courses", [])) for d in unique.values())


# -----------------------------------------------------
# COURSE LOOKUPS
# -----------------------------------------------------
def _keys_sharing(data) -> list:
    return [o for (_l, _s, o), d in curriculum_db.items() if d is data]


def get_courses(level: str, semester: str | None, option: str | None = None,
                only_prereq: bool = False) -> list[dict]:
    level = str(level).strip()

    matches = []
    for (lvl, sem, opt), data in curriculum_db.items():
        if lvl != level:
            continue
        if sem == "electives":
            continue
        if semester and sem != semester.lower():
            continue
        if option and opt and str(opt).lower() != str(option).lower():
            continue
        matches.append((sem, opt, data))

    results = []
    seen_ids = set()
    for sem, opt, data in matches:
        if id(data) in seen_ids:        # same file registered under several options
            continue
        seen_ids.add(id(data))

        sharing = _keys_sharing(data)
        if len(sharing) > 1:
            if option:
                label = next(
                    (o for o in sharing if o and str(o).lower() == str(option).lower()),
                    option,
                )
            else:
                label = "Common to all options"
        else:
            label = opt

        for course in data.get("courses", []):
            if only_prereq and str(course.get("prerequisite", "")).strip() in ("", "-", "–", "—"):
                continue
            results.append({
                **course,
                "level":    level,
                "semester": sem,
                "option":   label,
                "total_credit_units": data.get("total_credit_units"),
            })
    return results


def get_electives(level: str = "500") -> list[dict]:
    data = curriculum_db.get((level, "electives", "All"), {})
    return data.get("courses", [])


def get_single_course(code: str) -> dict | None:
    """Find a course by code. Lists every option it belongs to."""
    target = _norm_code(code)
    found = None
    options = []
    for (lvl, sem, opt), data in curriculum_db.items():
        for course in data.get("courses", []):
            if _norm_code(course.get("code", "")) != target:
                continue
            if found is None:
                found = {**course, "level": lvl, "semester": sem}
            label = "Common to all options" if len(_keys_sharing(data)) > 1 else opt
            if label and label not in options:
                options.append(label)
    if found is None:
        return None
    found["option"] = ", ".join(options) if options else None
    return found


# -----------------------------------------------------
# ROOM / OFFICE SEARCH (logic unchanged)
# -----------------------------------------------------
def search_rooms(query: str) -> list[dict]:
    if not query:
        return []

    q = query.lower().strip()
    results = []

    for room in classrooms_db:
        name = str(room.get("name", "") or "").lower()
        code = str(room.get("code", "") or "").lower()
        category = str(room.get("category", "") or "").lower()
        searchable = f"{name} {code} {category}".lower()

        score = 0
        if "500" in q and "500l" in name:
            score += 10
        elif "400" in q and "400l" in name:
            score += 10
        elif "300" in q and "300l" in name:
            score += 10
        elif "200" in q and "200l" in name:
            score += 10
        elif "100" in q and "100l" in name:
            score += 10

        for word in q.split():
            if word in searchable and len(word) > 2:
                score += 2

        if score >= 5:
            results.append(room)

    return results


def search_offices(query: str) -> list[dict]:
    if not query:
        return []

    q = query.lower().strip()
    q = q.replace("dr.", "dr").replace("prof.", "prof").replace("dr ", "dr")

    results = []
    for office in offices_db:
        name = str(office.get("name", "") or "").lower()
        code = str(office.get("code", "") or "").lower()
        role = str(office.get("role", "") or "").lower()
        searchable = (
            f"{name} {code} {role} {office.get('category','')} "
            f"{office.get('floor','')} {office.get('wing','')}"
        ).lower()

        score = 0
        for word in [w for w in q.split() if len(w) > 2]:
            if word in name:
                score += 3
            elif word in searchable:
                score += 1

        if "ajayi" in q and "ajayi" in name:
            score += 5

        if score >= 3:
            results.append(office)

    seen = set()
    unique_results = []
    for r in results:
        key = r.get("code") or r.get("name")
        if key and key not in seen:
            seen.add(key)
            unique_results.append(r)
    return unique_results

# -----------------------------------------------------
# COURSE CODES, PREREQUISITE GRAPH, OPTIONS
# -----------------------------------------------------
CODE_ALIASES = {"MATHS": "MATH", "STATS": "STAT"}
_CODE_REF = re.compile(r"[A-Za-z]{3,4}[\s\-]?\d{3}[A-Za-z]?")


def canonical_code(prefix: str, digits: str) -> str:
    p = prefix.upper()
    return CODE_ALIASES.get(p, p) + digits.upper()


def _unique_data() -> list:
    return list({id(d): d for d in curriculum_db.values()}.values())


def _build_known_and_graph():
    known, deps = set(), {}
    for data in _unique_data():
        for c in data.get("courses", []):
            code = _norm_code(c.get("code", ""))
            known.add(code)
            for m in _CODE_REF.finditer(str(c.get("prerequisite", ""))):
                pre = _norm_code(m.group(0))
                known.add(pre)
                deps.setdefault(pre, set()).add(code)
    return known, deps


KNOWN_CODES, _DEPENDENTS = _build_known_and_graph()


def is_known_code(code: str) -> bool:
    return _norm_code(code) in KNOWN_CODES


def get_dependents(code: str) -> list[dict]:
    """Courses that list `code` as a prerequisite: directly (depth 1) or down the chain."""
    start = _norm_code(code)
    seen, found, frontier, depth = {start}, [], [start], 0
    while frontier:
        depth += 1
        nxt = []
        for c in frontier:
            for d in sorted(_DEPENDENTS.get(c, ())):
                if d not in seen:
                    seen.add(d)
                    nxt.append(d)
                    found.append({**(get_single_course(d) or {"code": d}), "depth": depth})
        frontier = nxt
    return found


def get_options() -> dict:
    """Option names and the levels where the curriculum splits into options."""
    by_level = {}
    for (lvl, _sem, opt) in curriculum_db:
        if not _is_common(opt):
            by_level.setdefault(lvl, set()).add(opt)
    return {
        "options": sorted({o for s in by_level.values() for o in s}),
        "levels": sorted(by_level),
    }

# -----------------------------------------------------
# WHAT HAPPENS IF YOU FAIL A COURSE (curriculum order only)
# -----------------------------------------------------
def _slot(level, semester) -> int | None:
    """Position in the five-year timeline: 100L first = 1 ... 500L second = 10."""
    sem = {"first": 1, "second": 2}.get(str(semester).strip().lower())
    m = re.match(r"\s*([1-5])", str(level))
    if not sem or not m:
        return None
    return (int(m.group(1)) - 1) * 2 + sem


def slot_label(slot: int) -> str:
    if slot > 10:
        return "after 500L (an extra session)"
    year = (slot - 1) // 2 + 1
    return f"{year}00L {'first' if slot % 2 else 'second'} semester"


def _next_run(normal_slot: int, earliest: int) -> int:
    """A course only runs in its own semester each year: its first run at or after `earliest`."""
    if earliest <= normal_slot:
        return normal_slot
    return earliest if (earliest - normal_slot) % 2 == 0 else earliest + 1


def _build_course_slots() -> dict[str, int]:
    slots: dict[str, int] = {}
    for (lvl, sem, _opt), data in curriculum_db.items():
        slot = _slot(lvl, sem)
        if slot is None:                    # restricted electives have no fixed semester
            continue
        for c in data.get("courses", []):
            code = _norm_code(c.get("code", ""))
            if code and (code not in slots or slot < slots[code]):
                slots[code] = slot
    return slots


COURSE_SLOTS = _build_course_slots()


def _build_course_options() -> dict[str, set[str]]:
    """Which options take each course. '*' means every option."""
    out: dict[str, set[str]] = {}
    for data in _unique_data():
        sharing = _keys_sharing(data)
        if len(sharing) > 1 or all(_is_common(o) for o in sharing):
            label = {"*"}
        else:
            label = {str(o) for o in sharing if not _is_common(o)}
        for c in data.get("courses", []):
            out.setdefault(_norm_code(c.get("code", "")), set()).update(label)
    return out


COURSE_OPTIONS = _build_course_options()


def applies_to_option(code: str, option: str | None) -> bool:
    opts = COURSE_OPTIONS.get(_norm_code(code))
    if not opts:
        return False
    return option is None or "*" in opts or option in opts


def get_failure_impact(code: str, option: str | None = None) -> dict | None:
    """Timetable consequences of failing a course, from the curriculum order alone.
    Assumes the course is retaken the next time it runs (one year later), that a dependent
    course can only be registered after its prerequisite is passed, and that every listed
    prerequisite is required. With `option`, only that option's courses are considered."""
    target = _norm_code(code)
    start = COURSE_SLOTS.get(target)
    if start is None:
        return None
    if option and not applies_to_option(target, option):
        return {"code": target, "option": option, "not_in_option": True}

    new_slot = {target: start + 2}
    for _ in range(25):                      # relax until nothing changes (the chain is a DAG)
        changed = False
        for pre, dependents in _DEPENDENTS.items():
            if pre not in new_slot:
                continue
            for dep in dependents:
                normal = COURSE_SLOTS.get(dep)
                if normal is None or dep == target:
                    continue
                if option and not applies_to_option(dep, option):
                    continue
                run = _next_run(normal, max(normal, new_slot[pre] + 1))
                if run > normal and run > new_slot.get(dep, 0):
                    new_slot[dep] = run
                    changed = True
        if not changed:
            break

    moved = []
    for dep, run in new_slot.items():
        if dep == target:
            continue
        info = get_single_course(dep) or {}
        moved.append({"code": dep, "title": info.get("title", ""),
                      "from": COURSE_SLOTS[dep], "to": run})
    moved.sort(key=lambda m: (m["to"], m["code"]))

    last = max([new_slot[target]] + [m["to"] for m in moved])
    own = get_single_course(target) or {}
    unplaced = sorted(d for d in _DEPENDENTS.get(target, ()) if d not in COURSE_SLOTS)
    return {
        "code": target, "title": own.get("title", ""), "option": option, "not_in_option": False,
        "start": start, "retake": new_slot[target],
        "moved": moved, "last": last, "past_end": last > 10, "unplaced": unplaced,
    }


def get_failure_impacts(code: str, option: str | None = None) -> list[tuple[list, dict]]:
    """[(option names, impact)]. One entry when the answer is the same for every option."""
    target = _norm_code(code)
    if option:
        imp = get_failure_impact(target, option)
        return [([option], imp)] if imp else []

    options = [o for o in get_options()["options"] if applies_to_option(target, o)] or [None]
    groups: list[list] = []                  # [labels, impact, signature]
    for o in options:
        imp = get_failure_impact(target, o)
        if imp is None:
            return []
        sig = (imp["retake"], tuple((m["code"], m["to"]) for m in imp["moved"]),
               imp["past_end"], tuple(imp["unplaced"]))
        for g in groups:
            if g[2] == sig:
                g[0].append(o)
                break
        else:
            groups.append([[o], imp, sig])
    return [(g[0], g[1]) for g in groups]