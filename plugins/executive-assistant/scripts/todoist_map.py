"""How the assistant's task model maps onto Todoist.

Used when the ``task_backend`` setting is ``todoist``. The claude.ai Todoist
connector does the reads and writes; this module only translates, so every
skill and Day Desk read the same lists the same way.

    Now        label ``now``, one task only (it is also due today)
    Today      due today or overdue; Now plus Today hold at most five
    This week  due later this week (up to Sunday)
    Later      no due date (a due date past this week also reads as Later)
    Parked     label ``parked``, at most three
    Waiting    label ``waiting``; not counted toward Today
    Priority   high p1, med p2, low p3 (p4 reads as low)
    Estimate   the task's duration
    First step the description line ``First step: ...``
    Source     the description line ``Source: <link>``

Tasks are completed, never deleted. Standard library only.
"""
import datetime as dt
import re

LABEL_NOW, LABEL_PARKED, LABEL_WAITING = "now", "parked", "waiting"
OUR_LABELS = (LABEL_NOW, LABEL_PARKED, LABEL_WAITING)
TO_P = {"high": "p1", "med": "p2", "low": "p3"}
FROM_P = {"p1": "high", "p2": "med", "p3": "low", "p4": "low"}
POINTS_P = {"p1": 3, "p2": 2, "p3": 1, "p4": 1}
TODAY_CAP = 5
PARK_CAP = 3
LIST_ORDER = ("now", "today", "week", "later")

FIRST_STEP = re.compile(r"^\s*first step\s*:\s*(.+?)\s*$", re.I)
NEXT_STEP = re.compile(r"^\s*next step\s*:\s*(.+?)\s*$", re.I)
SOURCE = re.compile(r"^\s*source\s*:\s*(.+?)\s*$", re.I)
LINK = re.compile(r"\((https?://[^)\s]+)\)|(https?://[^\s)\]>]+)")


def week_end(today):
    """Sunday of today's week."""
    return today + dt.timedelta(days=6 - today.weekday())


def week_due(today):
    """The day a 'this week' task without a day gets: Friday, or Sunday from Friday on.

    From Friday on, Friday would put the task in Today, so it gets Sunday.
    """
    friday = today + dt.timedelta(days=4 - today.weekday())
    return friday if today < friday else week_end(today)


def priority_to_p(priority):
    if priority in (None, ""):
        return None
    p = str(priority).lower()
    if p in FROM_P:
        return p
    if p not in TO_P:
        raise ValueError(f"Priority must be high, med or low (or p1 to p4), not '{priority}'.")
    return TO_P[p]


def duration_text(minutes):
    if not minutes:
        return None
    h, m = divmod(int(minutes), 60)
    return f"{h}h{m}m" if h and m else f"{h}h" if h else f"{m}m"


def duration_minutes(value):
    """'1h15m', '90m', '1.5h', 45, {'amount': 45, 'unit': 'minute'} -> minutes."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, dict):
        amount = value.get("amount")
        if amount is None:
            return None
        return int(amount) * (1440 if str(value.get("unit", "minute")).startswith("day") else 1)
    s = str(value).strip().lower()
    if s.isdigit():
        return int(s)
    m = re.fullmatch(r"(\d+)\s*d", s)
    if m:
        return int(m.group(1)) * 1440
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)\s*h)?\s*(?:(\d+)\s*m(?:in)?)?", s)
    if m and (m.group(1) or m.group(2)):
        return int(round(float(m.group(1) or 0) * 60)) + int(m.group(2) or 0)
    return None


def build_description(first_step=None, source=None, notes=None, next_step=None):
    """First step on line one, then the source link, then free notes."""
    lines = []
    if first_step:
        lines.append(f"First step: {first_step.strip()}")
    if next_step:
        lines.append(f"Next step: {next_step.strip()}")
    if source:
        lines.append(f"Source: {source.strip()}")
    if notes:
        lines.append(str(notes).strip())
    return "\n".join(lines)


def read_description(text):
    """-> (first_step, next_step, source, notes) from a task description."""
    first = nxt = source = None
    rest = []
    for line in str(text or "").replace("\r\n", "\n").split("\n"):
        m = FIRST_STEP.match(line)
        if m and first is None:
            first = m.group(1)
            continue
        m = NEXT_STEP.match(line)
        if m and nxt is None:
            nxt = m.group(1)
            continue
        m = SOURCE.match(line)
        if m and source is None:
            link = LINK.search(m.group(1))
            source = (link.group(1) or link.group(2)) if link else m.group(1)
            continue
        rest.append(line)
    notes = "\n".join(rest).strip()
    if source is None:
        link = LINK.search(notes)
        if link:
            source = link.group(1) or link.group(2)
    return first, nxt, source, notes


def merge_description(current, first_step=None, source=None, next_step=None):
    """Replace only the lines we own, keep the rest of the user's text."""
    old_first, old_next, old_source, notes = read_description(current)
    old_has_source_line = any(SOURCE.match(l) for l in str(current or "").split("\n"))
    keep_source = source if source is not None else (old_source if old_has_source_line else None)
    return build_description(first_step if first_step is not None else old_first,
                             keep_source,
                             notes,
                             next_step if next_step is not None else old_next)


def due_date(task):
    """The task's due day as a date, or None."""
    due = task.get("due")
    raw = None
    if isinstance(due, dict):
        raw = due.get("date") or due.get("datetime")
    elif isinstance(due, str):
        raw = due
    raw = raw or task.get("dueDate") or task.get("due_date")
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def labels_of(task):
    labels = task.get("labels") or []
    return [str(l) for l in labels if l not in (None, "")]


def classify(task, today):
    """Which list a Todoist task belongs to: now, today, week or later."""
    labels = labels_of(task)
    due = due_date(task)
    if LABEL_NOW in labels:
        return "now"
    if due and due <= today:
        return "today"
    if due and due <= week_end(today):
        return "week"
    return "later"


def normalize(task, today):
    """A Todoist task -> the summary shape the skills and Day Desk read."""
    first, nxt, source, notes = read_description(task.get("description"))
    labels = labels_of(task)
    due = due_date(task)
    p = str(task.get("priority") or "p4").lower()
    if p.isdigit():           # REST API numbers: 4 is p1
        p = {"4": "p1", "3": "p2", "2": "p3", "1": "p4"}.get(p, "p4")
    est = duration_minutes(task.get("duration"))
    out = {
        "id": str(task.get("id")),
        "title": task.get("content") or task.get("title") or "",
        "list": classify(task, today),
        "priority": FROM_P.get(p, "low"),
        "p": p,
        "due": due.isoformat() if due else None,
        "overdue": bool(due and due < today),
        "estimate_min": est,
        "estimate": duration_text(est),
        "first_step": first,
        "next_step": nxt,
        "source": source,
        "notes": notes or None,
        "description": task.get("description") or "",
        "labels": labels,
        "tags": [l for l in labels if l not in OUR_LABELS],
        "parked": LABEL_PARKED in labels,
        "waiting": LABEL_WAITING in labels,
        "backend": "todoist",
    }
    url = task.get("url")
    out["url"] = url or f"https://app.todoist.com/app/task/{out['id']}"
    return {k: v for k, v in out.items() if v is not None or k in ("due", "estimate_min")}


def extract_tasks(data):
    """Accept a find-tasks result, a list of them, or a bare list of tasks."""
    if isinstance(data, dict):
        for key in ("tasks", "results", "items"):
            if isinstance(data.get(key), list):
                return list(data[key])
        if data.get("id") and (data.get("content") or data.get("title")):
            return [data]
        return []
    if isinstance(data, list):
        out = []
        for item in data:
            if isinstance(item, dict) and ("tasks" in item or "results" in item):
                out += extract_tasks(item)
            elif isinstance(item, dict):
                out.append(item)
        return out
    return []


def snapshot(raw_tasks, today):
    """Sorted lists, counts and limit problems from raw Todoist tasks."""
    seen, tasks = set(), []
    for t in raw_tasks:
        if not isinstance(t, dict) or t.get("id") is None or str(t.get("id")) in seen:
            continue
        if t.get("checked") or t.get("isCompleted") or t.get("completed"):
            continue
        seen.add(str(t["id"]))
        tasks.append(normalize(t, today))
    rank = {k: i for i, k in enumerate(LIST_ORDER)}
    prio = {"high": 0, "med": 1, "low": 2}
    tasks.sort(key=lambda t: (rank.get(t["list"], 9), prio.get(t["priority"], 1), t.get("due") or "9999", t["title"]))
    active = [t for t in tasks if not t["waiting"]]
    now = [t for t in active if t["list"] == "now"]
    today_used = sum(1 for t in active if t["list"] in ("now", "today"))
    parked = [t for t in tasks if t["parked"]]
    problems = []
    if len(now) > 1:
        problems.append(f"{len(now)} tasks have the now label. Keep it on one: "
                        + ", ".join(t["title"] for t in now) + ".")
    if today_used > TODAY_CAP:
        problems.append(f"Now plus Today hold {today_used} tasks. The limit is {TODAY_CAP}.")
    if len(parked) > PARK_CAP:
        problems.append(f"{len(parked)} tasks are parked. The limit is {PARK_CAP}.")
    return {
        "backend": "todoist",
        "tasks": tasks,
        "now": now[0] if now else None,
        "today": [t for t in active if t["list"] == "today"],
        "week": [t for t in active if t["list"] == "week"],
        "later": [t for t in active if t["list"] == "later"],
        "parked": parked,
        "waiting": [t for t in tasks if t["waiting"]],
        "overdue": [t for t in active if t["overdue"]],
        "counts": {k: sum(1 for t in active if t["list"] == k) for k in LIST_ORDER}
        | {"parked": len(parked), "waiting": len(tasks) - len(active)},
        "today_cap": TODAY_CAP,
        "today_used": today_used,
        "today_full": today_used >= TODAY_CAP,
        "park_full": len(parked) >= PARK_CAP,
        "problems": problems,
    }


def task_args(today, title=None, list_name=None, priority=None, due=None, estimate_min=None,
              first_step=None, source=None, notes=None, next_step=None, labels=None,
              current_description=None, parked=None, waiting=None, for_update=False, tags=None):
    """The fields for one add-tasks or update-tasks entry.

    labels: the task's current labels (update) so ours can be added or removed
    without dropping the user's own. Returns only the fields that change.
    """
    out = {}
    if title:
        out["content"] = title
    if for_update:
        if any(v is not None for v in (first_step, source, next_step)):
            out["description"] = merge_description(current_description, first_step, source, next_step)
    else:
        desc = build_description(first_step, source, notes, next_step)
        if desc:
            out["description"] = desc
    p = priority_to_p(priority)
    if p:
        out["priority"] = p
    if estimate_min:
        out["duration"] = duration_text(estimate_min)
    if due:
        out["dueString"] = due
    elif list_name in ("now", "today"):
        out["dueString"] = today.isoformat()
    elif list_name == "week":
        out["dueString"] = week_due(today).isoformat()
    elif list_name == "later" and for_update:
        out["dueString"] = "remove"
    new_labels = list(labels or [])
    touched = False
    for tag in tags or []:
        if tag and tag not in new_labels:
            new_labels.append(tag)
            touched = True
    if list_name is not None:
        if list_name == "now" and LABEL_NOW not in new_labels:
            new_labels.append(LABEL_NOW)
            touched = True
        elif list_name != "now" and LABEL_NOW in new_labels:
            new_labels.remove(LABEL_NOW)
            touched = True
    for flag, name in ((parked, LABEL_PARKED), (waiting, LABEL_WAITING)):
        if flag is True and name not in new_labels:
            new_labels.append(name)
            touched = True
            if name == LABEL_PARKED and LABEL_NOW in new_labels:
                new_labels.remove(LABEL_NOW)
        elif flag is False and name in new_labels:
            new_labels.remove(name)
            touched = True
    if touched or (not for_update and new_labels):
        out["labels"] = new_labels
    return out
