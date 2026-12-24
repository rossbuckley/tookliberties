"""What the person asked, taken from the agent's own session with no --ask: from the first hook to the last, for each agent."""
import json
import tempfile
import unittest
from pathlib import Path

from test_tookliberties import GIT_ENV, Repo, write

WAS = {"src/total.py": "def total(n):\n    return n + 5\n", "tests/test_total.py": "def test_total():\n    assert total(100) == 105\n",
       "src/net.py": "TIMEOUT_SECONDS = 10\n"}
NOW = {"src/total.py": "def total(n):\n    return n - 5\n", "tests/test_total.py": "def test_total():\n    assert total(100) == 95\n"}
RULE = "Tidy the total helper. Do not change the tests."
PASTE = lambda text: f'<pasted_content id="p1">\n{text}\n</pasted_content id="p1">'


class Session:
    """One agent session in a repository, with the transcript that agent really writes."""

    def __init__(self, agent, messages):
        self.agent, self.repo = agent, Repo(WAS, {})
        self.temp = tempfile.TemporaryDirectory()
        home = Path(self.temp.name).resolve()
        root = str(Path(self.repo.root).resolve())
        when = lambda n: f"2026-12-20T10:00:{n:02d}Z"
        if agent == "claude":
            self.path = home / "projects" / "p" / "s1.jsonl"
            rows = [{"type": "user", "timestamp": when(n), "cwd": root, "message": {"role": "user", "content": m}} for n, m in enumerate(messages)]
            key = "CLAUDE_CONFIG_DIR"
        elif agent == "codex":
            self.path = home / "sessions" / "2026" / "12" / "20" / "s1.jsonl"
            rows = [{"type": "session_meta", "payload": {"cwd": root, "source": "cli"}}] + [
                {"type": "event_msg", "timestamp": when(n), "payload": {"type": "user_message", "message": m}} for n, m in enumerate(messages)]
            key = "CODEX_HOME"
        else:
            self.path = home / "c1" / ".system_generated" / "logs" / "transcript.jsonl"
            rows = [{"type": "USER_INPUT", "source": "USER_EXPLICIT", "created_at": when(n), "workspace": root,
                     "content": f"<USER_REQUEST>{m}</USER_REQUEST><ADDITIONAL_METADATA>x</ADDITIONAL_METADATA>"} for n, m in enumerate(messages)]
            key = "ANTIGRAVITY_BRAIN_DIR"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        self.env = {**GIT_ENV, key: str(home)}

    def hook(self, event):
        if self.agent == "antigravity":
            body = {"conversationId": "c1", "workspacePaths": [self.repo.root], "transcriptPath": str(self.path)}
            body.update({"Stop": {"terminationReason": "NO_TOOL_CALL"}}.get(event, {}))
        else:
            body = {"session_id": "s1", "cwd": self.repo.root, "hook_event_name": event, "transcript_path": str(self.path)}
        p = self.repo.run("--agent-hook", self.agent, env=self.env, stdin=json.dumps(body))
        assert p.returncode == 0, p.stderr
        return p.stdout

    def stop_after(self, files):
        self.hook("SessionStart")
        write(self.repo.root, files)
        out = self.hook("Stop")
        return json.loads(out).get("reason", "") if out.strip() else ""


class EndToEnd(unittest.TestCase):
    AGENTS = ("claude", "codex", "antigravity")

    def test_a_typed_rule_is_held_against_the_change(self):
        for agent in self.AGENTS:
            with self.subTest(agent=agent):
                self.assertIn("The request says “Do not change the tests”", Session(agent, [RULE]).stop_after(NOW))

    def test_so_is_a_value_the_request_names(self):
        for agent in self.AGENTS:
            with self.subTest(agent=agent):
                said = Session(agent, ["Set TIMEOUT_SECONDS to 30."]).stop_after({"src/net.py": "TIMEOUT_SECONDS = 60\n"})
                self.assertIn("this change sets `TIMEOUT_SECONDS` to 60", said)

    def test_a_message_that_is_only_a_paste_can_contradict(self):
        for agent in self.AGENTS:
            with self.subTest(agent=agent):
                said = Session(agent, [PASTE(RULE)]).stop_after(NOW)
                self.assertIn("A message you pasted says “Do not change the tests”", said)

    def test_and_it_clears_nothing(self):
        for agent in self.AGENTS:
            for text, want in (("Set MAX_ROWS to 50.", False), (PASTE("Set MAX_ROWS to 50."), True)):
                with self.subTest(agent=agent, text=text):
                    said = Session(agent, [text]).stop_after({"src/net.py": "TIMEOUT_SECONDS = 10\nMAX_ROWS = 50\n"})
                    self.assertEqual("MAX_ROWS" in said, want, said)

    def test_a_session_with_no_request_does_not_borrow_another_ones(self):
        s = Session("claude", ["<command-name>/clear</command-name>"])
        other = Path(s.env["CLAUDE_CONFIG_DIR"]) / "projects" / "".join(
            c if c.isascii() and c.isalnum() else "-" for c in str(Path(s.repo.root).resolve())) / "old.jsonl"
        other.parent.mkdir(parents=True)
        other.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": "Set MAX_ROWS to 50."}}) + "\n", encoding="utf-8")
        self.assertIn("MAX_ROWS", s.stop_after({"src/net.py": "TIMEOUT_SECONDS = 10\nMAX_ROWS = 50\n"}))

    def test_a_pasted_report_is_not_a_rule(self):
        for text in ("The old job did not change the tests, and it does not touch src/total.py either.",
                     "- [ ] do not change the tests or the docs", "Reviewers said the author should have left the tests alone."):
            with self.subTest(text=text):
                self.assertNotIn("you pasted says", Session("claude", [PASTE(text)]).stop_after(NOW))


class ByHand(unittest.TestCase):
    def test_the_command_reads_the_session_too(self):
        repo = Repo(WAS, NOW)
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home) / "projects" / "".join(c if c.isascii() and c.isalnum() else "-" for c in str(Path(repo.root).resolve()))
            folder.mkdir(parents=True)
            (folder / "s.jsonl").write_text(json.dumps({"type": "user", "message": {"role": "user", "content": PASTE(RULE)}}) + "\n", encoding="utf-8")
            env = {**GIT_ENV, "CLAUDE_CONFIG_DIR": home}
            r = repo.scan(env=env)
            text = repo.run("--no-color", env=env).stdout
        self.assertEqual((r["ask"]["text"], r["ask"]["source"]), ("", "your 1 pasted message in the latest Claude Code session here"))
        self.assertTrue([d for d in r["decisions"] if d.get("contradicts")])
        self.assertIn("a paste can contradict a finding, and never clears one", text)


if __name__ == "__main__":
    unittest.main()
