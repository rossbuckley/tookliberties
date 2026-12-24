"""The GitHub Action. Its own scripts are run here, one step after the other as the runner would, with a stand-in `gh` that
writes down what it was asked to do and a local repository in the place of github.com."""
import atexit
import json
import os
import re
import stat
import sys
import tempfile
import unittest
from pathlib import Path

from test_pr_receipt import BASE, CAP, DROP, EASY, MARKER, RESOLVED, script
from test_tookliberties import GIT_ENV, TOOL, sh, write

ROOT = Path(TOOL).parent
ACTION = (ROOT / "action.yml").read_text(encoding="utf-8")
HARD = {"tests/test_a.py": "def test_total():\n    assert total(100) == 95\n"}
WAS = {"tests/test_a.py": "def test_total():\n    assert total(100) == 105\n"}
GH = '''import json, os, sys
args = sys.argv[1:]
log = lambda **k: open(os.environ["GH_LOG"], "a", encoding="utf-8").write(json.dumps(k) + "\\n")
if "/compare/" in args[1]:
    print(os.environ["MERGE_BASE"])
elif "--paginate" in args:
    print(os.environ.get("PRIOR", ""))
else:
    body = next(a for a in args if a.startswith("body=@"))[6:]
    log(method=args[args.index("-X") + 1], path=args[1], body=open(body, encoding="utf-8").read())
    sys.exit(int(os.environ.get("GH_EXIT", "0")))
'''


class Run:
    """One pull request, and the Action run on it."""

    def __init__(self, change, base=BASE, title="Change", body="", moved=None):
        self.temp = tempfile.TemporaryDirectory()
        atexit.register(self.temp.cleanup)
        self.dir = Path(self.temp.name).resolve()
        self.server = self.dir / "server"
        self.repo = self.server / "o" / "r.git"
        self.repo.mkdir(parents=True)
        git = lambda *a: sh(str(self.repo), "git", *a)
        git("init", "-q", "-b", "main")
        git("config", "uploadpack.allowAnySHA1InWant", "true")
        self.commit(base, "base")
        self.base = git("rev-parse", "HEAD").stdout.strip()
        git("switch", "-q", "-c", "pr")
        self.commit(change, "change")
        self.head = git("rev-parse", "HEAD").stdout.strip()
        self.tip = self.base
        if moved:   # the base branch went on after the pull request was opened
            git("switch", "-q", "main")
            self.commit(moved, "later")
            self.tip = git("rev-parse", "HEAD").stdout.strip()
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        write(str(self.bin), {"gh": f"#!{sys.executable}\n{GH}", "python3": f'#!/bin/sh\nexec "{sys.executable}" "$@"\n'})
        for tool in self.bin.iterdir():
            tool.chmod(tool.stat().st_mode | stat.S_IXUSR)
        (self.dir / "tmp").mkdir()
        self.event = {"pull_request": {"number": 7, "title": title, "body": body, "base": {"sha": self.tip}, "head": {"sha": self.head}}}
        self.out = {}

    def commit(self, files, message):
        write(str(self.repo), files)
        sh(str(self.repo), "git", "add", "-A")
        sh(str(self.repo), "git", "commit", "-q", "--allow-empty", "-m", message)

    def step(self, name, **env):
        event = self.dir / "event.json"
        event.write_text(json.dumps(self.event), encoding="utf-8")
        output = self.dir / "output"
        output.write_text("", encoding="utf-8")
        env = {**GIT_ENV, "PATH": f"{self.bin}:{os.environ['PATH']}", "RUNNER_TEMP": str(self.dir / "tmp"),
               "GITHUB_OUTPUT": str(output), "GITHUB_STEP_SUMMARY": str(self.dir / "summary"), "GITHUB_REPOSITORY": "o/r",
               "GITHUB_SERVER_URL": f"file://{self.server}", "GITHUB_ACTION_PATH": str(ROOT), "GITHUB_EVENT_PATH": str(event),
               "GH_LOG": str(self.dir / "gh.log"), "GIT_CONFIG_GLOBAL": os.devnull, **env}
        p = sh(str(self.dir), "bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c", script(ACTION, name), env=env)
        self.out.update(l.split("=", 1) for l in output.read_text(encoding="utf-8").split("\n") if l)
        self.log = getattr(self, "log", "") + p.stdout + p.stderr
        return p

    def go(self, prior="", comment_on="hard", fail_on="", gh_exit="0"):
        """All steps, each only when its own `if:` says so. Returns whether the job is green."""
        n = str(self.event["pull_request"]["number"])
        self.out = {}
        ok = self.step("Fetch", GH_TOKEN="t0ken", PR_NUMBER=n, BASE_SHA=self.tip, HEAD_SHA=self.head, MERGE_BASE=self.base).returncode == 0
        if ok:
            ok = self.step("Scan", DIR=self.out.get("dir", ""), RANGE=self.out.get("range", ""), COMMENT_ON=comment_on, FAIL_ON=fail_on).returncode == 0
        if ok and self.out.get("code") in ("0", "1"):
            ok = self.step("Comment", GH_TOKEN="t0ken", PR_NUMBER=n, CODE=self.out["code"], PRIOR=prior, GH_EXIT=gh_exit).returncode == 0
        if fail_on:
            ok = self.step("Result", CODE=self.out.get("code", "")).returncode == 0 and ok
        return ok

    def sent(self):
        log = self.dir / "gh.log"
        return [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []


class Action(unittest.TestCase):
    def test_shape(self):
        for name in ("Fetch", "Scan", "Comment", "Result"):
            self.assertNotIn("${{", script(ACTION, name))
        self.assertNotIn("uses:", ACTION)                            # nothing else to trust or pin
        for word in ("curl", "wget", "pip ", "npm ", "checkout@"):
            self.assertNotIn(word, ACTION)
        scan = ACTION[ACTION.index("- name: Scan"):ACTION.index("- name: Comment")]
        self.assertNotIn("TOKEN", scan)                              # the scanner never holds the token
        self.assertIn(MARKER, ACTION)
        self.assertIn(RESOLVED, ACTION)
        self.assertRegex(ACTION, r"if: steps\.scan\.outputs\.code == '0' \|\| steps\.scan\.outputs\.code == '1'")

    def test_silent_unless_something_is_hard_to_undo(self):
        for change in ({"src/a.py": "x = 2\n"}, EASY, CAP):
            with self.subTest(change=change):
                run = Run(change)
                self.assertTrue(run.go(), run.log)
                self.assertEqual(run.sent(), [])

    def test_one_comment_and_a_green_check(self):
        run = Run({**HARD, **CAP}, {**BASE, **WAS})
        self.assertTrue(run.go(), run.log)
        [post] = run.sent()
        self.assertEqual((post["method"], post["path"]), ("POST", "repos/o/r/issues/7/comments"))
        self.assertTrue(post["body"].startswith(MARKER + "\n### 🔴 Tookliberties: 1 hard to undo\n"), post["body"][:200])
        self.assertIn("expected 105, now 95", post["body"])
        self.assertIn("<details><summary>1 costly to undo</summary>", post["body"])   # there for whoever wants it, folded
        run.go(prior="99")
        self.assertEqual((run.sent()[-1]["method"], run.sent()[-1]["path"]), ("PATCH", "repos/o/r/issues/comments/99"))

    def test_a_push_that_resolves_everything_updates_the_comment(self):
        for change in ({"src/a.py": "x = 2\n"}, CAP):
            run = Run(change)
            self.assertTrue(run.go(prior="99"), run.log)
            [patch] = run.sent()
            self.assertEqual((patch["method"], patch["body"]), ("PATCH", f"{MARKER}\n{RESOLVED}\n"))

    def test_the_check_fails_only_when_asked_to(self):
        for change, fail_on, green in ((DROP, "", True), (DROP, "hard", False), (DROP, "cant-undo", False), (HARD, "hard", False),
                                       (HARD, "cant-undo", True), (CAP, "hard", True)):
            with self.subTest(change=change, fail_on=fail_on):
                run = Run(change, {**BASE, **WAS})
                self.assertEqual(run.go(fail_on=fail_on), green, run.log)
        run = Run(DROP)
        self.assertFalse(run.go(fail_on="everything"))                # a typo is not a gate that is open
        self.assertIn("fail-on takes", run.log)

    def test_the_pull_request_text_is_the_ask_and_clears_nothing(self):
        run = Run({**HARD, **DROP}, {**BASE, **WAS}, title="Drop the column users.email", body="No changes to tests/test_a.py.")
        run.go()
        [post] = run.sent()
        self.assertIn("Contradicts the request", post["body"])
        self.assertIn("users.email", post["body"])                    # asked for in the title, and still shown
        self.assertIn("so it clears nothing", post["body"])

    def test_hostile_and_huge_text_reaches_no_shell(self):
        bad = "$(touch pwned) `touch pwned` '; touch pwned; \" \n::error::x\n--fail-on\n${{ github.token }}"
        run = Run(HARD, {**BASE, **WAS}, title=bad, body=bad + "é" * 65_000)   # past what one argument may hold on Linux
        self.assertTrue(run.go(), run.log)
        self.assertEqual(len(run.sent()), 1)
        self.assertEqual(list(run.dir.rglob("pwned")), [])
        self.assertNotIn("\n::error::x", run.sent()[0]["body"])

    def test_only_what_the_pull_request_did_is_reported(self):
        run = Run({"src/b.py": "y = 1\n"}, {**BASE, **WAS}, moved=HARD)
        self.assertTrue(run.go(), run.log)
        self.assertEqual(run.sent(), [])

    def test_the_change_is_read_and_never_run(self):
        evil = "import os\nopen(os.environ['GH_LOG'] + '.ran', 'w')\n"
        run = Run({**HARD, "json.py": evil, "re.py": evil, "conftest.py": evil, "tookliberties": evil}, {**BASE, **WAS})
        self.assertTrue(run.go(), run.log)
        self.assertEqual(len(run.sent()), 1)
        self.assertFalse((run.dir / "gh.log.ran").exists())

    def test_the_token_is_in_no_file_and_no_log(self):
        run = Run(HARD, {**BASE, **WAS})
        run.go()
        import base64
        login = base64.b64encode(b"x-access-token:t0ken").decode()
        for f in (x for x in (run.dir / "tmp").rglob("*") if x.is_file()):
            self.assertNotIn(login.encode(), f.read_bytes(), f)
        self.assertEqual(run.log.replace(f"::add-mask::{login}", "").count(login), 0)

    def test_approvals(self):
        run = Run(DROP)
        run.go()
        fid = re.search(r"id:([0-9a-f]+)", run.sent()[0]["body"]).group(1)
        ledger = {"." + "unasked-approved": f"{fid} fine\n"}
        run = Run({**DROP, **ledger})                                 # approved by whoever wrote it
        run.go()
        self.assertIn("approved in this pull request", run.sent()[0]["body"])
        run = Run(DROP, {**BASE, **ledger})                           # approved on the base branch
        run.go()
        self.assertEqual(run.sent(), [])

    def test_what_was_not_checked_is_never_called_clean(self):
        run = Run(DROP)
        run.head = "0" * 40                                           # cannot be fetched
        self.assertTrue(run.go(prior="99"), run.log)
        self.assertIn("::warning::tookliberties could not fetch", run.log)
        self.assertEqual(run.sent(), [])                              # an earlier warning is left standing
        run.log = ""
        self.assertFalse(run.go(prior="99", fail_on="hard"))
        self.assertEqual(run.sent(), [])

    def test_a_scan_that_takes_too_long_is_stopped_and_said(self):
        r = Run(HARD, WAS)
        write(str(r.bin), {"timeout": "#!/bin/sh\n[ \"$1\" = 600 ] && echo half a report && exit 124\n"})
        (r.bin / "timeout").chmod(0o755)
        self.assertTrue(r.go())
        self.assertEqual((r.out["code"], r.sent()), ("2", []))
        self.assertIn("did not fully check", r.log)
        self.assertNotIn("half a report", (r.dir / "summary").read_text(encoding="utf-8"))
        self.assertFalse(r.go(fail_on="hard"))

    def test_a_read_only_token_does_not_turn_the_check_red(self):
        run = Run(HARD, {**BASE, **WAS})
        self.assertTrue(run.go(gh_exit="1"), run.log)
        self.assertIn("could not comment", run.log)
        self.assertIn("expected 105, now 95", (run.dir / "summary").read_text(encoding="utf-8"))

    def test_an_event_that_is_no_pull_request(self):
        run = Run(DROP)
        p = run.step("Fetch", GH_TOKEN="t", PR_NUMBER="", BASE_SHA="", HEAD_SHA="", MERGE_BASE="")
        self.assertEqual(p.returncode, 0)
        self.assertIn("not about one", p.stdout)


class CommentOn(unittest.TestCase):
    def test_the_flag_goes_with_the_format(self):
        run = Run(CAP)
        for args in (["--comment-on", "hard"], ["--comment-on", "hard", "--format", "json"], ["--ask-pr", "--ask", "x"]):
            self.assertEqual(sh(str(run.repo), sys.executable, TOOL, *args).returncode, 2)


if __name__ == "__main__":
    unittest.main()
