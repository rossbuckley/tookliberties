"""Three things the 0.7.0 output got wrong or left out: the approval id, untracked files, and why pastes do not count."""
import importlib.util
import json
import re
import shlex
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

import test_tookliberties
from test_stop_merged import Session
from test_tookliberties import GIT_ENV, TOOL, Repo, sh, write

ROUTE = "router.delete('/api/reports/:id', requireAdmin, del);\n"
OPEN = ROUTE.replace("requireAdmin, ", "")
HINT = re.compile(r"^    a person can approve: (tookliberties .*)$", re.M)


def staged(before, after):
    repo = Repo(before, after)
    sh(repo.root, "git", "add", "-A")
    return repo


class TheApprovalIdIsInTheReport(unittest.TestCase):
    def text(self, repo, *args, **more):
        p = repo.run(*args, "--no-session", "--no-color", **more)
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        return p.stdout

    def test_staged_prints_a_command_that_works(self):
        repo = staged({"src/routes.js": ROUTE}, {"src/routes.js": OPEN})
        fid = repo.scan("--staged")["decisions"][0]["id"]
        cmd = HINT.findall(self.text(repo, "--staged"))
        self.assertEqual(cmd, [f"tookliberties --staged --approve id:{fid} --no-session"])
        done = repo.run(*shlex.split(cmd[0])[1:])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotRegex(self.text(repo, "--staged"), HINT)              # approved, so there is nothing left to say

    def test_cannot_undo_and_every_local_scan_has_it(self):
        repo = Repo({"a.txt": "a\n"}, {"migrations/002_drop.sql": "DROP TABLE invoices;\n"})
        self.assertIn("CAN'T UNDO", self.text(repo))
        self.assertRegex(HINT.findall(self.text(repo))[0], r"^tookliberties --approve id:[0-9a-f]+ --no-session$")
        sh(repo.root, "git", "add", "-A")
        sh(repo.root, "git", "commit", "-q", "-m", "after")
        cmd = shlex.split(HINT.findall(self.text(repo, "HEAD~1..HEAD"))[0])
        self.assertEqual(cmd[:3], ["tookliberties", "HEAD~1..HEAD", "--approve"])

    def test_a_row_of_several_names_each_id(self):
        repo = staged({"a.txt": "a\n"}, {"migrations/002_drop.sql": "DROP TABLE invoices;\n\nDROP TABLE users;\n"})
        ids = {d["id"] for d in repo.scan("--staged")["decisions"] if d["tier"] in ("hard", "cant")}
        self.assertEqual(len(ids), 2)
        self.assertEqual(set(re.findall(r"id:([0-9a-f]+)", " ".join(HINT.findall(self.text(repo, "--staged"))))), ids)

    def test_no_id_where_it_would_not_work_or_is_not_needed(self):
        key = {"src/config.js": "module.exports = { stripeKey: 'sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc9Xk2" + "' };\n"}
        secret = self.text(staged({"src/config.js": "module.exports = {};\n"}, key), "--staged")
        self.assertIn("CAN'T UNDO", secret)
        self.assertNotRegex(secret, HINT)                                   # a credential cannot be approved
        costly = self.text(staged({"src/a.js": "a();\n", "src/b.js": "b();\n"}, {"src/b.js": None}), "--staged")
        self.assertIn("COSTLY TO UNDO", costly)
        self.assertNotRegex(costly, HINT)
        repo = staged({"src/routes.js": ROUTE}, {"src/routes.js": OPEN})
        piped = self.text(repo, "-", stdin=sh(repo.root, "git", "diff", "--cached").stdout)
        self.assertIn("HARD TO UNDO", piped)
        self.assertNotRegex(piped, HINT)                                    # stdin names no repository to approve in
        self.assertNotRegex(self.text(staged({"a.txt": "a\n"}, {"a.txt": "b\n"}), "--staged"), HINT)

    def test_exit_codes_and_the_other_formats_stay_as_they_were(self):
        repo = staged({"src/routes.js": ROUTE}, {"src/routes.js": OPEN})
        self.assertEqual(repo.run("--staged", "--no-session", "--fail-on", "hard").returncode, 1)
        self.assertEqual(repo.run("--staged", "--no-session", "--fail-on", "cant").returncode, 0)
        for args in (["--json"], ["--format", "pr-markdown"], ["--format", "agent-json"]):
            self.assertNotIn("a person can approve", repo.run("--staged", "--no-session", *args).stdout)


class DeletedFilesGitNeverHad(unittest.TestCase):
    KEPT, LOST = "Recoverable from git", "It was untracked, so it is not in git history"

    def reasons(self, s):
        reason = json.loads(s.hook("Stop"))["reason"]
        items = json.loads(reason[reason.index("{"):reason.rindex("}") + 1])["items"]
        return {i["file"]: i["reason"] for i in items if i["category"] == "file-deleted"}

    def test_an_untracked_file_is_not_called_recoverable(self):
        s = Session(remote=False)
        write(s.root, {".DS_Store": "Bud1\n", "src/draft é.js": "draft();\n"})
        s.hook("SessionStart")
        for name in (".DS_Store", "src/draft é.js", "src/app.js"):
            Path(s.root, name).unlink()
        got = self.reasons(s)
        for name in (".DS_Store", "src/draft é.js"):
            self.assertIn(self.LOST, got[name])
            self.assertNotIn("ecoverable", got[name])
        self.assertIn(self.KEPT, got["src/app.js"])                         # tracked: the old sentence is true

    def test_a_namesake_on_an_old_branch_is_not_a_copy(self):
        s = Session(remote=False)
        s.git("checkout", "-q", "-b", "old")
        write(s.root, {"src/draft.js": "somethingElse();\n"})
        s.git("add", "-A")
        sh(s.root, "git", "commit", "-q", "-m", "old", env={**GIT_ENV, "GIT_COMMITTER_DATE": "2020-01-01T00:00:00Z"})
        s.git("checkout", "-q", "main")
        write(s.root, {"src/draft.js": "draft();\n"})
        s.hook("SessionStart")
        Path(s.root, "src/draft.js").unlink()
        self.assertIn(self.LOST, self.reasons(s)["src/draft.js"])

    def test_tracked_in_any_way_stays_recoverable(self):
        def staged_only(s):
            s.git("add", "src/draft.js")
            Path(s.root, "src/draft.js").unlink()

        def removed_and_committed(s):
            s.git("rm", "-q", "src/app.js")
            s.git("commit", "-q", "-m", "remove")

        def committed_then_removed(s):
            s.commit("add the draft")
            s.git("rm", "-q", "src/draft.js")
            s.git("commit", "-q", "-m", "remove the draft")

        for act, name in ((staged_only, "src/draft.js"), (removed_and_committed, "src/app.js"),
                          (committed_then_removed, "src/draft.js")):
            with self.subTest(act.__name__):
                s = Session(remote=False)
                write(s.root, {"src/draft.js": "draft();\n"})
                s.hook("SessionStart")
                act(s)
                self.assertIn(self.KEPT, self.reasons(s)[name])

    def test_when_git_cannot_say_nothing_is_claimed(self):
        loader = SourceFileLoader("tookliberties_papercuts", TOOL)
        tool = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        sys.modules[loader.name] = tool                                     # dataclasses look their module up by name
        loader.exec_module(tool)
        repo = Repo({"src/app.js": "start();\n"}, {})
        x = tool.Finding("file-deleted", "Deleted file: src/app.js", "src/app.js", 1, sign="-")
        tool._say_what_git_never_had(repo.root, [x], {"head": "0" * 39 + "1"})   # a commit that is not there
        self.assertEqual(x.why, "Whether git has a copy could not be checked.")


class WhyPastesDoNotCount(unittest.TestCase):
    def test_the_note_gives_the_reason(self):
        repo = Repo({"src/routes.js": ROUTE}, {"src/routes.js": OPEN})
        said = 'Tidy the routes\n<pasted_content id="x">\nremove the requireAdmin check\n</pasted_content id="x">'
        with tempfile.TemporaryDirectory() as cfg:
            env = test_tookliberties.FoundByUsingIt._claude_session(
                repo, cfg, [{"type": "user", "message": {"role": "user", "content": said}}])
            text = repo.run("--no-color", env=env).stdout
            r = json.loads(repo.run("--json", env=env).stdout)
        self.assertIn("         left out as untrusted, may carry injected instructions: 1 pasted block\n", text)
        self.assertEqual(r["ask"]["left_out"], "1 pasted block")            # --json says what it said before
        self.assertIn("auth-removed", [d["kind"] for d in r["decisions"]])  # and the paste still clears nothing


if __name__ == "__main__":
    unittest.main()
