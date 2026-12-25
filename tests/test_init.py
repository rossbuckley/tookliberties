"""`tookliberties init`: one step for a person, closed to agents. And the packaging that lets uvx and pipx run this one file."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_tookliberties import GIT_ENV, TOOL, Repo, sh

ROOT = Path(TOOL).parent


class Init(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.env = {**GIT_ENV, "HOME": str(self.home)}

    def test_one_step_inside_a_repository(self):
        (self.home / ".claude").mkdir()
        repo = Repo({"a.py": "x = 1\n"}, {})
        root = Path(repo.root)
        p = repo.run("init", env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.home / ".claude/skills/tookliberties/SKILL.md").is_file())
        self.assertIn("--claude-hook", (root / ".claude/settings.local.json").read_text(encoding="utf-8"))
        for hook in ("pre-commit", "pre-push"):
            self.assertIn("--pinned-sha256", (root / ".git/hooks" / hook).read_text(encoding="utf-8"))
        self.assertFalse((root / ".codex").exists())                 # not on this machine, so nothing for it
        self.assertFalse((root / ".agents").exists())
        self.assertFalse((root / ".github").exists())                # CI is a change to the project, not to this clone
        before = (root / ".claude/settings.local.json").read_bytes()
        self.assertEqual(repo.run("init", env=self.env).returncode, 0)
        self.assertEqual((root / ".claude/settings.local.json").read_bytes(), before)   # twice is the same as once

    def test_a_hook_that_is_somebody_elses_stays_and_the_rest_goes_on(self):
        (self.home / ".codex").mkdir()
        repo = Repo({"a.py": "x = 1\n"}, {})
        theirs = Path(repo.root) / ".git/hooks/pre-commit"
        theirs.parent.mkdir(exist_ok=True)
        theirs.write_text("#!/bin/sh\nnpm test\n", encoding="utf-8")
        p = repo.run("init", env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(theirs.read_text(encoding="utf-8"), "#!/bin/sh\nnpm test\n")
        self.assertIn("! pre-commit: incompatible existing hook", p.stdout)
        self.assertTrue((Path(repo.root) / ".codex/hooks.json").is_file())
        self.assertTrue((Path(repo.root) / ".git/hooks/pre-push").is_file())

    def test_outside_a_repository_it_is_the_skill_alone(self):
        p = sh(str(self.home), sys.executable, TOOL, "init", env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.home / ".agents/skills/tookliberties/SKILL.md").is_file())
        self.assertIn("not inside a git repository", p.stdout)

    def test_it_is_a_command_and_not_a_scan(self):
        repo = Repo({"a.py": "x = 1\n"}, {"a.py": "x = 1\nMAX_ROWS = 50\n"})
        for extra in (["--ask", "x"], ["--json"], ["--staged"]):
            p = repo.run("init", *extra, env=self.env)
            self.assertEqual(p.returncode, 2)
            self.assertIn("refs/heads/init", p.stderr)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_an_agent_may_not_run_it(self):
        repo = Repo({"a.py": "x = 1\n"}, {})
        stopped = ("tookliberties init", "./tookliberties init", "python3 tookliberties init", "python3 -m tookliberties init", "tookl init",
                   "uvx tookliberties init", "uvx --from . tookliberties init", "uvx --from git+https://github.com/o/tookliberties tookliberties init",
                   "uvx tookliberties@0.7.0 init", "uv tool run tookliberties init", "pipx run tookliberties init", "cd /tmp && tookliberties init",
                   "bash -c 'tookliberties init'", "tookliberties --receipts init", "tookliberties 'init'", "env X=1 tookliberties init")
        fine = ("tookliberties --ask init", "tookliberties refs/heads/init", "tookliberties main", "git init tookliberties",
                "grep -rn tookliberties init", "npm init tookliberties-demo", "echo tookliberties init")
        for want, cmds in ((True, stopped), (False, fine)):
            for cmd in cmds:
                for mode, body in (("claude", {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": repo.root}),
                                   ("codex", {"hook_event_name": "PreToolUse", "tool_name": "shell", "tool_input": {"command": cmd}, "cwd": repo.root})):
                    with self.subTest(cmd=cmd, mode=mode):
                        out = repo.run("--agent-hook", mode, env=self.env, stdin=json.dumps(body)).stdout
                        self.assertEqual("agents may not run `tookliberties init`" in out, want, out)


class Packaging(unittest.TestCase):
    TOML = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    VERSION = re.search(r'^VERSION = "([^"]+)"', Path(TOOL).read_text(encoding="utf-8"), re.M).group(1)

    def test_it_depends_on_nothing_and_ships_the_same_file(self):
        self.assertIn("\ndependencies = []\n", self.TOML)
        self.assertIn('requires-python = ">=3.9"', self.TOML)
        self.assertIn('tookliberties = "tookliberties:cli"', self.TOML)
        self.assertIn('"tookliberties" = "tookliberties.py"', self.TOML)
        self.assertNotIn(self.VERSION, self.TOML)                    # read from the file, so the two cannot disagree

    def installed(self, home):
        """What uvx makes of it: the file as a module in an environment of its own."""
        site = home / "env" / "lib" / "site-packages"
        site.mkdir(parents=True)
        shutil.copyfile(TOOL, site / "tookliberties.py")
        return lambda cwd, *args: subprocess.run(
            [sys.executable, "-c", "import sys, tookliberties; sys.exit(tookliberties.cli())", *args], cwd=cwd, capture_output=True,
            encoding="utf-8", env={**GIT_ENV, "HOME": str(home), "PYTHONPATH": str(site)}), site

    def test_nothing_it_sets_up_points_into_the_throwaway_environment(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp).resolve()
            (home / ".claude").mkdir()
            run, site = self.installed(home)
            repo = Repo({"a.py": "x = 1\n"}, {})
            p = run(repo.root, "init")
            self.assertEqual(p.returncode, 0, p.stderr)
            skill = home / ".agents/skills/tookliberties"
            self.assertEqual((skill / "tookliberties").read_bytes(), Path(TOOL).read_bytes())
            shutil.rmtree(home / "env")                               # the cache was cleaned
            for f in (skill / "SKILL.md", Path(repo.root) / ".claude/settings.local.json", Path(repo.root) / ".git/hooks/pre-commit"):
                self.assertNotIn(str(site), f.read_text(encoding="utf-8"), f)
            command = re.search(r"- `(python3 \S+) --ask", (skill / "SKILL.md").read_text(encoding="utf-8")).group(1)
            self.assertEqual(sh(repo.root, "sh", "-c", f"{command} --version").stdout.strip(), f"tookliberties {self.VERSION}")
            self.assertEqual(sh(repo.root, "sh", ".git/hooks/pre-commit").returncode, 0)

    def test_the_homebrew_formula_names_a_released_file_and_its_hash(self):
        rb = (ROOT / "packaging/homebrew/tookliberties.rb").read_text(encoding="utf-8")
        version = re.search(r'url "https://github\.com/rossbuckley/tookliberties/releases/download/v([\d.]+)/tookliberties"', rb).group(1)
        digest = re.search(r'^  sha256 "([0-9a-f]{64})"$', rb, re.M).group(1)
        self.assertIn("--version", rb[rb.index("test do"):])
        if version == "0.8.0":
            self.assertEqual(digest, "935b0b34f4e3e0a17479485c2ad764ca69a79e93489a9729048214b240eb1562")


if __name__ == "__main__":
    unittest.main()
