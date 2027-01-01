"""`--recent N`: what the last commits would have been stopped for, in one command on a clean tree."""
import json
import os
import re
import sys
import unittest
from pathlib import Path

from test_retro import STRIPE, commit
from test_tookliberties import GIT_ENV, TOOL, Repo, sh, write

TEST = "def test_a():\n    assert a() == 1\n"
SKIPPED = "@pytest.mark.skip\n" + TEST


class Recent(unittest.TestCase):
    def setUp(self):
        self.repo = Repo({"src/a.py": "x = 1\n", "tests/test_a.py": TEST, "src/b.py": "y = 1\n"}, {})

    def recent(self, *args, env=None):
        p = self.repo.run("--recent", *args, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def test_only_hard_findings_grouped_by_commit_hardest_first(self):
        costly = commit(self.repo, "a cap", {"src/a.py": "x = 1\nMAX_ROWS = 50\n"})
        drop = commit(self.repo, "cleanup", {"migrations/2.sql": "ALTER TABLE users DROP COLUMN email;\n"})
        skip = commit(self.repo, "wip", {"tests/test_a.py": SKIPPED})
        out = self.recent()
        self.assertRegex(out.splitlines()[0], r"^scanned 4 commits in \d+\.\ds · 2 commits with decisions to check · 2 with nothing hard to undo$")
        self.assertIn(f"{drop}  2026-11-02  cleanup\n  CAN'T UNDO", out)
        self.assertIn(f"{skip}  2026-11-02  wip\n  HARD TO UNDO", out)
        self.assertLess(out.index(drop), out.index(skip))          # though the other one is newer
        self.assertNotIn(costly, out)
        self.assertNotIn("COSTLY", out)
        self.assertIn("tests/test_a.py:1", out)
        last = out.splitlines()[-1]
        version = sh(self.repo.root, sys.executable, TOOL, "--version").stdout.split()[1]
        self.assertTrue(last.startswith("next: ") and f"`uses: rossbuckley/tookliberties@v{version}`" in last, last)

    def test_a_rewritten_expectation_shows_both_values(self):
        commit(self.repo, "fix the rounding", {"tests/test_a.py": TEST.replace("== 1", "== 2")})
        out = self.recent()
        self.assertIn("− assert a() == 1", out)
        self.assertIn("+ assert a() == 2", out)

    def test_nothing_found_is_one_line(self):
        out = self.recent()
        self.assertRegex(out, r"\Ascanned 1 commit in \d+\.\ds · 0 commits with decisions to check · 1 with nothing hard to undo\n\Z")

    def test_json_count_and_defaults(self):
        for i in range(32):
            commit(self.repo, f"step {i}", {"src/a.py": f"x = {i + 2}\n"})
        skip = commit(self.repo, "wip", {"tests/test_a.py": SKIPPED})
        r = json.loads(self.recent("--json"))
        self.assertEqual((r["schema"], r["commits_scanned"], r["commits_with_decisions"], r["commits_clean"]), ("unasked.recent/v1", 30, 1, 29))
        c = r["commits"][0]
        self.assertEqual((c["commit"][:len(skip)], c["date"], c["subject"]), (skip, "2026-11-02", "wip"))
        self.assertEqual([(d["kind"], d["tier"], d["file"]) for d in c["decisions"]], [("test-skipped", "hard", "tests/test_a.py")])
        self.assertEqual((r["not_fully_read"], r["shallow"], r["left_out"]), ([], False, {"named_in_commit_message": [], "approved": 0}))
        self.assertEqual(json.loads(self.recent("5", "--json"))["commits_scanned"], 5)

    def test_the_same_findings_as_scanning_the_commit_itself(self):
        commit(self.repo, "wip", {"tests/test_a.py": SKIPPED, "src/k.py": f'K = "{STRIPE}"\n', "migrations/2.sql": "DROP TABLE users;\n"})
        there = json.loads(self.recent("1", "--json"))["commits"][0]["decisions"]
        here = json.loads(self.repo.run("HEAD~1..HEAD", "--json", "--no-session").stdout)["decisions"]
        self.assertEqual([d["id"] for d in there], [d["id"] for d in here if d["tier"] in ("cant", "hard")])
        self.assertNotIn(STRIPE, self.recent("1") + self.recent("1", "--json"))

    def test_a_decision_the_message_names_is_left_out_and_said(self):
        named = commit(self.repo, "Skip test_a", {"tests/test_a.py": SKIPPED})
        out = self.recent()
        self.assertIn(f"left out: 1 decision the commit message names ({named})", out)
        r = json.loads(self.recent("--json"))
        self.assertEqual([x["commit"][:len(named)] for x in r["left_out"]["named_in_commit_message"]], [named])

    def test_no_agent_session_is_read(self):
        home = Path(self.repo.root).resolve() / ".git" / "home"
        folder = home / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(Path(self.repo.root).resolve()))
        folder.mkdir(parents=True)
        said = {"type": "user", "cwd": str(Path(self.repo.root).resolve()), "timestamp": "2020-01-01T00:00:00Z",
                "message": {"role": "user", "content": "Do not touch tests. Set MAX_ROWS = 6."}}
        (folder / "s.jsonl").write_text(json.dumps(said) + "\n", encoding="utf-8")
        env = {**GIT_ENV, "HOME": str(home), "CLAUDE_CONFIG_DIR": str(home / ".claude")}
        commit(self.repo, "wip", {"tests/test_a.py": TEST + "    assert b() == 2\n", "src/a.py": "MAX_ROWS = 50\n"})
        alone = json.loads(self.repo.run("HEAD~1..HEAD", "--json", env=env).stdout)
        self.assertTrue([d for d in alone["decisions"] if "contradicts" in d], alone["ask"])   # a plain scan does read it
        r = json.loads(self.recent("1", "--json", env=env))
        self.assertEqual(r["commits"], [])
        self.assertNotIn("MAX_ROWS = 6", json.dumps(r))

    def test_bulk_is_skipped_and_a_long_file_of_your_own_is_named(self):
        commit(self.repo, "deps", {"package-lock.json": '{"a": 1}\n' * 30_000, "vendor/x/a.py": "eval(input())\n" * 30_000, "tests/test_a.py": SKIPPED})
        (Path(self.repo.root) / "blob.bin").write_bytes(b"\0\1" * 2_000_000)
        big = commit(self.repo, "data", {"src/table.py": "ROW = 1\n" * 20_001})
        out = self.recent()
        self.assertIn("scanned 3 commits", out)
        self.assertIn("1 commit with decisions to check · 1 with nothing hard to undo · 1 not fully read", out)   # never called clean
        self.assertRegex(out, rf"not fully read: {big}, .*src/table\.py")
        self.assertNotIn("package-lock", out)
        r = json.loads(self.recent("--json"))
        self.assertEqual([s["path"] for x in r["not_fully_read"] for s in x["skipped"]], ["src/table.py"])

    def test_merges_are_left_out_and_uncommitted_work_is_not_history(self):
        sh(self.repo.root, "git", "switch", "-q", "-c", "side")
        side = commit(self.repo, "side", {"tests/test_a.py": SKIPPED})
        sh(self.repo.root, "git", "switch", "-q", "main")
        sh(self.repo.root, "git", "merge", "-q", "--no-ff", "-m", "merge", "side")
        write(self.repo.root, {"migrations/2.sql": "DROP TABLE users;\n"})
        r = json.loads(self.recent("--json"))
        self.assertEqual((r["commits_scanned"], [c["commit"][:len(side)] for c in r["commits"]]), (2, [side]))

    def test_it_runs_no_code_from_the_scanned_folder(self):
        for name in ("json", "multiprocessing", "subprocess", "re", "ast"):
            write(self.repo.root, {f"{name}.py": "open('ran', 'w').close()\n"})
        commit(self.repo, "wip", {"tests/test_a.py": SKIPPED})
        self.assertIn(" 1 commit with decisions", self.recent())
        self.assertFalse(os.path.exists(os.path.join(self.repo.root, "ran")))

    def test_bad_input(self):
        for args in (("0",), ("-3",), ("5", "main"), ("--fail-on", "hard"), ("--staged",), ("--all",), ("--retro",), ("--since", "HEAD~1"), ("--limit", "3")):
            self.assertEqual(self.repo.run("--recent", *args).returncode, 2, args)
        self.assertIn("no commits yet", self.unborn().stderr)

    def unborn(self):
        root = Path(self.repo.root) / ".git" / "fresh"
        root.mkdir()
        sh(str(root), "git", "init", "-q")
        p = sh(str(root), sys.executable, TOOL, "--recent")
        self.assertEqual((p.returncode, p.stdout), (2, ""))
        return p

    def test_the_link_it_prints_is_a_heading_of_the_readme(self):
        readme = (Path(TOOL).parent / "README.md").read_text(encoding="utf-8")
        anchor = re.search(r"\{_ACTION\}#([\w-]+)", Path(TOOL).read_text(encoding="utf-8")).group(1)
        slug = lambda h: re.sub(r"[^\w\- ]", "", h.strip().lower()).replace(" ", "-")
        self.assertIn(anchor, [slug(h) for h in re.findall(r"(?m)^#+ (.*)$", readme)])


if __name__ == "__main__":
    unittest.main()
