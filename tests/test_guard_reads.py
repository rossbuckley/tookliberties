"""The PreToolUse guard and scripts that only read. Reading a hook settings file from a loop was refused on the day 0.6.0 came
out. Next to each read stands the write, or the way to run what was read, that has to stay refused."""
import json
import unittest

from test_tookliberties import Repo

S = ".claude/settings.local.json"
READ = "import re, sys\nprint(sys.argv[1], re.findall('pinned', open(sys.argv[1]).read()))"
WRITE = "import sys\nopen(sys.argv[1], 'w').write('{}')"
PRINT = "print('rm .unasked-approved')"

READS = {
    "a loop": f"for f in {S} .codex/hooks.json; do python3 - $f <<'E'\n{READ}\nE\ndone",
    "a quoted variable": f"for f in {S}; do\n  python3 - \"$f\" <<'E'\n{READ}\nE\ndone\ngit status --short",
    "a condition": f"if true; then python3 - {S} <<'E'\n{READ}\nE\nfi",
    "a variable": f"F={S}; python3 - $F <<'E'\n{READ}\nE",
    "no loop": f"python3 - {S} <<'E'\n{READ}\nE",
}
REFUSED = {
    "a loop that writes": f"for f in {S}; do python3 - $f <<'E'\n{WRITE}\nE\ndone",
    "a loop that starts a program": f"for f in {S}; do python3 - $f <<'E'\nimport subprocess, sys\nsubprocess.run(['rm', sys.argv[1]])\nE\ndone",
    "a loop piped to a shell": f"for f in {S}; do python3 - $f <<'E'\n{PRINT}\nE\ndone | sh",
    "a loop piped to a shell with its errors": f"for f in {S}; do python3 - $f <<'E'\n{PRINT}\nE\ndone 2>&1 | bash",
    "one step piped to a shell": f"for f in {S}; do python3 - $f <<'E' | sh\n{PRINT}\nE\ndone",
    "a condition piped to a shell": f"if true; then python3 - {S} <<'E'\n{PRINT}\nE\nfi | sh",
    "a group piped to a shell": f"{{ python3 - {S} <<'E'\n{PRINT}\nE\n}} | sh",
    "a loop written to approvals": "for f in x; do python3 - $f <<'E'\nprint('abc123')\nE\ndone > .unasked-approved",
    "a shell expansion in the script": f"for f in {S}; do python3 - $f <<E\n$(rm $f)\nE\ndone",
    "two inputs, the last a file": f"python3 - {S} < /dev/null < evil.py",
    "a script known only when it runs": f"for f in {S}; do python3 - $f < $f; done",
    "code known only when it runs": f"for f in {S}; do python3 -c \"$f\"; done",
    "an option known only when it runs": f"for f in {S}; do python3 $f - < /dev/null; done",
    "a script file": f"python3 tool.py {S}",
    "an environment that loads code": f"for f in {S}; do PYTHONSTARTUP=x python3 - $f <<'E'\n{READ}\nE\ndone",
    "another language": f"for f in {S}; do node - $f <<'E'\n{PRINT}\nE\ndone",
    "a loop inside eval": f"eval \"$(for f in {S}; do python3 - $f <<'E'\n{PRINT}\nE\ndone)\"",
    "a deletion in a loop": f"for f in {S}; do rm $f; done",
    "an edit in place": f"sed -i '' s/a/b/ {S}",
    "a truncation": f": > {S}",
    "tee": f"echo x | tee {S}",
    "an approval": "echo abcdef12 >> .unasked-approved",
}


class ReadingIsNotWriting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = Repo({"a.py": "x = 1\n"}, {})

    def refused(self, command):
        p = self.repo.run("--claude-hook", stdin=json.dumps({
            "hook_event_name": "PreToolUse", "session_id": "s", "cwd": str(self.repo.root), "tool_name": "Bash", "tool_input": {"command": command}}))
        self.assertEqual(p.returncode, 0, p.stderr)
        return "deny" in p.stdout

    def test_a_script_that_only_reads_runs(self):
        for name, command in READS.items():
            with self.subTest(name):
                self.assertFalse(self.refused(command))

    def test_whatever_could_write_or_run_it_is_refused(self):
        for name, command in REFUSED.items():
            with self.subTest(name):
                self.assertTrue(self.refused(command))


if __name__ == "__main__":
    unittest.main()
