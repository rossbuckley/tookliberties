"""The receipt ledger: what each scan caught and what became of it, written outside the scanned repository."""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from test_tookliberties import GIT_ENV, Repo, TOOL, sh, write

STRIPE = "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc9Xk2"
CAP = "MAX_POOL_LIMIT = 256\n"
RESOLVED = "resolved_without_approval"


class Receipts(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="tookliberties-receipts-")
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.path = Path(self.home) / "deep" / "receipts.jsonl"
        self.env = {**{k: v for k, v in GIT_ENV.items() if not k.startswith("UNASKED_")},
                    "HOME": self.home, "UNASKED_RECEIPTS_PATH": str(self.path)}

    def scan(self, repo, *args, env=None):
        p = repo.run("--no-session", *args, env=env or self.env)
        self.assertNotIn("receipt", p.stderr)
        return p

    def rows(self, kind="finding", path=None):
        path = path or self.path
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        self.assertTrue(not text or text.endswith("\n"))
        return [r for r in map(json.loads, text.splitlines()) if r["type"] == kind]

    def statuses(self):
        return [r["status"] for r in self.rows()]

    def commit(self, repo, msg="work"):
        sh(repo.root, "git", "add", "-A")
        self.assertEqual(sh(repo.root, "git", "commit", "-qm", msg).returncode, 0)

    # ── switching it on ──────────────────────────────────────────────────────

    def test_off_unless_asked_for(self):
        repo = Repo({}, {"src/a.py": CAP})
        env = {k: v for k, v in self.env.items() if k != "UNASKED_RECEIPTS_PATH"}
        default = Path(self.home) / ".local/share/unasked/receipts.jsonl"
        self.scan(repo, env=env)
        self.scan(repo, env={**self.env, "UNASKED_RECEIPTS": "0"})
        self.assertFalse(default.exists() or self.path.exists())
        self.scan(repo, env={**env, "UNASKED_RECEIPTS": "1"})
        self.assertEqual(len(self.rows(path=default)), 1)
        self.scan(repo, "--receipts", env=env)
        self.assertEqual(len(self.rows("run", default)), 2)
        self.assertEqual(default.stat().st_mode & 0o777, 0o600)   # it quotes source code

    def test_a_record_and_an_untouched_working_tree(self):
        repo = Repo({"src/a.py": "x = 1\n"}, {"src/a.py": "x = 1\n" + CAP})
        sh(repo.root, "git", "remote", "add", "origin", "https://user:hunter2pass@example.com/acme/shop.git")
        look = lambda: (sh(repo.root, "git", "status", "--porcelain", "--ignored").stdout,
                        sorted(str(p) for p in Path(repo.root).rglob("*")))
        before, plain = look(), repo.run("--no-session", "--json", env={**self.env, "UNASKED_RECEIPTS": "0"})
        logged = self.scan(repo, "--json")
        self.assertEqual((logged.stdout, logged.returncode, logged.stderr), (plain.stdout, plain.returncode, plain.stderr))
        self.assertEqual(look(), before)
        row, = self.rows()
        self.assertRegex(row["ts"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00$")
        head = sh(repo.root, "git", "rev-parse", "HEAD").stdout.strip()
        want = {"repo": "shop", "branch": "main", "commit": head, "range": "uncommitted changes", "source": "cli",
                "finding": json.loads(plain.stdout)["decisions"][0]["id"], "kind": "default-guessed",
                "category": "guessed defaults", "tier": "costly", "file": "src/a.py", "line": 2,
                "snippet": "MAX_POOL_LIMIT = 256", "status": "open"}
        self.assertEqual({k: row.get(k) for k in want}, want)
        self.assertNotIn("hunter2pass", self.path.read_text())

    def test_a_ledger_inside_the_scanned_repository_is_refused(self):
        repo = Repo({}, {"src/a.py": CAP})
        link = Path(self.home) / "link"
        link.symlink_to(repo.root)
        for path in (Path(repo.root) / "receipts.jsonl", link / "sub" / "receipts.jsonl"):
            p = repo.run("--no-session", env={**self.env, "UNASKED_RECEIPTS_PATH": str(path)})
            self.assertEqual(p.returncode, 0)
            self.assertIn("inside the repository", p.stderr)
            self.assertFalse(path.exists() or path.parent.name == "sub" and path.parent.exists())

    def test_a_ledger_that_cannot_be_written_never_changes_the_result(self):
        repo = Repo({}, {"src/a.py": CAP})
        blocked = Path(self.home) / "file"
        blocked.write_text("")
        p = repo.run("--no-session", env={**self.env, "UNASKED_RECEIPTS_PATH": str(blocked / "receipts.jsonl")})
        self.assertEqual(p.returncode, 0)
        self.assertIn("MAX_POOL_LIMIT", p.stdout)
        self.assertIn("receipt", p.stderr)

    # ── append-only ──────────────────────────────────────────────────────────

    def test_append_only_and_one_row_per_change_of_status(self):
        repo = Repo({}, {"src/a.py": CAP})
        self.scan(repo)
        first = self.path.read_bytes()
        self.scan(repo)
        self.assertTrue(self.path.read_bytes().startswith(first))
        self.assertEqual((self.statuses(), len(self.rows("run"))), (["open"], 2))

    def test_a_torn_line_does_not_stop_the_ledger(self):
        repo = Repo({}, {"src/a.py": CAP})
        self.scan(repo)
        with self.path.open("a") as f:
            f.write('{"type": "finding", "rec')   # the machine went down mid-write
        self.scan(repo)
        good = [ln for ln in self.path.read_text().splitlines() if ln.endswith("}")]
        self.assertEqual(sum(json.loads(ln)["type"] == "run" for ln in good), 2)

    def test_scans_at_the_same_time_do_not_repeat_or_tear_rows(self):
        repo = Repo({}, {"src/a.py": CAP})
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(lambda _: self.scan(repo), range(6)))
        self.assertEqual((self.statuses(), len(self.rows("run"))), (["open"], 6))

    # ── secrets ──────────────────────────────────────────────────────────────

    def test_a_caught_key_is_never_written(self):
        password = "Zq8vN2kLm4Rt7Xw1Yb6Pc3Hd"
        repo = Repo({}, {"tests/test_pay.py": f'KEY = "{STRIPE}"\n',
                         "src/lib.rs": f'#[cfg(test)]\nmod t {{\n    const K: &str = "{STRIPE}";\n}}\n',
                         "src/db.py": f'DB = "postgres://app:{password}@db.internal/app"\nretry_limit = 5  # {STRIPE}\n'})
        self.scan(repo)
        for path in ("tests/test_pay.py", "src/lib.rs", "src/db.py"):
            (Path(repo.root) / path).unlink()
        self.scan(repo)
        text = "".join(p.read_text() for p in Path(self.home).rglob("*") if p.is_file())
        self.assertEqual(self.statuses().count("open"), 4)
        self.assertEqual(self.statuses().count(RESOLVED), 4)
        for secret in (STRIPE, STRIPE[8:], STRIPE[4:16], password, password[4:]):
            self.assertNotIn(secret, text)
        self.assertIn("•", next(r for r in self.rows() if r["file"] == "tests/test_pay.py")["snippet"])

    # ── what became of a finding ─────────────────────────────────────────────

    def test_a_reverted_decision_is_resolved_without_approval(self):
        repo = Repo({"src/a.py": "x = 1\n"}, {"src/a.py": "x = 1\n" + CAP})
        self.scan(repo)
        write(repo.root, {"src/a.py": "x = 1\ny = 2\n"})
        self.scan(repo)
        self.assertEqual(self.statuses(), ["open", RESOLVED])
        a, b = self.rows()
        self.assertEqual(a["receipt"], b["receipt"])
        self.scan(repo)
        self.assertEqual(self.statuses(), ["open", RESOLVED])   # said once
        write(repo.root, {"src/a.py": "x = 1\n" + CAP})
        self.scan(repo)
        self.assertEqual(self.statuses(), ["open", RESOLVED, "open"])   # and it can come back

    def test_out_of_the_scan_is_not_resolved(self):
        """Committing a decision, then scanning something else, makes it vanish from the output, not from the code."""
        repo = Repo({"src/a.py": "x = 1\n"}, {"src/a.py": "x = 1\n" + CAP})
        self.scan(repo)
        self.commit(repo)
        write(repo.root, {"README.md": "hello\n"})
        self.scan(repo)
        self.commit(repo)
        self.scan(repo, "HEAD~1..HEAD")
        write(repo.root, {"src/a.py": "# moved down\nx = 1\n" + CAP})
        self.scan(repo, "--staged")
        self.assertEqual(self.statuses(), ["open"])
        write(repo.root, {"src/a.py": "x = 1\n"})
        self.scan(repo)
        self.assertEqual(self.statuses(), ["open", RESOLVED])

    def test_a_fix_beside_the_line_counts(self):
        """The handler gets a body: the flagged line stays, the finding does not."""
        def body(then):
            return f"def f():\n    try:\n        go()\n    except Exception:\n        {then}\n"
        repo = Repo({"src/a.py": "x = 1\n"}, {"src/a.py": body("pass")})
        self.scan(repo)
        write(repo.root, {"src/a.py": body("log.exception('go'); raise")})
        self.scan(repo)
        self.assertEqual(self.statuses(), ["open", RESOLVED])

    def test_a_removed_check_is_resolved_when_it_is_put_back(self):
        check = "    if not allowed(request):\n        raise PermissionDenied()\n"
        both = f"def a(request):\n{check}    go()\n\ndef b(request):\n{check}    stop()\n"
        repo = Repo({"src/a.py": both, "README.md": "x\n"}, {"src/a.py": both.replace(check, "", 1)})
        self.scan(repo)
        n = len(self.statuses())
        self.assertGreater(n, 0)
        self.commit(repo)
        write(repo.root, {"README.md": "y\n"})
        self.scan(repo)   # the same check still stands in b(); that does not put it back in a()
        self.assertEqual(self.statuses(), ["open"] * n)
        write(repo.root, {"src/a.py": both})
        self.scan(repo)
        self.assertEqual(self.statuses(), ["open"] * n + [RESOLVED] * n)

    def test_history_that_was_already_gone_is_not_a_fix(self):
        repo = Repo({"src/a.py": "x = 1\n"}, {"src/a.py": "x = 1\n" + CAP}, commit_after=True)
        write(repo.root, {"src/a.py": "x = 1\n"})
        self.commit(repo)
        self.scan(repo, "HEAD~2..HEAD~1")
        self.scan(repo)
        self.assertEqual(self.statuses(), ["open"])

    def test_the_same_choice_reformatted_is_not_a_fix(self):
        repo = Repo({"src/a.rs": "fn a() {}\n"}, {"src/a.rs": "fn a() {}\nconst MAX_POOL_LIMIT: usize = 256;\n"})
        self.scan(repo)
        write(repo.root, {"src/a.rs": "fn a() {}\npub const MAX_POOL_LIMIT: u64 = 256;\n"})
        self.scan(repo)
        self.assertNotIn(RESOLVED, self.statuses())

    def test_a_scanner_with_other_rules_is_not_a_fix(self):
        repo = Repo({}, {"src/a.py": "retry_limit = 4\n"})
        self.scan(repo)
        quiet = Path(self.home) / "tookliberties"   # an upgrade that no longer reports this value
        quiet.write_text(Path(TOOL).read_text().replace('if val == "-1" or', 'if val == "4" or val == "-1" or'))
        p = sh(repo.root, sys.executable, str(quiet), "--no-session", env=self.env)
        self.assertIn("no open findings", p.stdout)
        self.assertEqual(self.statuses(), ["open"])

    def test_a_renamed_file_or_another_branch_is_not_a_fix(self):
        repo = Repo({"src/a.py": "x = 1\n"}, {"src/a.py": "x = 1\n" + CAP})
        self.scan(repo)
        sh(repo.root, "git", "mv", "src/a.py", "src/b.py")
        self.scan(repo)
        self.assertNotIn(RESOLVED, self.statuses())
        sh(repo.root, "git", "switch", "-qc", "feature")
        self.commit(repo)
        self.scan(repo, "main..HEAD")
        sh(repo.root, "git", "switch", "-q", "main")
        self.scan(repo)
        open_now = [r for r in self.rows() if r["file"] == "src/b.py"]
        self.assertEqual({r["status"] for r in open_now}, {"open"})

    def test_two_clones_with_one_name_do_not_resolve_each_other(self):
        repo = Repo({"src/a.py": "x = 1\n"}, {"src/a.py": "x = 1\n" + CAP})
        with tempfile.TemporaryDirectory() as d:
            clone = Path(d) / Path(repo.root).name
            sh(d, "git", "clone", "-q", repo.root, str(clone))
            self.scan(repo)
            sh(clone, sys.executable, TOOL, "--no-session", env=self.env)
        self.assertEqual(self.statuses(), ["open"])

    def test_approved(self):
        repo = Repo({"src/a.py": "x = 1\n"}, {"src/a.py": "x = 1\n" + CAP})
        self.scan(repo)
        self.assertEqual(self.scan(repo, "--approve", "1", "--reason", "agreed").returncode, 0)
        self.assertEqual(self.statuses(), ["open", "approved"])   # at once, not at the next scan that covers it
        self.scan(repo)
        write(repo.root, {"src/a.py": "x = 1\n"})
        self.scan(repo)
        self.assertEqual(self.statuses(), ["open", "approved"])

    def test_what_the_ask_covers_is_not_a_catch(self):
        repo = Repo({}, {"package.json": '{"dependencies":{"papaparse":"5.4.1"}}\n'})
        self.scan(repo, "--ask", "Install papaparse.")
        self.assertEqual((self.statuses(), len(self.rows("run"))), ([], 1))

    # ── hooks ────────────────────────────────────────────────────────────────

    def hook(self, repo, kind, payload, env=None):
        flag = ["--claude-hook"] if kind == "claude" else ["--agent-hook", kind]
        p = repo.run(*flag, env={**(env or self.env), "CLAUDE_CONFIG_DIR": self.home}, stdin=json.dumps(payload))
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def test_agent_hooks_record_the_catch_and_the_fix_in_the_same_turn(self):
        for kind in ("claude", "codex"):
            with self.subTest(kind):
                repo = Repo({"src/a.py": "x = 1\n"}, {})
                call = lambda event, **kw: self.hook(repo, kind, {"hook_event_name": event, "session_id": "s", "cwd": repo.root, **kw})
                call("SessionStart")
                write(repo.root, {"src/a.py": f'x = 1\nKEY = "{STRIPE}"\n'})
                self.assertEqual(json.loads(call("Stop"))["decision"], "block")
                write(repo.root, {"src/a.py": "x = 1\n"})
                self.assertEqual(call("Stop", stop_hook_active=True), "")
                mine = [r for r in self.rows() if r["source"] == kind]
                self.assertEqual([r["status"] for r in mine], ["open", RESOLVED])
                self.assertNotIn(STRIPE, self.path.read_text())

    def test_the_second_stop_stays_silent_when_nothing_was_fixed(self):
        repo = Repo({"src/a.py": "x = 1\n"}, {})
        call = lambda event, **kw: self.hook(repo, "claude", {"hook_event_name": event, "session_id": "s", "cwd": repo.root, **kw})
        call("SessionStart")
        write(repo.root, {"src/a.py": f'x = 1\nKEY = "{STRIPE}"\n'})
        call("Stop")
        self.assertEqual(call("Stop", stop_hook_active=True), "")
        self.assertEqual(self.statuses(), ["open"])

    def test_antigravity_hook(self):
        repo = Repo({"src/a.py": "x = 1\n"}, {})
        base = {"conversationId": "c", "workspacePaths": [repo.root]}
        self.hook(repo, "antigravity", base)
        write(repo.root, {"src/a.py": 'x = 1\nDEFAULT_REGION = "eu-west-1"\n'})
        out = self.hook(repo, "antigravity", {**base, "terminationReason": "NO_TOOL_CALL"})
        self.assertEqual(json.loads(out), {"decision": "allow"})   # an easy one: recorded, not worth stopping for
        self.assertEqual([(r["source"], r["status"]) for r in self.rows()], [("antigravity", "open")])

    def test_git_hooks_name_themselves(self):
        repo = Repo({"src/a.py": "x = 1\n"}, {})
        for kind in ("pre-commit", "pre-push"):
            self.assertEqual(repo.run("--install-hook", kind, env=self.env).returncode, 0)
        write(repo.root, {"src/a.py": "x = 1\n" + CAP})
        sh(repo.root, "git", "add", "-A")
        self.assertEqual(sh(repo.root, "git", "commit", "-qm", "cap", env=self.env).returncode, 0)
        write(repo.root, {"src/b.py": "retry_limit = 4\n"})
        sh(repo.root, "git", "add", "-A")
        self.assertEqual(sh(repo.root, "git", "commit", "-qnm", "unhooked", env=self.env).returncode, 0)
        with tempfile.TemporaryDirectory() as bare:
            sh(bare, "git", "init", "-q", "--bare")
            self.assertEqual(sh(repo.root, "git", "push", "-q", bare, "main", env=self.env).returncode, 0)
        self.assertEqual([(r["source"], r["file"]) for r in self.rows()], [("pre-commit", "src/a.py"), ("pre-push", "src/b.py")])
        self.assertEqual(sh(repo.root, "git", "status", "--porcelain").stdout, "")

    def test_a_hook_installed_with_receipts_needs_no_environment(self):
        """Desktop apps start agents without the shell's variables, so the choice is written into the hook."""
        repo = Repo({"src/a.py": "x = 1\n"}, {})
        self.assertEqual(repo.run("--install-hook", "all", env=self.env).returncode, 0)
        bare_env = {k: v for k, v in self.env.items() if k != "UNASKED_RECEIPTS_PATH"}
        write(repo.root, {"src/a.py": "x = 1\n" + CAP})
        sh(repo.root, "git", "add", "src")
        self.assertEqual(sh(repo.root, "git", "commit", "-qm", "cap", env=bare_env).returncode, 0)
        self.assertEqual([r["source"] for r in self.rows()], ["pre-commit"])
        for cfg in (".claude/settings.local.json", ".codex/hooks.json", ".agents/hooks.json"):
            self.assertIn("--receipts-path", (Path(repo.root) / cfg).read_text())
        self.assertIn("pre-commit: active, pinned", repo.run("--doctor").stdout)
        plain = Repo({}, {})
        plain.run("--install-hook", "pre-commit", env=bare_env)
        self.assertNotIn("--receipts-path", (Path(plain.root) / ".git/hooks/pre-commit").read_text())

    # ── reading it back ──────────────────────────────────────────────────────

    def test_summary_and_tags(self):
        repo = Repo({}, {"src/a.py": CAP + "retry_limit = 4\n", "tests/test_k.py": f'KEY = "{STRIPE}"\n'})
        empty = repo.run("--receipts-summary", env=self.env)
        self.assertEqual(empty.returncode, 0)
        self.assertIn("no receipts", empty.stdout)
        self.assertFalse(self.path.exists())
        self.scan(repo)
        (Path(repo.root) / "tests/test_k.py").unlink()
        self.scan(repo)
        cap, retry = (next(r["receipt"] for r in self.rows() if n in r["title"]) for n in ("MAX_POOL", "retry"))
        for rid, verdict in ((cap, "noise"), (cap, "real"), (retry, "noise")):   # the last tag wins
            p = repo.run("--tag-receipt", rid, verdict, env=self.env)
            self.assertEqual(p.returncode, 0, p.stderr)
        before = self.path.read_bytes()
        out = repo.run("--receipts-summary", env=self.env).stdout
        self.assertEqual(self.path.read_bytes(), before)
        for want in (r"runs\s+2\b", r"catches\s+3\b", r"1 real, 1 noise, 1 untagged", r"precision\s+50%",
                     r"resolved without approval\s+1\b", r"CAN'T UNDO\s+1\b", r"COSTLY TO UNDO\s+2\b",
                     r"guessed defaults\s+2\b", r"hardcoded credentials\s+1\b"):
            self.assertRegex(out, want)
        listed = out[out.index("last "):]
        self.assertIn(cap, listed)
        self.assertNotIn(retry, listed)   # noise is left out
        self.assertNotIn(STRIPE, out)

    def test_bad_tags_are_refused(self):
        repo = Repo({}, {"src/a.py": CAP})
        self.scan(repo)
        rid = self.rows()[0]["receipt"]
        for args in (("0000000000", "real"), (rid, "maybe")):
            self.assertEqual(repo.run("--tag-receipt", *args, env=self.env).returncode, 2)
        self.assertEqual(self.rows("tag"), [])

    def test_the_summary_lists_ten(self):
        repo = Repo({}, {f"src/m{i}.py": f"retry_limit = {i + 2}\n" for i in range(14)})
        self.scan(repo)
        out = repo.run("--receipts-summary", env=self.env).stdout
        self.assertEqual(len(re.findall(r"src/m\d+\.py:1", out)), 10)


if __name__ == "__main__":
    unittest.main()
