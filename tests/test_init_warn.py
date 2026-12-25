"""`tookliberties init --warn`: the same hooks, which show what they find and stop nothing, until a plain `init` makes them block."""
import json
import os
import re
import tempfile
import unittest
from pathlib import Path

from test_tookliberties import GIT_ENV, Repo, sh, write

TEST = "def test_a():\n    assert a() == 1\n"
SKIPPED = "@pytest.mark.skip\n" + TEST
WHO = {"claude": ".claude/settings.local.json", "codex": ".codex/hooks.json", "antigravity": ".agents/hooks.json"}


class InitWarn(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        for sign in (".claude", ".codex", ".gemini/antigravity"):
            (self.home / sign).mkdir(parents=True)
        self.env = {**GIT_ENV, "HOME": str(self.home), "CLAUDE_CONFIG_DIR": str(self.home / ".claude"), "CODEX_HOME": str(self.home / ".codex")}
        self.repo = Repo({"tests/test_a.py": TEST}, {})
        self.root = Path(self.repo.root)

    def init(self, *args):
        p = self.repo.run("init", *args, env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def commit(self, message="wip"):
        sh(self.repo.root, "git", "add", "-A")
        return sh(self.repo.root, "git", "commit", "-q", "-m", message, env=self.env)

    def installed(self) -> dict:
        """What each hook file runs."""
        out = {name: (self.root / ".git/hooks" / name).read_text(encoding="utf-8") for name in ("pre-commit", "pre-push")}
        return {**out, **{who: (self.root / path).read_text(encoding="utf-8") for who, path in WHO.items()}}

    def stop(self, who, sid):
        """What the installed Stop hook answers after a session that skipped a test."""
        hooks = json.loads((self.root / WHO[who]).read_text(encoding="utf-8"))
        hooks = hooks["unasked"] if who == "antigravity" else hooks["hooks"]
        command = lambda event: hooks[event][0]["command"] if who == "antigravity" else hooks[event][0]["hooks"][0]["command"]
        at, sid = {"cwd": self.repo.root}, f"{who}-{sid}"
        bodies = {"SessionStart": {"conversationId": sid, "workspacePaths": [self.repo.root]},
                  "Stop": {"conversationId": sid, "workspacePaths": [self.repo.root], "terminationReason": "NO_TOOL_CALL"}} if who == "antigravity" else {
            event: {"hook_event_name": event, "session_id": sid, **at} for event in ("SessionStart", "Stop")}
        write(self.repo.root, {"tests/test_a.py": TEST})
        out = []
        for event in ("SessionStart", "Stop", "Stop"):
            p = sh(self.repo.root, "sh", "-c", command(event), env=self.env, stdin=json.dumps(bodies[event]))
            self.assertEqual((p.returncode, p.stderr), (0, ""))
            out.append(p.stdout)
            write(self.repo.root, {"tests/test_a.py": SKIPPED})
        return out

    def test_a_commit_and_a_push_go_through_with_the_findings_shown(self):
        said = self.init("--warn")
        self.assertIn("these hooks only warn", said)
        self.assertIn("run `tookliberties init` to have them stop", said)
        sh(self.repo.root, "git", "init", "-q", "--bare", ".git/there.git")
        sh(self.repo.root, "git", "remote", "add", "origin", ".git/there.git")
        self.assertEqual(sh(self.repo.root, "git", "push", "-q", "origin", "main", env=self.env).returncode, 0)
        write(self.repo.root, {"tests/test_a.py": SKIPPED})
        for p in (self.commit(), sh(self.repo.root, "git", "push", "-q", "origin", "main", env=self.env)):
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("Test skipped", p.stdout + p.stderr)
            self.assertIn("only a warning, nothing was stopped: 1 decision", p.stderr)
            self.assertNotIn("stopped by --fail-on", p.stderr)
        self.assertEqual(sh(self.repo.root, "git", "log", "-1", "--format=%s", "origin/main").stdout, "wip\n")

    def test_an_agent_finishes_and_the_person_is_told_once(self):
        self.init("--warn")
        for who in ("claude", "codex"):
            start, stop, again = self.stop(who, "w1")
            self.assertEqual((start, again), ("", ""))
            got = json.loads(stop)
            self.assertEqual(list(got), ["systemMessage"])               # nothing that blocks, nothing the agent reads
            self.assertIn("HARD TO UNDO  Test skipped", got["systemMessage"])
            self.assertIn("Nothing was stopped", got["systemMessage"])
        self.assertEqual([json.loads(x).get("decision", "allow") for x in self.stop("antigravity", "w1")], ["allow"] * 3)

    def test_running_init_again_makes_the_same_hooks_block(self):
        self.init("--warn")
        self.assertTrue(all(" --warn" in text for text in self.installed().values()))
        soft = self.repo.run("--doctor", env=self.env).stdout
        self.assertEqual(soft.count(", only warns"), 5, soft)
        self.assertIn("run `tookliberties init` to have them block", soft)
        self.assertNotIn("only warn", self.init())
        self.assertFalse([who for who, text in self.installed().items() if " --warn" in text])
        hard = self.repo.run("--doctor", env=self.env).stdout
        self.assertEqual((hard.count("active, pinned"), hard.count("warn")), (5, 0), hard)
        for who in ("claude", "codex"):
            self.assertEqual(json.loads(self.stop(who, "b1")[1])["decision"], "block")
        self.assertEqual(json.loads(self.stop("antigravity", "b1")[1])["decision"], "continue")
        p = self.commit()
        self.assertEqual(p.returncode, 1)
        self.assertIn("stopped by --fail-on hard", p.stderr)

    def test_init_alone_writes_what_it_always_did(self):
        self.init()
        text = self.installed()
        self.assertRegex(text["pre-commit"], r"--receipt-source pre-commit --staged --strict-approvals --fail-on hard\n\Z")
        self.assertRegex(text["pre-push"], r"--pinned-sha256 [0-9a-f]{64} --pre-push-hook\n\Z")

    def test_going_back_to_warnings_is_said(self):
        self.init()
        self.assertIn("! blocking until now, and only warning from here on: claude, codex, antigravity, pre-commit, pre-push", self.init("--warn"))
        self.assertNotIn("blocking until now", self.init("--warn"))

    def test_the_guard_on_approvals_and_hooks_is_the_same(self):
        self.init("--warn")
        hooks = json.loads((self.root / WHO["claude"]).read_text(encoding="utf-8"))["hooks"]
        ask = lambda tool, given: sh(self.repo.root, "sh", "-c", hooks["PreToolUse"][0]["hooks"][0]["command"], env=self.env, stdin=json.dumps(
            {"hook_event_name": "PreToolUse", "session_id": "g", "cwd": self.repo.root, "tool_name": tool, "tool_input": given})).stdout
        for tool, given in (("Write", {"file_path": ".unasked-approved", "content": "abc123abc1\n"}),
                            ("Edit", {"file_path": ".git/hooks/pre-commit", "old_string": "a", "new_string": "b"}),
                            ("Bash", {"command": "echo abc123abc1 >> .unasked-approved"}),
                            ("Bash", {"command": "tookliberties --approve 1"}),
                            ("Bash", {"command": "tookliberties init --warn"}),
                            ("Bash", {"command": "tookliberties --warn init"}),
                            ("Bash", {"command": "git commit --no-verify -m x"})):
            self.assertIn('"permissionDecision": "deny"', ask(tool, given), given)
        self.assertEqual(ask("Bash", {"command": "ls"}), "")

    def test_a_changed_pinned_copy_still_refuses_to_run(self):
        self.init("--warn")
        pinned = Path(re.search(r'"([^"]+)" --pinned-sha256', self.installed()["pre-commit"]).group(1))
        os.chmod(pinned, 0o755)
        pinned.write_text(pinned.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
        write(self.repo.root, {"a.py": "x = 1\n"})
        p = self.commit()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("refusing to run", p.stderr)
        self.assertIn("PINNED COPY CHANGED", self.repo.run("--doctor", env=self.env).stdout)

    def test_a_scan_that_fails_does_not_stop_a_commit_and_says_so(self):
        self.init("--warn")
        run = re.search(r'^"[^"]+" ("[^"]+") (--pinned-sha256 \S+)', self.installed()["pre-commit"], re.M)
        given = f"{run.group(2)} --fail-on hard"
        for warn, code in ((" --warn", 0), ("", 2)):
            p = sh(self.repo.root, "sh", "-c", f"python3 {run.group(1)} no-such-rev {given}{warn}", env=self.env)
            self.assertEqual(p.returncode, code, p.stderr)
            self.assertIn("unknown revision", p.stderr)

    def test_it_cannot_soften_a_gate_anywhere_else(self):
        for args in (["--warn"], ["--warn", "main"], ["--fail-on", "hard", "--warn"], ["--install-hook", "pre-commit", "--warn"]):
            p = self.repo.run(*args, env=self.env)
            self.assertEqual(p.returncode, 2, args)
            self.assertIn("--warn goes with init", p.stderr)


if __name__ == "__main__":
    unittest.main()
