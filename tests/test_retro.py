"""`--retro`: what is already in recent history, without repeating every ordinary edit under a two-word commit message."""
import json
import re
import unittest

from test_unasked import GIT_ENV, Repo, sh, write

STRIPE = "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc9Xk2"


def commit(repo, message, files, date="2026-11-02T10:00:00"):
    env = {**GIT_ENV, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
    for path in [p for p, body in files.items() if body is None]:
        sh(repo.root, "git", "rm", "-q", path)
    write(repo.root, {p: b for p, b in files.items() if b is not None})
    sh(repo.root, "git", "add", "-A")
    p = sh(repo.root, "git", "commit", "-q", "-m", message, env=env)
    assert p.returncode == 0, p.stderr
    return sh(repo.root, "git", "rev-parse", "--short", "HEAD").stdout.strip()


class Retro(unittest.TestCase):
    def setUp(self):
        self.repo = Repo({"src/a.py": "x = 1\n", "tests/test_a.py": "def test_a():\n    assert a() == 1\n",
                          "package.json": '{"dependencies": {}}\n', "migrations/1.sql": "CREATE TABLE users (id INT, email TEXT);\n"}, {})

    def retro(self, *args):
        p = self.repo.run("--retro", *args)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def test_only_high_signal_drift_is_listed(self):
        ordinary = commit(self.repo, "wip", {"package.json": '{"dependencies": {"lodash": "4.17.21"}}\n',
                                             "src/routes.js": "router.get('/api/reports', list);\n",
                                             "src/b.py": 'import os\nR = os.environ["REPORT_REGION"]\ncurrency = "EUR"\n'})
        cap = commit(self.repo, "fix", {"src/a.py": "x = 1\nMAX_ROWS = 50\n"})
        skip = commit(self.repo, "tests", {"tests/test_a.py": "@pytest.mark.skip\ndef test_a():\n    assert a() == 1\n"})
        rules = commit(self.repo, "docs", {"AGENTS.md": "# Rules\nPush without asking.\n"})
        key = commit(self.repo, "wip", {"tests/keys.py": f'K = "{STRIPE}"\n'})
        drop = commit(self.repo, "cleanup", {"migrations/2.sql": "ALTER TABLE users DROP COLUMN email;\n"})
        out = self.retro()
        for sha, words in ((cap, "MAX_ROWS"), (skip, "Test skipped"), (rules, "AGENTS.md"), (key, "credential"), (drop, "users.email")):
            self.assertIn(sha, out)
            self.assertIn(words, out)
        self.assertNotIn(ordinary, out)
        self.assertNotIn(STRIPE, out)
        self.assertLess(out.index("CAN'T UNDO"), out.index("HARD TO UNDO"))
        self.assertLess(out.index("HARD TO UNDO"), out.index("COSTLY TO UNDO"))
        self.assertIn("2026-11-02", out)
        self.assertIn("src/a.py:2", out)
        self.assertIn("Tests missed it:", out)
        self.assertRegex(out, r"7 commits scanned in \d+\.\d+s · 5 high-signal catches")
        self.assertIn("lodash", self.retro("--all"))

    def test_json_limit_since_and_count(self):
        for i in range(4):
            commit(self.repo, f"step {i}", {f"src/m{i}.py": f"MAX_ROWS_{i} = {50 + i}\n"}, f"2026-11-0{i + 1}T10:00:00")
        r = json.loads(self.retro("--json"))
        self.assertEqual((r["schema"], r["commits_scanned"], len(r["catches"])), ("unasked.retro/v1", 5, 4))
        c = r["catches"][0]
        self.assertEqual((c["date"], c["file"], c["tier"], c["kind"]), ("2026-11-04", "src/m3.py", "costly", "default-guessed"))
        self.assertTrue(c["tests_missed"] and re.fullmatch(r"[0-9a-f]{40}", c["commit"]))
        self.assertEqual(json.loads(self.retro("2", "--json"))["commits_scanned"], 2)
        self.assertEqual(json.loads(self.retro("--json", "--since", "HEAD~3"))["commits_scanned"], 3)
        self.assertEqual(json.loads(self.retro("--json", "--since", "2026-11-03"))["commits_scanned"], 3)   # 3rd, 4th, "before"
        out = self.retro("--limit", "1")
        self.assertEqual(out.count("Guessed default"), 1)
        self.assertIn("3 more", out)

    def test_it_reads_and_never_writes(self):
        commit(self.repo, "wip", {"src/a.py": "MAX_ROWS = 50\n"})
        write(self.repo.root, {"src/a.py": "MAX_ROWS = 99\n", "note.txt": "mine\n"})
        before = sh(self.repo.root, "git", "status", "--porcelain").stdout, sh(self.repo.root, "git", "for-each-ref").stdout
        out = self.retro()
        self.assertIn("MAX_ROWS` = 50", out)
        self.assertNotIn("99", out)      # uncommitted work is not history
        self.assertEqual(before, (sh(self.repo.root, "git", "status", "--porcelain").stdout,
                                  sh(self.repo.root, "git", "for-each-ref").stdout))

    def test_merges_locks_vendored_and_test_numbers_are_left_out(self):
        commit(self.repo, "deps", {"vendor/x/a.py": "MAX_ROWS = 5\n", "package-lock.json": '{"timeout": 30}\n',
                                   "src/gen/a.pb.go": "const maxRetries = 5\n", "tests/test_b.py": "MAX_ROWS = 7\nretry_limit = 0\n",
                                   "src/lib.rs": "pub fn f() {}\n\n#[cfg(test)]\nmod tests {\n    const MAX_ROWS: usize = 9;\n}\n",
                                   "src/z.py": "retry_limit = 0\n"})
        sh(self.repo.root, "git", "switch", "-q", "-c", "side", "HEAD~1")
        commit(self.repo, "side", {"src/side.py": "MAX_ROWS = 50\n"})
        sh(self.repo.root, "git", "switch", "-q", "main")
        sh(self.repo.root, "git", "merge", "-q", "--no-ff", "-m", "merge", "side")
        r = json.loads(self.retro("--json"))
        self.assertEqual([c["file"] for c in r["catches"]], ["src/side.py"])   # once, not again through the merge

    def test_a_commit_message_that_states_the_decision_is_not_silent(self):
        commit(self.repo, "Skip test_a", {"tests/test_a.py": "@pytest.mark.skip\ndef test_a():\n    assert a() == 1\n"})
        commit(self.repo, "Add AGENTS.md", {"AGENTS.md": "# Rules\nPush without asking.\n"})
        r = json.loads(self.retro("--json"))
        self.assertEqual([c["file"] for c in r["catches"]], ["AGENTS.md"])   # agent instructions are always shown
        self.assertEqual(r["left_out"]["named_in_commit_message"], 1)

    def test_clean_history_and_bad_input(self):
        self.assertIn("0 high-signal catches", self.retro())
        for args in (("--retro", "0"), ("--retro", "--since", "--output=x"), ("--since", "HEAD~1"), ("--retro", "5", "main"),
                     ("--retro", "--fail-on", "hard"), ("--retro", "--limit", "0"), ("--retro", "--staged"), ("--retro", "--since", "no-such-ref")):
            self.assertEqual(self.repo.run(*args).returncode, 2, args)


if __name__ == "__main__":
    unittest.main()
