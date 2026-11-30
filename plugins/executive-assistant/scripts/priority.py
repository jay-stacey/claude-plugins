#!/usr/bin/env python3
"""Score and rank work items from every source for the morning brief.

The brief collects items from email, Linear, GitHub, Slack, Jira, the
calendar and the user's own task list. This script puts them on one scale so
the plan is the same every run and the user can see why an item ranks where
it does.

Input: a JSON file with {"items": [...]} (see docs/brief-contract.md,
"ScoreInput"). Output: JSON with the ranked items, each with a score, a tier
(now, today, quick, week, later, fyi) and the reasons behind the score.

Usage:
  python priority.py score --input items.json --today 2026-11-30 \
      [--release-date 2026-12-03] [--order release_first|people_first] \
      [--capacity-min 240] [--speed 1.4] [--weights weights.json]

Exit codes: 0 ok, 2 bad input.
"""
import argparse
import json
import sys
from datetime import date, timedelta

# Base points per kind of work. Two orders, picked by the user. The
# release_first order is the default: in a release week the CTO clears the
# release path before anything else, then unblocks people.
ORDERS = {
    "release_first": {
        "incident": 160,
        "security": 85,
        "release_blocker": 85,
        "review": 65,
        "question": 60,
        "customer": 55,
        "due_work": 40,
        "decision": 45,
        "project": 25,
        "admin": 20,
        "read": 10,
        "fyi": 0,
    },
    "people_first": {
        "incident": 160,
        "review": 80,
        "question": 78,
        "security": 75,
        "release_blocker": 75,
        "customer": 60,
        "decision": 50,
        "due_work": 40,
        "project": 25,
        "admin": 20,
        "read": 10,
        "fyi": 0,
    },
}

ROLE_BONUS = {"ceo": 12, "team": 6, "customer": 6, "vendor": 0, "bot": -10, "self": 0}
PRIORITY_BONUS = {1: 15, 2: 8, 3: 2, 4: 0, 0: 0,
                  "urgent": 15, "high": 8, "med": 2, "medium": 2, "low": 0, "none": 0}
KINDS = set(ORDERS["release_first"])
NOW_MIN_SCORE = 40     # below this, nothing is worth being the one Now task
TODAY_MIN_SCORE = 40
WEEK_MIN_SCORE = 25
TODAY_MAX = 5          # Now plus Today, matches the task store's cap
QUICK_MAX_MIN = 10     # a reply or yes/no this short goes in the quick batch
QUICK_KINDS = ("question", "decision", "admin")
# Someone is waiting on the user only for these kinds of work. An overdue
# project assigned to the user is late, but no person sits blocked on it.
WAITING_KINDS = ("review", "question", "decision", "customer", "release_blocker")
# Alerts and security notices come from bots by nature; never mark them down.
NO_BOT_PENALTY = ("incident", "security", "release_blocker")
OTHERS = ("ceo", "team", "customer")


class BadInput(Exception):
    pass


def parse_day(value, field, item_id):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        raise BadInput(f"{item_id}: {field} '{value}' is not YYYY-MM-DD")


def workdays_between(start, end):
    """Workdays from start (exclusive) to end (inclusive). Negative if end is earlier."""
    if end == start:
        return 0
    step = 1 if end > start else -1
    d, n = start, 0
    while d != end:
        d += timedelta(days=step)
        if d.weekday() < 5:
            n += step
    return n


def score_item(item, today, release_date, base, weights):
    iid = item.get("id") or item.get("url") or item.get("title") or "?"
    kind = item.get("kind", "due_work")
    if kind not in KINDS:
        raise BadInput(f"{iid}: unknown kind '{kind}'. Use one of: {', '.join(sorted(KINDS))}")
    reasons = []
    score = base[kind]
    reasons.append(f"{kind.replace('_', ' ')} +{base[kind]}")

    if kind == "fyi":
        return 0, ["fyi, no action"]

    role = item.get("from_role")
    if role in ROLE_BONUS and ROLE_BONUS[role] and not (role == "bot" and kind in NO_BOT_PENALTY):
        score += ROLE_BONUS[role]
        reasons.append(f"from {role} {ROLE_BONUS[role]:+d}")

    pr = item.get("priority")
    if isinstance(pr, str) and pr.isdigit():
        pr = int(pr)
    if pr in PRIORITY_BONUS and PRIORITY_BONUS[pr]:
        score += PRIORITY_BONUS[pr]
        reasons.append(f"priority {pr} +{PRIORITY_BONUS[pr]}")

    due = parse_day(item.get("due"), "due", iid)
    if due:
        wd = workdays_between(today, due)
        if due < today and -wd <= 5:
            bonus = weights.get("overdue", 20)
            reasons.append(f"overdue since {due} +{bonus}")
        elif due < today:
            bonus = weights.get("long_overdue", 10)
            reasons.append(f"overdue {-wd} workdays: re-date or drop it +{bonus}")
        elif due == today:
            bonus = weights.get("due_today", 30)
            reasons.append(f"due today +{bonus}")
            if role in OTHERS:
                bonus += 15
                reasons.append(f"{role}'s deadline is today +15")
        elif wd <= 2:
            bonus = weights.get("due_soon", 10)
            reasons.append(f"due in {wd} workday(s) +{bonus}")
        elif wd <= 5:
            bonus = weights.get("due_week", 5)
            reasons.append(f"due this week +{bonus}")
        else:
            bonus = 0
        score += bonus

    if item.get("in_release") and release_date:
        wd = workdays_between(today, release_date)
        if 0 <= wd <= 1:
            bonus = weights.get("release_imminent", 25)
            reasons.append(f"in the release on {release_date} +{bonus}")
        elif 0 <= wd <= 4:
            bonus = weights.get("release_week", 15)
            reasons.append(f"in this week's release +{bonus}")
        else:
            bonus = 5
            reasons.append(f"in a planned release +{bonus}")
        score += bonus

    if item.get("blocks_others"):
        bonus = weights.get("blocks_others", 10)
        score += bonus
        reasons.append(f"someone is blocked on you +{bonus}")

    since = parse_day(item.get("waiting_since"), "waiting_since", iid)
    waited_on = kind in WAITING_KINDS or item.get("blocks_others")
    if since and since <= today and waited_on:
        days = workdays_between(since, today)
        bonus = min(14, 2 * days)
        if bonus:
            score += bonus
            reasons.append(f"waiting {days} workday(s) +{bonus}")

    est = item.get("estimate_min")
    if isinstance(est, (int, float)) and 0 < est <= 15 and kind in ("question", "review", "decision", "admin", "customer"):
        score += 4
        reasons.append("quick, under 15 min +4")

    return score, reasons


def merge_groups(items):
    """Join items that share a `group` key, e.g. a Linear issue and its PRs."""
    merged, order = {}, []
    for it in items:
        key = it.get("group") or it.get("id") or it.get("url") or json.dumps(it, sort_keys=True)
        if key not in merged:
            new = dict(it)
            new["urls"] = [it["url"]] if it.get("url") else []
            new["sources"] = [it.get("source")] if it.get("source") else []
            new["members"] = [it.get("id")] if it.get("id") else []
            merged[key] = new
            order.append(key)
            continue
        m = merged[key]
        if it.get("url") and it["url"] not in m["urls"]:
            m["urls"].append(it["url"])
        if it.get("source") and it["source"] not in m["sources"]:
            m["sources"].append(it["source"])
        if it.get("id"):
            m["members"].append(it["id"])
        # The joined item keeps the strongest signal of each kind.
        for flag in ("in_release", "blocks_others"):
            m[flag] = bool(m.get(flag) or it.get(flag))
        for f in ("due", "waiting_since"):
            if it.get(f) and (not m.get(f) or it[f] < m[f]):
                m[f] = it[f]
        if it.get("estimate_min"):
            m["estimate_min"] = (m.get("estimate_min") or 0) + it["estimate_min"]
        m.setdefault("_kinds", [m.get("kind")]).append(it.get("kind"))
    return [merged[k] for k in order]


def rank(items, today, release_date=None, order="release_first", capacity_min=None,
         speed=1.0, weights=None):
    if order not in ORDERS:
        raise BadInput(f"unknown order '{order}'. Use release_first or people_first")
    base = dict(ORDERS[order])
    weights = weights or {}
    base.update({k: v for k, v in weights.get("kinds", {}).items() if k in base})

    out = []
    for it in merge_groups(items):
        kinds = [k for k in it.pop("_kinds", [it.get("kind")]) if k]
        best, best_reasons = None, []
        for k in kinds or ["due_work"]:
            s, r = score_item({**it, "kind": k}, today, release_date, base, weights)
            if best is None or s > best:
                best, best_reasons, it["kind"] = s, r, k
        it["score"] = best
        it["reasons"] = best_reasons
        out.append(it)

    # Stable tie-break: earlier due, then longer waiting, then input order.
    # An open incident always goes first: nothing else matters while production
    # is down. Then score, then earlier due, then longer waiting.
    out.sort(key=lambda x: (x["kind"] != "incident", -x["score"], x.get("due") or "9999",
                            x.get("waiting_since") or "9999"))

    used = 0.0
    picked = 0
    for it in out:
        if it["kind"] == "fyi" or it["score"] <= 0:
            it["tier"] = "fyi"
            continue
        cost = (it.get("estimate_min") or 30) * speed
        fits = capacity_min is None or used + cost <= capacity_min
        est = it.get("estimate_min")
        if (it["kind"] in QUICK_KINDS and isinstance(est, (int, float)) and 0 < est <= QUICK_MAX_MIN
                and it["score"] >= TODAY_MIN_SCORE and fits and picked > 0):
            # Short replies go in one batch so they do not crowd out real work.
            it["tier"] = "quick"
            used += cost
            continue
        if picked == 0 and it["score"] >= NOW_MIN_SCORE and fits:
            it["tier"] = "now"
        elif picked < TODAY_MAX and it["score"] >= TODAY_MIN_SCORE and fits:
            it["tier"] = "today"
        elif it["score"] >= WEEK_MIN_SCORE:
            it["tier"] = "week"
            if not fits and it["score"] >= TODAY_MIN_SCORE:
                it["reasons"].append("does not fit today's free time")
            continue
        else:
            it["tier"] = "later"
            continue
        used += cost
        picked += 1

    for i, it in enumerate(out, 1):
        it["rank"] = i
    summary = {t: sum(1 for x in out if x["tier"] == t) for t in ("now", "today", "quick", "week", "later", "fyi")}
    summary["planned_min"] = round(used)
    return {"ranked": out, "summary": summary, "order": order,
            "release_date": release_date.isoformat() if release_date else None}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sc = sub.add_parser("score", help="Rank items. Prints JSON.")
    sc.add_argument("--input", required=True)
    sc.add_argument("--today", required=True)
    sc.add_argument("--release-date", dest="release_date")
    sc.add_argument("--order", default="release_first")
    sc.add_argument("--capacity-min", dest="capacity_min", type=float)
    sc.add_argument("--speed", type=float, default=1.0)
    sc.add_argument("--weights", help="JSON file with overrides")
    args = ap.parse_args(argv)
    try:
        with open(args.input, encoding="utf-8") as f:
            data = json.load(f)
        items = data["items"] if isinstance(data, dict) else data
        if not isinstance(items, list):
            raise BadInput("input needs an 'items' list")
        weights = {}
        if args.weights:
            with open(args.weights, encoding="utf-8") as f:
                weights = json.load(f)
        today = date.fromisoformat(args.today)
        rel = date.fromisoformat(args.release_date) if args.release_date else None
        result = rank(items, today, rel, args.order, args.capacity_min, args.speed, weights)
    except (BadInput, ValueError, KeyError, OSError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}))
        return 2
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
