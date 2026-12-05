"""Builds the 'Today's tasks' plan from subjects, chapters and exams."""
from datetime import date, timedelta
from math import ceil

MAX_CATCH_UP = 3  # never pile more than this on an overdue subject in one day


def words(name):
    key = name.lower().split("(")[0].split("/")[0].strip()
    return "mathematics" if key in ("maths", "math") else key


def next_exam_for(subject_name, exams, today):
    key = words(subject_name)
    upcoming = [e for e in exams
                if words(e["subject"]) == key and e["exam_date"] >= today.isoformat()]
    return min(upcoming, key=lambda e: e["exam_date"], default=None)


def build_plan(subjects, exams, today):
    """subjects: dicts with a 'chapters' list. Returns plan blocks in time order."""
    blocks = []
    for s in subjects:
        done_today = [c for c in s["chapters"] if c["done_on"] == today.isoformat()]
        pending = [c for c in s["chapters"] if not c["done_on"]]
        exam = next_exam_for(s["name"], exams, today)
        exam_in = (date.fromisoformat(exam["exam_date"]) - today).days if exam else None

        # Finish by the target date, or the day before the exam if that is sooner.
        deadline = date.fromisoformat(s["target_date"])
        if exam:
            deadline = min(deadline, max(today, date.fromisoformat(exam["exam_date"]) - timedelta(days=1)))
        days_left = (deadline - today).days + 1

        remaining = len(pending) + len(done_today)  # as it stood this morning
        behind = bool(pending) and days_left <= 0
        if behind:
            quota = min(remaining, MAX_CATCH_UP)
        else:
            quota = ceil(remaining / max(days_left, 1))
        todo = done_today + pending[:max(quota - len(done_today), 0)]

        if todo:
            kind = "study"
            advice = "Read, make short notes, then solve questions without looking."
        elif not s["chapters"]:
            kind = "setup"
            advice = "Add chapters to this subject so a daily target can be set."
        elif not pending:
            kind = "revise"
            advice = "All chapters done. Revise your notes and solve a sample paper."
        else:
            continue
        if exam_in is not None and exam_in <= 3:
            advice = "Exam is close: revise notes, formulas and past mistakes first."

        blocks.append({
            "subject_id": s["id"], "subject": s["name"], "start": s["study_time"],
            "minutes": s["minutes"], "kind": kind, "chapters": todo, "advice": advice,
            "behind": behind, "exam_in": exam_in,
        })
    blocks.sort(key=lambda b: b["start"])

    previous_end = -1
    for b in blocks:
        hours, mins = map(int, b["start"].split(":"))
        start = hours * 60 + mins
        b["overlaps"] = start < previous_end
        previous_end = max(previous_end, start + b["minutes"])
    return blocks
