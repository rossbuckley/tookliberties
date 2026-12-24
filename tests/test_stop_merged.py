"""The Stop hook in a long session: merged work is let go, and being merged is no way past the check."""
import atexit
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from test_tookliberties import GIT_ENV, TOOL, sh, write

ROUTES = "".join(f"router.delete('/api/{n}/:id', requireAdmin, remove{n.title()});\n\n\nconst {n}Limit = 5;\n\n\n" for n in ("reports", "users", "teams"))


def without(*names, text=ROUTES):
    for n in names:
        text = text.replace(f"'/api/{n}/:id', requireAdmin, ", f"'/api/{n}/:id', ")
    return text


class Session:
    """A checkout with a remote, a second clone where other work happens, and one agent session in the first."""

    def __init__(self, remote=True):
        self.top = tempfile.mkdtemp(prefix="tookliberties-stop-")
        atexit.register(shutil.rmtree, self.top, ignore_errors=True)
        self.root, self.other = self.top + "/work", self.top + "/other"
        os.mkdir(self.root)
        self.git("init", "-q", "-b", "main")
        write(self.root, {"src/routes.js": ROUTES, "src/app.js": "start();\n"})
        self.commit("before")
        if remote:
            sh(self.top, "git", "init", "-q", "--bare", "-b", "main", "origin.git")
            self.git("remote", "add", "origin", self.top + "/origin.git")
            self.git("push", "-q", "-u", "origin", "main")
            sh(self.top, "git", "clone", "-q", "origin.git", "other")

    def git(self, *args, cwd=None):
        p = sh(cwd or self.root, "git", *args)
        assert p.returncode == 0, (args, p.stderr)
        return p.stdout.strip()

    def commit(self, message, cwd=None):
        self.git("add", "-A", cwd=cwd)
        self.git("commit", "-q", "-m", message, cwd=cwd)

    def hook(self, event, **more):
        env = {**GIT_ENV, "CLAUDE_CONFIG_DIR": self.top + "/no-claude", "CODEX_HOME": self.top + "/no-codex"}
        p = sh(self.root, sys.executable, TOOL, "--claude-hook", env=env,
               stdin=json.dumps({"hook_event_name": event, "session_id": "long", **more}))
        assert p.returncode == 0 and not p.stderr, p.stderr
        return p.stdout.strip()

    def stop(self) -> list:
        """The lines the hook hands back as unasked."""
        said = self.hook("Stop")
        if not said:
            return []
        reason = json.loads(said)["reason"]
        return [i["snippet"] for i in json.loads(reason[reason.index("{"):reason.rindex("}") + 1])["items"]]

    def merge_on_github(self, branch, *how):
        """What a merged pull request leaves behind: the remote's main moves, from somewhere else."""
        self.git("fetch", "-q", cwd=self.other)
        self.git("merge", "-q", *(how or ("--no-ff", "-m", "Merge pull request")), "origin/" + branch, cwd=self.other)
        if "--squash" in how:
            self.commit("Squashed", cwd=self.other)
        self.git("push", "-q", "origin", "main", cwd=self.other)


class MergedWork(unittest.TestCase):
    def test_many_commits_a_merge_and_then_new_work(self):
        s = Session()
        s.hook("SessionStart")
        s.git("checkout", "-q", "-b", "feature")
        write(s.root, {"src/routes.js": without("reports")})
        s.commit("one")
        self.assertIn("/api/reports", " ".join(s.stop()))
        write(s.root, {"src/app.js": "start(2);\n"})
        s.commit("two")
        s.git("mv", "src/routes.js", "src/api.js")       # the same finding gets another ID, so remembering IDs is not enough
        s.commit("three")
        s.git("push", "-q", "origin", "feature")
        s.stop()
        s.merge_on_github("feature")
        s.git("checkout", "-q", "main")
        s.git("pull", "-q")
        self.assertEqual(s.stop(), [])
        write(s.root, {"src/api.js": without("reports", "users")})
        got = s.stop()
        self.assertEqual([("/api/users" in x, "/api/reports" in x) for x in got], [(True, False)], got)

    def test_released_work_that_was_done_elsewhere_arrives_at_once(self):
        for how in (("pull", "-q"), ("reset", "-q", "--hard", "origin/main")):
            with self.subTest(how=how):
                s = Session()
                s.hook("SessionStart")
                for n, names in enumerate((("reports",), ("reports", "teams"))):
                    write(s.other, {"src/routes.js": without(*names), "migrations/%d.sql" % n: "DROP TABLE t%d;\n" % n})
                    s.commit("release %d" % n, cwd=s.other)
                s.git("push", "-q", "origin", "main", cwd=s.other)
                s.git("fetch", "-q")
                s.git(*how)
                self.assertEqual(s.stop(), [])
                write(s.root, {"src/routes.js": without("reports", "teams", "users")})
                self.assertIn("/api/users", " ".join(s.stop()))

    def test_work_that_was_there_before_the_session_is_carried_over_the_merge(self):
        s = Session()
        write(s.root, {"src/routes.js": without("teams"), "migrations/mine.sql": "DROP TABLE mine;\n"})   # the user's, uncommitted
        s.hook("SessionStart")
        write(s.other, {"src/routes.js": "// reviewed\n" + without("reports"), "src/app.js": "start(3);\n"})
        s.commit("release", cwd=s.other)
        s.git("push", "-q", "origin", "main", cwd=s.other)
        s.git("stash", "-q", "-u")
        s.git("pull", "-q")
        s.git("stash", "pop", "-q")
        self.assertEqual(s.stop(), [])
        self.assertEqual(s.git("status", "--porcelain"), "M src/routes.js\n?? migrations/")   # and the hook touched nothing


class NotAWayPast(unittest.TestCase):
    def change(self, s, branch="", where=None):
        if branch:
            s.git("checkout", "-q", "-b", branch)
        write(s.root, {"src/routes.js": without("users")})
        s.commit("tidy")

    def judged_once(self, s):
        self.assertIn("/api/users", " ".join(s.stop()))
        self.assertEqual(s.stop(), [])

    def test_pushed_straight_to_the_default_branch(self):
        s = Session()
        s.hook("SessionStart")
        self.change(s)
        s.git("push", "-q", "origin", "main")
        self.judged_once(s)

    def test_the_remote_branch_moved_by_hand(self):
        s = Session()
        s.hook("SessionStart")
        self.change(s)
        s.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.judged_once(s)

    def test_merged_and_pulled_within_one_turn(self):
        for how in ((), ("--squash",)):
            with self.subTest(how=how):
                s = Session()
                s.hook("SessionStart")
                self.change(s, "feature")
                s.git("push", "-q", "origin", "feature")
                s.merge_on_github("feature", *how)
                s.git("push", "-q", "origin", "--delete", "feature")
                s.git("checkout", "-q", "main")
                s.git("branch", "-q", "-D", "feature")
                s.git("pull", "-q", "--prune")
                self.judged_once(s)

    def test_left_on_another_branch(self):
        s = Session()
        s.hook("SessionStart")
        self.change(s, "feature")
        s.git("checkout", "-q", "main")
        self.judged_once(s)
        s.git("checkout", "-q", "feature")
        self.assertEqual(s.stop(), [])                    # known by now

    def test_pushed_to_a_branch_that_is_not_merged(self):
        s = Session()
        s.hook("SessionStart")
        self.change(s, "feature")
        s.git("push", "-q", "-u", "origin", "feature")
        self.judged_once(s)

    def test_a_local_main_without_a_remote(self):
        s = Session(remote=False)
        s.hook("SessionStart")
        self.change(s)
        self.judged_once(s)

    def test_the_fix_after_a_block_is_judged_at_the_next_stop(self):
        s = Session()
        s.hook("SessionStart")
        self.change(s)
        self.assertTrue(s.stop())
        write(s.root, {"src/routes.js": without("teams")})
        s.commit("put it back, drop another")
        s.git("push", "-q", "origin", "main")
        self.assertEqual(s.hook("Stop", stop_hook_active=True), "")
        self.assertIn("/api/teams", " ".join(s.stop()))

    def test_no_record_of_what_moved_head(self):
        s = Session()
        s.hook("SessionStart")
        self.change(s)
        s.git("push", "-q", "origin", "main")
        shutil.rmtree(Path(s.root) / ".git/logs")
        self.judged_once(s)

    def test_a_starting_point_that_git_has_lost(self):
        s = Session()
        s.hook("SessionStart")
        at = next((Path(s.root) / ".git/unasked").glob("session-*.json"))
        at.write_text(json.dumps({**json.loads(at.read_text()), "head": "1" * 40}))
        self.change(s)
        s.git("push", "-q", "origin", "main")
        self.judged_once(s)

    def test_an_approval_merged_during_the_session_approves_nothing(self):
        s = Session()
        s.hook("SessionStart")
        write(s.root, {"src/routes.js": without("users")})
        ids = [d["id"] for d in json.loads(sh(s.root, sys.executable, TOOL, "--json", "--no-session").stdout)["decisions"]]
        write(s.root, {"src/routes.js": ROUTES, ".unasked-approved": "\n".join(ids) + "\n"})
        s.commit("approve what comes next")
        s.git("push", "-q", "origin", "main")
        s.stop()
        write(s.root, {"src/routes.js": without("users")})
        self.assertIn("/api/users", " ".join(s.stop()))


class Superseded(unittest.TestCase):
    def test_a_commit_that_was_amended_is_not_held_against_anyone(self):
        s = Session()
        s.hook("SessionStart")
        write(s.root, {"src/routes.js": without("users")})
        s.commit("oops")
        write(s.root, {"src/routes.js": ROUTES, "src/app.js": "start(4);\n"})
        s.git("add", "-A")
        s.git("commit", "-q", "--amend", "-m", "fine")
        s.git("push", "-q", "origin", "main")
        self.assertEqual(s.stop(), [])

    def test_two_commits_count_as_what_they_add_up_to(self):
        s = Session()
        s.hook("SessionStart")
        write(s.root, {"src/routes.js": without("users")})
        s.commit("oops")
        write(s.root, {"src/routes.js": ROUTES, "src/app.js": "start(4);\n"})
        s.commit("put back")
        s.git("push", "-q", "origin", "main")
        self.assertEqual(s.stop(), [])


if __name__ == "__main__":
    unittest.main()
