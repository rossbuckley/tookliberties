"""The tool was called unasked until 0.6.0. What was made under that name has to go on working, and the guard has to know
every name an agent could call the tool by."""
import json
import os
import re
import tempfile
import unittest
from pathlib import Path

from test_tookliberties import GIT_ENV, TOOL, Repo, sh, write

NAMES = ("tookliberties", "tookl", "unasked")


class Rename(unittest.TestCase):
    def test_the_old_command_in_a_checkout_runs_the_same_file(self):
        old = Path(TOOL).with_name("unasked")
        self.assertEqual(old.resolve(), Path(TOOL).resolve())
        self.assertEqual(sh(".", str(old), "--version").stdout, sh(".", TOOL, "--version").stdout)

    def test_an_agent_may_not_approve_or_install_under_any_name(self):
        repo = Repo({"a.py": "x = 1\n"}, {})
        env = {**GIT_ENV, "HOME": repo.root}
        for name in NAMES:
            for cmd in (f"{name} --approve 1", f"python3 ./{name} --approve=1", f"{name}.py --install-hook all",
                        f"/opt/bin/{name} --install-hook=claude"):
                p = repo.run("--claude-hook", env=env, stdin=json.dumps(
                    {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": "Bash", "tool_input": {"command": cmd}}))
                out = json.loads(p.stdout)["hookSpecificOutput"]
                self.assertEqual(out["permissionDecision"], "deny", cmd)

    def test_removing_the_gate_from_ci_is_hard_under_any_name(self):
        for name in NAMES:
            wf = f"on: pull_request\njobs:\n  gate:\n    runs-on: ubuntu-latest\n    steps:\n      - run: {name} main --fail-on hard\n"
            repo = Repo({".github/workflows/gate.yml": wf, "a.py": "x = 1\n"}, {".github/workflows/gate.yml": None})
            self.assertEqual(repo.run("--no-session", "--fail-on", "hard").returncode, 1, name)

    def test_reinstalling_replaces_hooks_written_under_the_old_name(self):
        repo = Repo({"a.py": "x = 1\n"}, {})
        old = f'"python3" "{repo.root}/.git/unasked/pinned/unasked-0.5.0-355d0dbdd1a1" --pinned-sha256 355d'
        entry = lambda flag: {"hooks": [{"type": "command", "command": f"{old} {flag}"}]}
        events = ("SessionStart", "PreToolUse", "Stop")
        write(repo.root, {
            ".claude/settings.local.json": json.dumps({"hooks": {e: [entry("--claude-hook")] for e in events}}),
            ".codex/hooks.json": json.dumps({"hooks": {e: [entry("--agent-hook codex")] for e in events}}),
            ".agents/hooks.json": json.dumps({"unasked": {"enabled": True, **{e: [entry("--agent-hook antigravity")] for e in events}}}),
            ".git/hooks/pre-commit": f"#!/bin/sh\nset -e\n{old} --staged --strict-approvals --fail-on hard\n",
            ".git/hooks/pre-push": f"#!/bin/sh\nset -e\n{old} --pre-push-hook\n"})
        p = repo.run("--install-hook", "all")
        self.assertEqual(p.returncode, 0, p.stderr)
        for path, times in ((".claude/settings.local.json", 3), (".codex/hooks.json", 3), (".agents/hooks.json", 3),
                            (".git/hooks/pre-commit", 1), (".git/hooks/pre-push", 1)):
            text = (Path(repo.root) / path).read_text(encoding="utf-8")
            self.assertNotIn("unasked-0.5.0", text, path)
            self.assertEqual(len(re.findall(r"/\.git/unasked/pinned/tookliberties-", text)), times, path)

    def test_setup_moves_the_skill_and_leaves_somebody_elses(self):
        marker = "<!-- unasked-managed-skill -->\n"
        with tempfile.TemporaryDirectory() as home:
            h, env = Path(home), {**GIT_ENV, "HOME": home}
            write(h, {".agents/skills/unasked/SKILL.md": marker, ".hermes/skills/unasked/SKILL.md": marker,
                      ".cursor/skills/unasked/SKILL.md": "# mine\n"})
            (h / ".claude/skills").mkdir(parents=True)
            os.symlink((h / ".agents/skills/unasked").resolve(), h / ".claude/skills/unasked")
            p = sh(home, TOOL, "--setup", env=env)
            self.assertEqual(p.returncode, 0, p.stderr)
            left = sorted(x.parent.relative_to(h).as_posix() for d in (".agents", ".claude", ".hermes", ".cursor")
                          for x in (h / d / "skills").glob("*/SKILL.md"))
            self.assertEqual(left, [".agents/skills/tookliberties", ".claude/skills/tookliberties", ".cursor/skills/unasked",
                                    ".hermes/skills/tookliberties"])
            self.assertFalse((h / ".claude/skills/unasked").is_symlink())
            self.assertIn("name: tookliberties\n", (h / ".claude/skills/tookliberties/SKILL.md").read_text(encoding="utf-8"))
            write(h, {".agents/skills/unasked/SKILL.md": marker})   # --uninstall-setup knows the old name too
            sh(home, TOOL, "--uninstall-setup", env=env)
            self.assertEqual([x.as_posix() for x in h.glob(".*/skills/*")], [(h / ".cursor/skills/unasked").as_posix()])


if __name__ == "__main__":
    unittest.main()
