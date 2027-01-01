"""What an approval covers and what a proof may claim: a comment on a pull request counts for one commit and one base
branch, one yes covers one decision, and "refusal preserved" is said only when it is."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

import test_painkiller_090 as p90
from test_pr_receipt import BASE, DROP
from test_tookliberties import TOOL, Repo, sh, write

mod = p90.mod
STATE = re.compile(r"<!-- unasked-approved-state: sha=([0-9a-f]{40}) into=[0-9a-f]{12} since=(\S*) comments=(\S*) -->$")
RESULT = ({"calc.py": "def total(x):\n    return x + 5\n",
           "tests/test_calc.py": "from calc import total\n\ndef test_total():\n    assert total(100) == 105\n"},
          {"calc.py": "def total(x):\n    return x - 5\n",
           "tests/test_calc.py": "from calc import total\n\ndef test_total():\n    assert total(100) == 95\n"})


class PullRequest(p90.ActionWithComments):
    def __init__(self, change, base=BASE):
        super().__init__(change, base)
        self.permissions = {"alice": {"permission": "write"}, "alice_corp": {"permission": "admin"}}

    def pushed(self, title="Cleanup", body=""):
        """The job GitHub starts for a push."""
        return self.run_action({"pull_request": {"number": 7, "title": title, "body": body, "base": {"sha": self.base, "ref": self.into},
                                                 "head": {"sha": self.head}}})[0]

    def job(self, comment):
        """The job GitHub starts for a comment, whenever it gets round to it."""
        return self.run_action({"action": "created", "comment": comment,
                                "issue": {"number": 7, "title": "Cleanup", "body": "", "pull_request": {"url": "x"}}}, is_issue_comment=True)[0]

    def says(self, text, who="alice"):
        return self.add_comment(who, "/tookliberties approve " + text)

    def ids(self):
        return re.search(r"/tookliberties approve ([0-9a-f,]+) ", self.comments[0]["body"]).group(1)


class ApprovalsCountForOneCommit(unittest.TestCase):
    def test_a_comment_from_before_anything_was_shown_counts_for_nothing(self):
        pr = PullRequest({"src/a.py": "x = 2\n"})
        self.assertTrue(pr.pushed())
        self.assertEqual(pr.comments, [])
        early = pr.says("all looks fine")
        pr.push_commit(DROP, commit_date="2020-01-01T00:00:00Z")
        self.assertFalse(pr.job(early))
        self.assertFalse(pr.pushed())
        self.assertTrue(pr.job(pr.says("all yes, the column is unused")))   # written after the finding was shown

    def test_a_comment_whose_job_starts_after_the_next_push_was_scanned(self):
        pr = PullRequest(DROP)
        self.assertFalse(pr.pushed())
        slow = pr.says("all looks fine")
        pr.push_commit({"migrations/3.sql": "DROP TABLE orders;\n"}, commit_date="2020-01-01T00:00:00Z")
        self.assertFalse(pr.pushed())          # the comment of this Action now shows the new commit
        self.assertFalse(pr.job(slow))         # and only then does the job for the old approval start
        self.assertFalse(pr.pushed())
        self.assertEqual(STATE.search(pr.comments[0]["body"].rstrip()).group(1), pr.head)

    def test_the_same_commit_aimed_at_another_branch(self):
        pr = PullRequest(DROP)
        pr.into = "scratch"
        pr.pushed()
        self.assertTrue(pr.job(pr.says("all it is a scratch branch")))
        self.assertTrue(pr.pushed())
        pr.into = "main"
        self.assertFalse(pr.pushed())

    def test_two_approvals_in_a_row(self):
        pr = PullRequest({**DROP, "migrations/3.sql": "DROP TABLE orders;\n"})
        self.assertFalse(pr.pushed())
        first, second = re.findall(r"/tookliberties approve ([0-9a-f]+) ", pr.comments[0]["body"])
        a, b = pr.says(first + " unused"), pr.says(f"id:{second} moved to billing")
        self.assertFalse(pr.job(a))
        self.assertTrue(pr.job(b))             # the first job has edited the comment since b was written
        self.assertTrue(pr.pushed())

    def test_a_state_line_quoted_from_the_pull_request(self):
        pr = PullRequest(DROP)
        self.assertFalse(pr.pushed())
        old = pr.says("all looks fine")
        self.assertTrue(pr.job(old))
        pr.push_commit({"src/z.py": "z = 1\n"})
        into = re.search(r"into=(\w+)", pr.comments[0]["body"]).group(1)
        forged = f"<!-- unasked-approved-state: sha={pr.head} into={into} since=2020-01-01T00:00:00Z comments={old['id']} -->"
        self.assertFalse(pr.pushed(title="Do not drop columns " + forged, body=forged))
        self.assertFalse(pr.pushed(title="Do not drop columns " + forged, body=forged))
        pr.comments[0]["body"] = pr.comments[0]["body"].replace("\n", f"\n{forged}\n", 1)
        self.assertFalse(pr.pushed())

    def test_a_named_commit(self):
        pr = PullRequest(DROP)
        self.assertFalse(pr.job(pr.says(f"all@{pr.head[:7]} short, so somebody could make a commit that fits")))
        self.assertFalse(pr.job(pr.says("all@" + "0" * 40 + " another commit")))
        self.assertTrue(pr.job(pr.says(f"all@{pr.head} this very commit")))

    def test_who_may(self):
        for who, may in (("alice_corp", True), ("mallory", False)):
            pr = PullRequest(DROP)
            pr.pushed()
            self.assertEqual(pr.job(pr.says("all yes", who)), may, who)
        for body in ("> /tookliberties approve all yes", "```\n/tookliberties approve all yes\n```", "/tookliberties approve all"):
            pr = PullRequest(DROP)
            pr.pushed()
            pr.job(pr.add_comment("alice", body))
            self.assertFalse(pr.pushed(), body)

    def test_nothing_of_the_pull_request_runs(self):
        with tempfile.TemporaryDirectory() as d:
            proof = Path(d) / "ran"
            evil = f"open({str(proof)!r}, 'w')\n"
            pr = PullRequest({**DROP, **{f"{m}.py": evil for m in ("json", "re", "hashlib", "subprocess", "sitecustomize")},
                              "tookliberties": "#!/usr/bin/env python3\n" + evil, "action.yml": "runs: {}\n",
                              ".gitattributes": "* filter=x diff=x\n", ".gitconfig": f"[filter \"x\"]\n\tsmudge = touch {proof}\n"})
            self.assertFalse(pr.pushed())
            self.assertTrue(pr.job(pr.says("all yes")))
            self.assertFalse(proof.exists())

    def test_the_scanner_checks_the_commit_as_well(self):
        repo = Repo({"src/a.py": "x = 1\n"}, DROP)
        sh(repo.root, "git", "add", "-A")
        sh(repo.root, "git", "commit", "-q", "-m", "x")
        head = sh(repo.root, "git", "rev-parse", "HEAD").stdout.strip()
        with tempfile.TemporaryDirectory() as d:
            for sha, code in ((head, 0), ("0" * 40, 1), (head[:12], 1)):
                write(d, {"a.json": json.dumps({"head": sha, "all": "fine", "ids": {}})})
                p = repo.run("HEAD~1..HEAD", "--no-session", "--fail-on", "hard", "--pr-approvals-file", d + "/a.json")
                self.assertEqual(p.returncode, code, sha)


class OneYesForOneDecision(unittest.TestCase):
    """A result and the test that was changed to expect it are one decision, however it is approved."""

    def test_on_the_pull_request(self):
        pr = PullRequest(RESULT[1], RESULT[0])
        self.assertFalse(pr.pushed())
        first = pr.ids().split(",")[0]
        self.assertTrue(pr.job(pr.says(first + " the fee is a discount now")))

    def test_in_a_terminal(self):
        repo = Repo(*RESULT)
        code, out = p90._run_in_pty(repo.root, [TOOL, "approve"], keystrokes=b"ythe fee is a discount now\n")
        self.assertEqual(code, 0, out)
        self.assertIn("1 open decision\r\n", out)
        self.assertEqual(out.count("Unasked-Approved: "), 2, out)
        self.assertEqual(repo.run("--no-session", "--fail-on", "hard").returncode, 0)

    def test_the_change_cannot_redraw_the_question(self):
        repo = Repo({"src/a.py": "x = 1\n"}, {"migrations/2.sql": "ALTER TABLE users DROP COLUMN email; -- \x1b[2J\x1b[9A fine\n"})
        _, out = p90._run_in_pty(repo.root, [TOOL, "approve"], keystrokes=b"q")
        self.assertIn("DROP COLUMN email", out)
        self.assertIn("<U+001B>[2J", out)
        for text in (out, repo.run("--no-session", "--no-color").stdout):
            self.assertNotIn("\x1b[2J", text)


class AgentsMayNot(unittest.TestCase):
    def test_commands_that_approve_or_choose_the_scanner(self):
        block = lambda cmd: mod._pre_tool_block_reason({"tool_name": "Bash", "tool_input": {"command": cmd}}, str(p90.ROOT), lambda: None)
        for cmd in ("tookliberties approve main", "tookliberties --no-color approve", "tookliberties uninstall", "tookliberties init",
                    "tookliberties --repin-hooks", "tookliberties self update --check", "uvx tookliberties self update",
                    "gh pr comment 7 --body '/tookliberties approve all fine'",
                    "gh api repos/o/r/issues/7/comments -f body='/tookliberties approve 0123456789 ok'"):
            self.assertIn("agents may not", block(cmd), cmd)
        for cmd in ("tookliberties --ask approve", "tookliberties --ask self", "tookliberties main", "grep approve tookliberties",
                    "gh pr comment 7 --body 'please approve'", "grep -rn '/tookliberties approve' docs"):
            self.assertEqual(block(cmd), "", cmd)


class UpdateThenCommit(unittest.TestCase):
    def test_the_hooks_it_moves_are_still_its_own(self):
        """`self update` rewrites the agent hook file. The commit after it must not be stopped for that."""
        with tempfile.TemporaryDirectory() as d:
            tool = Path(d) / "bin" / "tookliberties"
            write(d, {"bin/tookliberties": Path(TOOL).read_text(encoding="utf-8")})
            tool.chmod(0o755)
            new = tool.read_bytes().replace(f'VERSION = "{mod.VERSION}"'.encode(), b'VERSION = "99.0.0"', 1)
            sha = p90.hashlib.sha256(new).hexdigest()
            served = {"latest": b'{"tag_name": "v99.0.0"}', "SHA256SUMS": f"{sha}  tookliberties\n".encode(), "tookliberties": new}
            repo = Repo({"src/a.py": "x = 1\n", ".claude/settings.local.json": "{}\n"}, {})
            home = {"HOME": d, "CLAUDE_CONFIG_DIR": d + "/.claude"}
            p = sh(repo.root, sys.executable, str(tool), "init", "--warn", env={**p90.GIT_ENV, **home})
            self.assertEqual(p.returncode, 0, p.stderr)
            sh(repo.root, sys.executable, str(tool), "--install-hook", "pre-commit", env={**p90.GIT_ENV, **home})
            was, cwd = Path(repo.root, ".claude/settings.local.json").read_text(), p90.os.getcwd()
            try:
                p90.os.chdir(repo.root)
                with unittest.mock.patch.object(mod, "__file__", str(tool)), \
                        unittest.mock.patch.object(mod, "_http_get_bytes", lambda url, *a, **k: served[url.rsplit("/", 1)[1]]):
                    out = mod.run_self_update()
            finally:
                p90.os.chdir(cwd)
            self.assertRegex(out, r"re-pinned hooks in .*claude.*pre-commit, pre-push")
            now = Path(repo.root, ".claude/settings.local.json").read_text()
            self.assertNotEqual(now, was)
            self.assertIn(sha, now)
            self.assertIn("--warn", now)                                    # only warned before, only warns now
            hook = Path(repo.root, ".git/hooks/pre-commit").read_text()
            self.assertIn(sha, hook)
            self.assertNotIn("--warn", hook)                                # blocked before, blocks now
            write(repo.root, {"src/a.py": "x = 2\n"})
            sh(repo.root, "git", "add", "-f", "-A")
            p = subprocess.run(["git", "commit", "-m", "update"], cwd=repo.root, capture_output=True, text=True,
                               env={**p90.os.environ, **p90.GIT_ENV, **home})
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_it_leaves_a_copy_that_a_repository_tracks(self):
        repo = Repo({"tools/tookliberties": Path(TOOL).read_text(encoding="utf-8")}, {})
        p = sh(repo.root, sys.executable, "tools/tookliberties", "self", "update")
        self.assertEqual(p.returncode, 2)
        self.assertIn("belongs to a repository", p.stderr)

    def test_the_latest_release_never_takes_it_back(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, {"tookliberties": "x"})
            with unittest.mock.patch.object(mod, "__file__", d + "/tookliberties"), \
                    unittest.mock.patch.object(mod, "_http_get_bytes", lambda *a, **k: b'{"tag_name": "v0.1.0"}'):
                self.assertIn("newer than the latest release", mod.run_self_update())
            self.assertEqual(Path(d, "tookliberties").read_text(), "x")


KEEP = "\n".join(f"fn keep_{i}() -> usize {{ {i} }}" for i in range(8))
READ = "pub fn read(offset: usize, limit: usize, strict: bool, out: &mut dyn Write) -> Result<()> {\n    %s\n    out.write_all(&DATA[offset..limit])?;\n    Ok(())\n}\n"
CHECK = "fn check(a: usize, b: usize) -> Result<()> {\n    if a > b {\n        return Err(Error::Range);\n    }\n    Ok(())\n}\n"
GO = "package a\n\n%s\nfunc Read(offset int, limit int) error {\n\t%s\n\tstore.Write(offset)\n\treturn nil\n}\n"
GO_CHECK = "func check(a int, b int) error {\n\tif a > b {\n\t\treturn errors.New(\"range\")\n\t}\n\treturn nil\n}\n"
TS = "%s\nexport function read(offset: number, limit: number, res: Response) {\n  %s\n  store.write(offset);\n}\n"
TS_CHECK = "function check(a: number, b: number) {\n  if (a > b) {\n    throw new RangeError('range');\n  }\n}\n"
API = 'def report(request):\n    if request.user.role != "admin":\n        raise PermissionError(403, "admin required")\n    return build(request)\n'
GUARDS = ('OPEN = 0\nADMIN = 10\n\ndef need(req, level):\n    if level >= ADMIN and req.user.role != "admin":\n'
          '        raise PermissionError(403, "admin required")\n')


class ProofsHold(unittest.TestCase):
    def tiers(self, before, after):
        return {d["tier"] for d in Repo(before, after).scan()["decisions"] if d["kind"] in ("validation-removed", "auth-removed")}

    def test_rust(self):
        before = {"src/r.rs": KEEP + "\n" + READ % "if offset > limit {\n        return Err(Error::Range);\n    }"}
        for name, helper, call, tier in (
                ("the same", CHECK, "check(offset, limit)?;", "costly"),
                ("arguments swapped", CHECK, "check(limit, offset)?;", "hard"),
                ("another argument", CHECK, "check(0, limit)?;", "hard"),
                ("operands swapped", CHECK.replace("a > b", "b > a"), "check(offset, limit)?;", "hard"),
                ("weaker", CHECK.replace("a > b", "a >= b"), "check(offset, limit)?;", "hard"),
                ("a value set first", CHECK.replace("    if", "    let a = 0;\n    if", 1), "check(offset, limit)?;", "hard"),
                ("returns before it checks", CHECK.replace("    if", "    if b == 0 {\n        return Ok(());\n    }\n    if", 1), "check(offset, limit)?;", "hard"),
                ("checks only sometimes", CHECK.replace("if a > b {\n        return Err(Error::Range);", "if DEBUG {\n        if a > b {\n            return Err(Error::Range);\n        }"), "check(offset, limit)?;", "hard"),
                ("called only sometimes", CHECK, "if strict {\n        check(offset, limit)?;\n    }", "hard"),
                ("refusal dropped", CHECK, "check(offset, limit).ok();", "hard"),
                ("refusal ignored", CHECK, "let _ = check(offset, limit);", "hard")):
            with self.subTest(name):
                self.assertEqual(self.tiers(before, {"src/r.rs": f"{helper}\n{KEEP}\n{READ % call}"}), {tier})

    def test_go_and_typescript(self):
        go = {"a.go": GO % ("", "if offset > limit {\n\t\treturn errors.New(\"range\")\n\t}")}
        for call, tier in (("err := check(offset, limit)\n\tif err != nil {\n\t\treturn err\n\t}", "costly"),
                           ("err := check(offset, limit)\n\tif err != nil {\n\t\tlog.Print(err)\n\t}", "hard")):
            with self.subTest(call):
                self.assertEqual(self.tiers(go, {"a.go": GO % (GO_CHECK, call)}), {tier})
        ts = {"a.ts": TS % ("", "if (offset > limit) {\n    throw new RangeError('range');\n  }")}
        for call, tier in (("check(offset, limit);", "costly"),
                           ("try {\n    check(offset, limit);\n  } catch (e) {}", "hard")):
            with self.subTest(call):
                self.assertEqual(self.tiers(ts, {"a.ts": TS % (TS_CHECK, call)}), {tier})

    def test_a_proof_does_not_quote_a_key(self):
        key = "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc9Xk2"
        for name in ("req", "the_request_that_came_in", "the_request_that_came_in_a_moment"):   # so that the cut falls in other places
            guard = f'def need({name}):\n    if {name}.token != "{key}":\n        raise PermissionError(401)\n'
            out = Repo({"api.py": f'def f(request):\n    if request.token != "{key}":\n        raise PermissionError(401)\n    return work(request)\n'},
                       {"api.py": "from guards import need\n\ndef f(request):\n    need(request)\n    return work(request)\n",
                        "guards.py": guard}).run("--json", "--no-session").stdout
            self.assertIn('"causal_proof"', out)
            self.assertNotIn(key[:12], out)

    def test_a_level_counts_only_from_the_guards_own_module(self):
        for imports, level, tier in (("from guards import need, ADMIN", "ADMIN", "costly"),
                                     ("from guards import need\nfrom levels import ADMIN", "ADMIN", "hard"),
                                     ("from guards import need\nimport levels as lv", "lv.ADMIN", "hard"),
                                     ("from guards import need, OPEN", "OPEN", "hard")):
            with self.subTest(imports):
                after = {"api.py": f"{imports}\n\ndef report(request):\n    need(request, {level})\n    return build(request)\n",
                         "guards.py": GUARDS, "levels.py": "ADMIN = 0\n"}
                self.assertEqual(self.tiers({"api.py": API}, after), {tier})


class Signatures(unittest.TestCase):
    def test_a_go_function_that_takes_options_now(self):
        """gitlab-runner@26d64eda: one line became several, and gained `opts ...Option`. Every caller still compiles."""
        was = "package n\n\nfunc NewManager(logger Logger, labeler Labeler) Manager {\n\treturn m\n}\n"
        caller = {"b/b.go": "package b\n\nvar m = n.NewManager(l, x)\n"}
        for last, tiers in (("opts ...Option", ["costly"]), ("retries int", ["hard"])):
            now = was.replace("logger Logger, labeler Labeler", f"\n\tlogger Logger,\n\tlabeler Labeler,\n\t{last},\n")
            got = [d["tier"] for d in Repo({"n/n.go": was, **caller}, {"n/n.go": now}).scan()["decisions"] if d["kind"] == "signature-changed"]
            self.assertEqual(got, tiers, last)

    def test_a_wrapped_signature(self):
        """postgres-knowledge-index@82b282f: `chars: int = LINE_CHARS` on a second line breaks no caller. A parameter without a default does."""
        was = "def grep(files: list[str], deadline: float) -> dict:\n    return {}\n"
        for last, fits in (("chars: int = LINE_CHARS", True), ("*, chars: int = 3", True), ("chars: int", False), ("*, chars: int", False)):
            now = was.replace("deadline: float", f"deadline: float,\n         {last}")
            got = [d for d in Repo({"g.py": was}, {"g.py": now}).scan()["decisions"] if d["kind"] == "signature-changed"]
            self.assertEqual(["Calls that exist still work" in d["why"] for d in got], [fits], last)


if __name__ == "__main__":
    unittest.main()
