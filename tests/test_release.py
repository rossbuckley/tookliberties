"""The release job in .github/workflows/tests.yml. Its scripts are run here, with a stand-in `gh`: the real ones only run
once a tag is pushed, which is too late to find out."""
import hashlib
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from test_pr_receipt import script
from test_tookliberties import GIT_ENV, TOOL, sh

ROOT = Path(TOOL).parent
WORKFLOW = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
VERSION = re.search(r'(?m)^VERSION = "(.+)"$', Path(TOOL).read_text(encoding="utf-8")).group(1)

GH = '''import os, pathlib, shutil, sys
args = sys.argv[1:]
store = pathlib.Path(os.environ["STORE"])
if args[:2] == ["release", "create"]:
    store.mkdir()
    for name in args[3:6]:
        shutil.copy(name, store / name)
    (store / "args").write_text("\\n".join(args))
else:
    out = pathlib.Path(args[args.index("--dir") + 1])
    out.mkdir(parents=True)
    for name in ("tookliberties", "unasked", "SHA256SUMS"):
        shutil.copy(store / name, out / name)
    if os.environ.get("TAMPER"):
        (out / "tookliberties").write_text("other")
'''


class Release(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.repo = self.dir / "repo"
        (self.repo / "docs").mkdir(parents=True)
        shutil.copy(TOOL, self.repo / "tookliberties")
        os.symlink("tookliberties", self.repo / "unasked")
        shutil.copy(ROOT / f"docs/RELEASE-{VERSION}.md", self.repo / "docs")
        (self.dir / "gh.py").write_text(GH, encoding="utf-8")
        bin_ = self.dir / "bin"
        bin_.mkdir()
        for name, extra in (("gh", f' "{self.dir / "gh.py"}"'), ("python3", "")):
            (bin_ / name).write_text(f'#!/bin/sh\nexec "{sys.executable}"{extra} "$@"\n', encoding="utf-8")
            (bin_ / name).chmod(0o755)

    def step(self, name, tag, **env):
        env = {**GIT_ENV, "PATH": f"{self.dir / 'bin'}:{os.environ['PATH']}", "GITHUB_REF_NAME": tag, "STORE": str(self.dir / "store"),
               "RUNNER_TEMP": str(self.dir / "tmp"), "GH_TOKEN": "t", **env}
        return sh(self.repo, "bash", "-e", "-c", script(WORKFLOW, name), env=env)   # how the runner starts a `run:`

    def test_the_tag_has_to_match_the_file(self):
        self.assertEqual(self.step("Verify the tag", f"v{VERSION}").returncode, 0)
        for tag in ("v0.0.1", f"v{VERSION}.1", f"v{VERSION}-rc1", "v", f"vv{VERSION}", "v$(touch pwned)"):
            p = self.step("Verify the tag", tag)
            self.assertEqual(p.returncode, 1, tag)
            self.assertIn("::error::", p.stdout)
        self.assertFalse((self.repo / "pwned").exists())

    def test_a_file_that_does_not_run_or_has_no_notes_is_not_released(self):
        (self.repo / f"docs/RELEASE-{VERSION}.md").unlink()
        self.assertEqual(self.step("Verify the tag", f"v{VERSION}").returncode, 1)
        (self.repo / "tookliberties").write_text("syntax error", encoding="utf-8")
        self.assertNotEqual(self.step("Verify the tag", f"v{VERSION}").returncode, 0)

    def test_publish_uploads_the_file_and_its_checksum(self):
        p = self.step("Publish", f"v{VERSION}")
        self.assertEqual(p.returncode, 0, p.stderr)
        store = self.dir / "store"
        digest = hashlib.sha256(Path(TOOL).read_bytes()).hexdigest()
        self.assertEqual((store / "SHA256SUMS").read_text(), f"{digest}  tookliberties\n{digest}  unasked\n")
        self.assertEqual((store / "unasked").read_bytes(), Path(TOOL).read_bytes())   # what older install commands download
        args = (store / "args").read_text().split("\n")
        self.assertEqual(args[:6], ["release", "create", f"v{VERSION}", "tookliberties", "unasked", "SHA256SUMS"])
        self.assertIn("--verify-tag", args)
        self.assertEqual(args[args.index("--notes-file") + 1], f"docs/RELEASE-{VERSION}.md")

    def test_a_download_that_differs_fails(self):
        self.assertNotEqual(self.step("Publish", f"v{VERSION}", TAMPER="1").returncode, 0)

    def test_it_runs_for_tags_only_and_after_the_tests(self):
        job = WORKFLOW[WORKFLOW.index("\n  release:\n"):]
        self.assertIn("if: startsWith(github.ref, 'refs/tags/v') && github.repository == 'rossbuckley/tookliberties'", job)
        self.assertIn("\n    needs: test\n", job)
        self.assertIn("    tags: ['v*']\n", WORKFLOW)
        self.assertEqual(WORKFLOW.count("contents: write"), 1)
        self.assertNotIn("${{", script(WORKFLOW, "Verify the tag") + script(WORKFLOW, "Publish"))
        self.assertNotRegex(WORKFLOW, r"rossbuckley1990|\b\d+\.\d+\.\d+'")

    def test_the_readme_installs_this_version(self):
        links = re.findall(r"releases/download/v([^/]+)/(\w+)", (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertEqual(links, [(VERSION, "tookliberties"), (VERSION, "SHA256SUMS")])


if __name__ == "__main__":
    unittest.main()
