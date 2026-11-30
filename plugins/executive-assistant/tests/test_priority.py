"""Tests for scripts/priority.py. Run: python -m unittest discover -s plugins/executive-assistant/tests"""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import priority  # noqa: E402

MON = date(2026, 11, 30)
THU = date(2026, 12, 3)


def by_id(result):
    return {x.get("id") or x.get("group"): x for x in result["ranked"]}


class RankTests(unittest.TestCase):
    def test_release_security_review_beats_support_task(self):
        items = [
            {"id": "t-0005", "source": "task", "title": "Feed help for Alex", "kind": "customer", "estimate_min": 60},
            {"id": "gh:1538", "group": "SEC-76", "source": "github", "title": "Review SEC-76 PR",
             "kind": "security", "in_release": True, "waiting_since": "2026-11-27", "estimate_min": 30},
        ]
        r = priority.rank(items, MON, THU)
        self.assertEqual(r["ranked"][0]["group"], "SEC-76")
        self.assertEqual(r["ranked"][0]["tier"], "now")

    def test_group_merges_linear_and_prs(self):
        items = [
            {"id": "linear:SEC-76", "group": "SEC-76", "source": "linear", "kind": "review", "url": "L"},
            {"id": "gh:1537", "group": "SEC-76", "source": "github", "kind": "security", "in_release": True, "url": "A", "estimate_min": 20},
            {"id": "gh:1538", "group": "SEC-76", "source": "github", "kind": "security", "url": "B", "estimate_min": 20},
        ]
        r = priority.rank(items, MON, THU)
        self.assertEqual(len(r["ranked"]), 1)
        it = r["ranked"][0]
        self.assertEqual(it["urls"], ["L", "A", "B"])
        self.assertEqual(it["kind"], "security")
        self.assertTrue(it["in_release"])
        self.assertEqual(it["estimate_min"], 40)

    def test_people_first_flips_order(self):
        items = [
            {"id": "q", "kind": "question", "from_role": "team"},
            {"id": "s", "kind": "security"},
        ]
        self.assertEqual(priority.rank(items, MON, order="release_first")["ranked"][0]["id"], "s")
        self.assertEqual(priority.rank(items, MON, order="people_first")["ranked"][0]["id"], "q")

    def test_overdue_and_ceo_bonus(self):
        items = [
            {"id": "a", "kind": "due_work"},
            {"id": "b", "kind": "due_work", "due": "2026-11-26"},
            {"id": "c", "kind": "due_work", "from_role": "ceo"},
        ]
        r = by_id(priority.rank(items, MON))
        self.assertGreater(r["b"]["score"], r["c"]["score"])
        self.assertGreater(r["c"]["score"], r["a"]["score"])
        self.assertTrue(any("overdue" in x for x in r["b"]["reasons"]))

    def test_fyi_never_planned(self):
        r = priority.rank([{"id": "x", "kind": "fyi", "due": "2026-11-30"}], MON)
        self.assertEqual(r["ranked"][0]["tier"], "fyi")
        self.assertEqual(r["summary"]["now"], 0)

    def test_capacity_pushes_to_week(self):
        items = [{"id": f"i{n}", "kind": "security", "estimate_min": 60} for n in range(4)]
        r = priority.rank(items, MON, capacity_min=150, speed=1.0)
        tiers = [x["tier"] for x in r["ranked"]]
        self.assertEqual(tiers, ["now", "today", "week", "week"])
        self.assertIn("does not fit today's free time", r["ranked"][2]["reasons"])

    def test_today_cap_five(self):
        items = [{"id": f"i{n}", "kind": "review"} for n in range(8)]
        r = priority.rank(items, MON)
        self.assertEqual(r["summary"]["now"] + r["summary"]["today"], 5)

    def test_waiting_age_capped(self):
        r = priority.rank([{"id": "w", "kind": "review", "waiting_since": "2026-10-01"}], MON)
        self.assertTrue(any("+14" in x for x in r["ranked"][0]["reasons"]))

    def test_release_imminent(self):
        r = priority.rank([{"id": "x", "kind": "review", "in_release": True}], date(2026, 12, 2), THU)
        self.assertTrue(any("+25" in x for x in r["ranked"][0]["reasons"]))

    def test_bad_kind_and_date(self):
        with self.assertRaises(priority.BadInput):
            priority.rank([{"id": "x", "kind": "nope"}], MON)
        with self.assertRaises(priority.BadInput):
            priority.rank([{"id": "x", "kind": "review", "due": "Friday"}], MON)

    def test_open_incident_beats_stacked_release_blocker(self):
        items = [
            {"id": "rb", "kind": "release_blocker", "priority": 1, "due": "2026-11-30",
             "blocks_others": True, "in_release": True, "waiting_since": "2026-11-30"},
            {"id": "inc", "kind": "incident", "from_role": "bot", "estimate_min": 20},
        ]
        r = priority.rank(items, MON, THU)
        self.assertEqual(r["ranked"][0]["id"], "inc")
        self.assertFalse(any("bot" in x for x in r["ranked"][0]["reasons"]))

    def test_assigned_overdue_work_gets_no_waiting_bonus(self):
        r = priority.rank([{"id": "p", "kind": "security", "due": "2026-11-27",
                            "waiting_since": "2026-11-10", "from_role": "self"}], MON)
        self.assertFalse(any("waiting" in x for x in r["ranked"][0]["reasons"]))

    def test_ceo_deadline_today_beats_overdue_project(self):
        items = [
            {"id": "pentest", "kind": "security", "priority": 2, "due": "2026-11-27", "estimate_min": 60},
            {"id": "board", "kind": "question", "from_role": "ceo", "due": "2026-11-30", "estimate_min": 30},
        ]
        r = priority.rank(items, MON)
        self.assertEqual(r["ranked"][0]["id"], "board")

    def test_long_overdue_says_redate(self):
        r = priority.rank([{"id": "x", "kind": "due_work", "due": "2026-11-02"}], MON)
        self.assertTrue(any("re-date" in x for x in r["ranked"][0]["reasons"]))

    def test_quick_replies_do_not_use_today_slots(self):
        items = [{"id": f"r{n}", "kind": "review", "priority": 1, "estimate_min": 30} for n in range(5)]
        items.append({"id": "q", "kind": "question", "from_role": "ceo", "estimate_min": 5})
        r = by_id(priority.rank(items, MON))
        self.assertEqual(r["q"]["tier"], "quick")
        self.assertEqual(sum(1 for x in r.values() if x["tier"] in ("now", "today")), 5)

    def test_cli(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"items": [{"id": "a", "kind": "incident"}]}, f)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = priority.main(["score", "--input", f.name, "--today", "2026-11-30"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buf.getvalue())["ranked"][0]["tier"], "now")
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = priority.main(["score", "--input", f.name, "--today", "bad"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
