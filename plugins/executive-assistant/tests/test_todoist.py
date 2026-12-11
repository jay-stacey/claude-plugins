"""Tests for the Todoist task backend: todoist_map.py, the tasks.py commands,
Day Desk in Todoist mode, and the chat's Todoist allow-list.

Run: python -m unittest discover -s plugins/executive-assistant/tests
"""
import datetime as dt
import http.client
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "dashboard"))
# The other suites run the markdown store; keep the user's own setting out.
os.environ["CLAUDE_PLUGIN_OPTION_TASK_BACKEND"] = "markdown"
import tasks  # noqa: E402
import todoist_map as tm  # noqa: E402
import chat  # noqa: E402
import server  # noqa: E402

NOW = "2026-12-10T09:00"            # a Thursday
TODAY = dt.date(2026, 12, 10)
TOKEN = "test-token-todoist"


def raw(id_, content, due=None, p="p4", labels=None, duration=None, description=""):
    t = {"id": id_, "content": content, "priority": p, "description": description}
    if due:
        t["dueDate"] = due
    if labels:
        t["labels"] = labels
    if duration:
        t["duration"] = duration
    return t


SAMPLE = {"tasks": [
    raw("a1", "Review PRs", "2026-12-10T15:00:00", "p1", ["now"], "1h15m",
        "First step: Open PR 1538 and read the description\nSource: https://github.com/o/r/pull/1538\nMore notes"),
    raw("a2", "Kijiji date", "2026-12-09", "p3", None, "15m", "[CS-1](https://x.atlassian.net/browse/CS-1)"),
    raw("a3", "Week thing", "2026-12-12", "p2"),
    raw("a4", "Someday", None, "p4", ["parked", "admin"]),
    raw("a5", "Wait on Colin", "2026-12-10", "p2", ["waiting"]),
    raw("a6", "Next month", "2027-01-20", "p2"),
], "hasMore": False}


class MappingTests(unittest.TestCase):
    def test_lists_follow_labels_and_due_dates(self):
        snap = tm.snapshot(SAMPLE["tasks"], TODAY)
        lists = {t["id"]: t["list"] for t in snap["tasks"]}
        self.assertEqual(lists, {"a1": "now", "a2": "today", "a3": "week", "a4": "later",
                                 "a5": "today", "a6": "later"})
        self.assertEqual(snap["now"]["id"], "a1")
        self.assertEqual([t["id"] for t in snap["today"]], ["a2"])     # waiting is not counted
        self.assertEqual([t["id"] for t in snap["waiting"]], ["a5"])
        self.assertEqual([t["id"] for t in snap["parked"]], ["a4"])
        self.assertEqual([t["id"] for t in snap["overdue"]], ["a2"])
        self.assertEqual(snap["today_used"], 2)
        self.assertFalse(snap["today_full"])
        self.assertEqual(snap["problems"], [])

    def test_fields_are_read_from_priority_duration_and_description(self):
        t = tm.normalize(SAMPLE["tasks"][0], TODAY)
        self.assertEqual((t["priority"], t["estimate_min"], t["estimate"]), ("high", 75, "1h15m"))
        self.assertEqual(t["first_step"], "Open PR 1538 and read the description")
        self.assertEqual(t["source"], "https://github.com/o/r/pull/1538")
        self.assertEqual(t["notes"], "More notes")
        self.assertEqual(t["tags"], [])
        low = tm.normalize(SAMPLE["tasks"][1], TODAY)
        self.assertEqual(low["priority"], "low")
        self.assertEqual(low["source"], "https://x.atlassian.net/browse/CS-1")   # a markdown link counts
        self.assertEqual(tm.normalize(SAMPLE["tasks"][3], TODAY)["tags"], ["admin"])

    def test_rest_style_numbers_and_due_objects(self):
        t = tm.normalize({"id": 9, "content": "x", "priority": 4, "due": {"date": "2026-12-10"},
                          "duration": {"amount": 30, "unit": "minute"}}, TODAY)
        self.assertEqual((t["id"], t["priority"], t["list"], t["estimate_min"]), ("9", "high", "today", 30))

    def test_broken_limits_are_named(self):
        many = [raw(f"n{i}", f"T{i}", "2026-12-10") for i in range(5)] + [
            raw("x", "Also now", None, labels=["now"]), raw("y", "Now too", None, labels=["now"])]
        snap = tm.snapshot(many, TODAY)
        self.assertEqual(len(snap["problems"]), 2)
        self.assertTrue(snap["today_full"])

    def test_completed_and_duplicate_tasks_are_skipped(self):
        snap = tm.snapshot([raw("a", "A"), raw("a", "A"), {**raw("b", "B"), "checked": True}], TODAY)
        self.assertEqual([t["id"] for t in snap["tasks"]], ["a"])

    def test_extract_accepts_a_list_of_results(self):
        both = [SAMPLE, {"tasks": [raw("z", "Z")]}]
        self.assertEqual(len(tm.extract_tasks(both)), len(SAMPLE["tasks"]) + 1)
        self.assertEqual(tm.extract_tasks({"results": [raw("q", "Q")]})[0]["id"], "q")

    def test_week_due_is_friday_then_sunday(self):
        self.assertEqual(tm.week_due(dt.date(2026, 12, 7)), dt.date(2026, 12, 11))   # Mon -> Fri
        self.assertEqual(tm.week_due(dt.date(2026, 12, 11)), dt.date(2026, 12, 13))  # Fri -> Sun

    def test_task_args_for_a_new_task(self):
        out = tm.task_args(TODAY, title="Draft notes", list_name="today", priority="high", estimate_min=45,
                           first_step="Open the release", source="https://linear.app/x/1", tags=["admin"])
        self.assertEqual(out, {"content": "Draft notes", "priority": "p1", "duration": "45m",
                               "dueString": "2026-12-10", "labels": ["admin"],
                               "description": "First step: Open the release\nSource: https://linear.app/x/1"})

    def test_update_keeps_user_labels_and_text(self):
        out = tm.task_args(TODAY, list_name="now", labels=["admin", "parked"], parked=False,
                           first_step="New step", current_description="First step: old\nmy notes",
                           for_update=True)
        self.assertEqual(out["labels"], ["admin", "now"])
        self.assertEqual(out["description"], "First step: New step\nmy notes")
        self.assertEqual(out["dueString"], "2026-12-10")
        self.assertEqual(tm.task_args(TODAY, list_name="later", for_update=True), {"dueString": "remove"})

    def test_park_drops_the_now_label(self):
        out = tm.task_args(TODAY, labels=["now"], parked=True, for_update=True)
        self.assertEqual(out["labels"], ["parked"])

    def test_bad_priority_is_refused(self):
        with self.assertRaises(ValueError):
            tm.priority_to_p("urgent")


class CliCase(unittest.TestCase):
    def setUp(self):
        self.vault = Path(tempfile.mkdtemp(prefix="ea-todoist-"))
        self.tmp = Path(tempfile.mkdtemp(prefix="ea-todoist-in-"))

    def tearDown(self):
        shutil.rmtree(self.vault, ignore_errors=True)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, *argv, now=NOW, expect=0, backend="todoist"):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = tasks.main(["--vault", str(self.vault), "--backend", backend, "--now", now, *argv])
        out = json.loads(buf.getvalue())
        self.assertEqual(code, expect, out)
        return out

    def save(self, data=SAMPLE):
        f = self.tmp / "read.json"
        f.write_text(json.dumps(data), encoding="utf-8")
        return self.run_cli("todoist-save", str(f))


class CliTests(CliCase):
    def test_backend_reports_the_setting(self):
        self.assertEqual(self.run_cli("backend")["backend"], "todoist")
        self.assertEqual(self.run_cli("backend", backend="markdown")["backend"], "markdown")

    def test_setting_comes_from_plugin_option(self):
        old = os.environ.get("CLAUDE_PLUGIN_OPTION_TASK_BACKEND")
        os.environ["CLAUDE_PLUGIN_OPTION_TASK_BACKEND"] = "todoist"
        try:
            self.assertEqual(tasks.backend_of(None), "todoist")
            os.environ["CLAUDE_PLUGIN_OPTION_TASK_BACKEND"] = "jira"
            with self.assertRaises(tasks.Fail):
                tasks.backend_of(None)
        finally:
            os.environ["CLAUDE_PLUGIN_OPTION_TASK_BACKEND"] = old or "markdown"

    def test_file_commands_refuse_with_code_6(self):
        for argv in (("add", "--title", "x"), ("list",), ("move", "t-0001", "now"), ("park", "t-0001"),
                     ("resume", "t-0001"), ("drop", "t-0001"), ("update", "t-0001"), ("show", "t-0001")):
            out = self.run_cli(*argv, expect=6)
            self.assertIn("Todoist", out["error"])
        self.assertFalse((self.vault / "tasks").exists())
        self.assertEqual(self.run_cli("archive")["archived"], [])

    def test_save_get_and_context(self):
        snap = self.save()
        self.assertEqual(snap["counts"]["today"], 1)
        self.assertEqual(snap["as_of"], NOW)
        got = self.run_cli("todoist-get", now="2026-12-11T08:00")
        self.assertTrue(got["stale"])
        self.assertEqual([t["id"] for t in got["today"]], ["a2"])     # Friday's view of Thursday's copy
        self.assertEqual([t["id"] for t in got["week"]], ["a3"])
        ctx = self.run_cli("context")
        self.assertEqual(ctx["backend"], "todoist")
        self.assertEqual(ctx["now"]["id"], "a1")
        self.assertEqual([t["id"] for t in ctx["due_this_week"]], ["a1", "a3"])
        self.assertEqual(self.run_cli("context", backend="markdown")["backend"], "markdown")

    def test_saved_copy_keeps_only_the_task_fields(self):
        self.save({"tasks": [{**raw("c", "C"), "responsibleUid": "u1", "noteCount": 3}]})
        stored = json.loads((self.vault / ".assistant" / "todoist.json").read_text(encoding="utf-8"))
        self.assertEqual(set(stored["raw"][0]), {"id", "content", "priority", "description"})

    def test_context_without_a_copy_says_so(self):
        ctx = self.run_cli("context")
        self.assertIsNone(ctx["tasks_as_of"])
        self.assertIn("Todoist", ctx["note"])

    def test_merge_keeps_tasks_from_the_older_read(self):
        self.save()
        f = self.tmp / "more.json"
        f.write_text(json.dumps({"tasks": [raw("b1", "New one")]}), encoding="utf-8")
        out = self.run_cli("todoist-save", str(f), "--merge")
        self.assertEqual(len(out["tasks"]), len(SAMPLE["tasks"]) + 1)

    def test_args_for_quick_add_without_a_day_land_this_week(self):
        out = self.run_cli("todoist-args", "--parse", "call the bank 15m !high #admin")
        self.assertEqual(out["tool"], "add-tasks")
        self.assertEqual(out["tasks"][0], {"content": "call the bank", "priority": "p1", "duration": "15m",
                                           "dueString": "2026-12-11", "labels": ["admin"]})
        self.assertIn("Limits not checked", out["note"])

    def test_make_now_moves_the_old_now(self):
        self.save()
        out = self.run_cli("todoist-args", "--id", "a3", "--list", "now")
        self.assertEqual(out["tool"], "update-tasks")
        self.assertEqual(out["tasks"][0], {"id": "a3", "dueString": "2026-12-10", "labels": ["now"]})
        self.assertEqual(out["also_update"], [{"id": "a1", "labels": []}])
        self.assertEqual(out["checked_against"], NOW)

    def test_today_limit_is_enforced_against_the_copy(self):
        full = {"tasks": [raw(f"n{i}", f"T{i}", "2026-12-10") for i in range(5)] + [raw("w", "W", "2026-12-12")]}
        self.save(full)
        out = self.run_cli("todoist-args", "--id", "w", "--list", "today", expect=4)
        self.assertIn("Today is full", out["error"])
        self.run_cli("todoist-args", "--id", "n1", "--list", "now")            # already in Today: fine
        self.run_cli("todoist-args", "--title", "New", "--due", "2026-12-10", expect=4)

    def test_park_limit(self):
        three = {"tasks": [raw(f"p{i}", f"P{i}", None, labels=["parked"]) for i in range(3)] + [raw("q", "Q")]}
        self.save(three)
        out = self.run_cli("todoist-args", "--id", "q", "--park", expect=4)
        self.assertEqual(len(out["parked"]), 3)
        resumed = self.run_cli("todoist-args", "--id", "p0", "--unpark", "--list", "now")
        self.assertEqual(resumed["tasks"][0]["labels"], ["now"])

    def test_done_logs_points_once_and_uses_focus_time(self):
        self.save()
        start = self.run_cli("focus-start", "a2", "--minutes", "25m")
        self.assertEqual(start["session"]["backend"], "todoist")
        self.assertEqual(start["make_now"]["tasks"][0]["labels"], ["now"])
        self.assertEqual(start["make_now"]["also_update"][0]["id"], "a1")
        end = self.run_cli("focus-end", "--result", "stopped", now="2026-12-10T09:20")
        self.assertEqual((end["spent_min"], end["actual_min"]), (20, 20))
        done = self.run_cli("done", "a2", now="2026-12-10T09:30")
        self.assertEqual((done["points"], done["complete"]), (1, "a2"))
        self.assertEqual(done["suggest_now"]["id"], "a1")
        log = [json.loads(l) for l in (self.vault / ".assistant" / "log.jsonl").read_text(encoding="utf-8").splitlines()]
        rec = [e for e in log if e["event"] == "done"][0]
        self.assertEqual((rec["estimate_min"], rec["actual_min"], rec["title"]), (15, 20, "Kijiji date"))
        self.assertEqual(self.run_cli("done", "a2")["points"], 0)               # second time: nothing

    def test_focus_done_returns_the_id_to_complete(self):
        self.run_cli("focus-start", "zz", "--title", "Not in the copy")
        out = self.run_cli("focus-end", "--result", "done", now="2026-12-10T09:30")
        self.assertEqual(out["complete"], "zz")
        self.assertEqual(out["points"], 2 + 2)                                   # focus + p2 default
        self.assertFalse((self.vault / ".assistant" / "focus.json").exists())

    def test_focus_start_needs_a_title_without_a_copy(self):
        self.run_cli("focus-start", "zz", expect=2)

    def test_stats_still_work(self):
        self.save()
        self.run_cli("done", "a1")
        self.assertEqual(self.run_cli("stats")["points_today"], 3)


class SessionNoteTests(CliCase):
    def test_session_note_reads_the_todoist_copy(self):
        import session_context
        self.save()
        os.environ["CLAUDE_PLUGIN_OPTION_TASK_BACKEND"] = "todoist"
        try:
            line, parked = session_context.task_parts(str(self.vault))
        finally:
            os.environ["CLAUDE_PLUGIN_OPTION_TASK_BACKEND"] = "markdown"
        self.assertEqual(line, 'Now task is "Review PRs" (Todoist). First step: Open PR 1538 and read the description')
        self.assertEqual(parked, 1)


class DeskTodoistTests(unittest.TestCase):
    def setUp(self):
        self.vault = Path(tempfile.mkdtemp(prefix="ea-desk-todoist-"))
        self.app = server.App(self.vault, TOKEN, toast=False, fixed_now=NOW, backend="todoist")
        self.srv = server.make_server(self.app, 0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        shutil.rmtree(self.vault, ignore_errors=True)

    def call(self, method, path, body=None, expect=200):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Host": f"127.0.0.1:{self.port}", "X-Day-Desk-Token": TOKEN}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        conn.request(method, path, body=data, headers=headers)
        resp = conn.getresponse()
        raw_body = resp.read()
        conn.close()
        self.assertEqual(resp.status, expect, raw_body[:300])
        return json.loads(raw_body)

    def seed(self):
        f = self.vault / "in.json"
        f.write_text(json.dumps(SAMPLE), encoding="utf-8")
        self.app.t("todoist-save", str(f))

    def test_empty_copy_is_read_only_and_says_so(self):
        out = self.call("GET", "/api/tasks")
        self.assertTrue(out["read_only"])
        self.assertEqual(out["tasks"], [])
        self.assertIn("Todoist", out["note"])
        self.assertEqual(self.call("GET", "/api/state")["tasks_backend"], "todoist")

    def test_shows_the_saved_copy_and_finished_tasks(self):
        self.seed()
        self.app.t("done", "a2")
        out = self.call("GET", "/api/tasks")
        self.assertEqual(out["as_of"], NOW)
        ids = {t["id"]: t["list"] for t in out["tasks"]}
        self.assertEqual(ids["a1"], "now")
        done = [t for t in out["tasks"] if t["list"] == "done"]
        self.assertEqual(done[0]["title"], "Kijiji date")
        self.assertEqual(self.call("GET", "/api/state")["context"]["now"]["id"], "a1")

    def test_task_writes_are_refused_plainly(self):
        self.seed()
        for method, path, body in (("POST", "/api/tasks", {"parse": "x"}), ("POST", "/api/tasks/a1/done", {}),
                                   ("POST", "/api/tasks/a1/move", {"list": "today"}),
                                   ("PATCH", "/api/tasks/a1", {"title": "y"})):
            out = self.call(method, path, body, expect=409)
            self.assertIn("Todoist", out["error"])

    def test_focus_runs_on_a_todoist_id(self):
        self.seed()
        out = self.call("POST", "/api/focus/start", {"id": "a3", "minutes": 25})
        self.assertEqual(out["session"]["title"], "Week thing")
        end = self.call("POST", "/api/focus/end", {"result": "done", "minutes": 20})
        self.assertEqual(end["complete"], "a3")

    def test_shutdown_saves_the_day_and_skips_task_changes(self):
        self.seed()
        out = self.call("POST", "/api/shutdown", {"done": ["a1"], "moved": [{"id": "a3", "to": "2026-12-14"}],
                                                  "first_step": "Open the release notes"})
        self.assertEqual(len(out["skipped"]), 2)
        self.assertEqual(out["points"], 3)
        self.assertTrue(self.call("GET", "/api/state")["context"]["stats"]["shutdown_done"])

    def test_refresh_saves_what_the_run_returns(self):
        class FakeChat:
            refreshing = False

            def __init__(self, app):
                self.app = app

            def refresh_tasks(self):
                f = self.app.vault / "fresh.json"
                f.write_text(json.dumps({"tasks": [raw("r1", "From refresh", "2026-12-10")]}), encoding="utf-8")
                self.app.t("todoist-save", str(f))
                return {"ok": True}

            def history(self):
                return {"session_id": None, "messages": []}

        self.app.chat = FakeChat(self.app)
        self.assertTrue(self.call("POST", "/api/tasks/refresh")["started"])
        for _ in range(50):
            if not self.app.task_refreshing:
                break
            threading.Event().wait(0.05)
        self.assertEqual([t["id"] for t in self.call("GET", "/api/tasks")["tasks"]], ["r1"])

    def test_markdown_mode_refuses_the_refresh(self):
        app = server.App(self.vault, TOKEN, toast=False, fixed_now=NOW, backend="markdown")
        with self.assertRaises(server.HttpError):
            app.start_task_refresh()


class ChatTodoistTests(unittest.TestCase):
    TOOLS = ["mcp__abc__find-tasks", "mcp__abc__find-tasks-by-date", "mcp__abc__add-tasks",
             "mcp__abc__update-tasks", "mcp__abc__complete-tasks", "mcp__abc__add-comments",
             "mcp__abc__delete-object", "mcp__abc__find-labels"]

    def test_reads_always_writes_only_in_todoist_mode(self):
        md = chat.select_allowed(self.TOOLS, ROOT)
        self.assertIn("mcp__abc__find-tasks", md)
        self.assertNotIn("mcp__abc__complete-tasks", md)
        td = chat.select_allowed(self.TOOLS, ROOT, task_writes=True)
        for name in ("add-tasks", "update-tasks", "complete-tasks", "add-comments"):
            self.assertIn(f"mcp__abc__{name}", td)
        self.assertNotIn("mcp__abc__delete-object", td)
        self.assertIn("mcp__abc__delete-object", chat.select_denied(self.TOOLS))
        ro = chat.select_allowed(self.TOOLS, ROOT, writes=False, task_writes=True)
        self.assertNotIn("mcp__abc__add-tasks", ro)

    def test_system_prompt_names_todoist_only_in_todoist_mode(self):
        vault = Path(tempfile.mkdtemp(prefix="ea-chat-todoist-"))
        try:
            td = chat.ChatRunner(str(vault), str(ROOT), claude_cmd=["claude"], backend="todoist")
            md = chat.ChatRunner(str(vault), str(ROOT), claude_cmd=["claude"])
            self.assertIn("todoist-save", td.system_append())
            self.assertIn("never delete", td.system_append())
            self.assertNotIn("Todoist", md.system_append())
        finally:
            shutil.rmtree(vault, ignore_errors=True)

    def test_extract_tasks_report(self):
        text = 'Here you go.\n```json\n{"tasks": [{"id": "1", "content": "A"}]}\n```\n'
        self.assertEqual(chat.extract_tasks_report(text)["tasks"][0]["id"], "1")
        self.assertEqual(chat.extract_tasks_report('```json\n[{"id": "2"}]\n```')["tasks"][0]["id"], "2")
        self.assertIsNone(chat.extract_tasks_report("No tasks here."))


if __name__ == "__main__":
    unittest.main()
