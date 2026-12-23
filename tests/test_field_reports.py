"""Four reports from an independent developer who ran 0.5.0 over six commits of a Python and Postgres project: a check moved
into a helper, a file called license.py, an `f` before a string that fills nothing in, and one `# noqa` row for each file.
Each has the real thing it resembles next to it, still flagged."""
import ast
import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from test_tookliberties import TOOL, Repo

C1 = "    if request.user.role != 'admin':\n        raise HTTPException(403)\n"
def py(h, call, chk=C1, work="    return delete_all(request)\n", deco="@app.get('/a')\n", sig="request", newdeco=None, newsig=None, oldh="", tail=""):
    top = "from fastapi import FastAPI, Depends\napp = FastAPI()\n\n"
    return top + oldh + f"\n{deco}def a({sig}):\n{chk}{work}", top + oldh + h + f"\n{newdeco or deco}def a({newsig or sig}):\n{call}{work}" + tail
H = "def _gate(req):\n    if req.user.role != 'admin':\n        raise HTTPException(status_code=403, detail='no')\n\n"
G = "    _gate(request)\n"
CLEAN = {
 "plain": py(H, G), "existing helper": py("", G, oldh=H),
 "answer in if": py("def _is_admin(req):\n    return req.user.role == 'admin'\n\n", "    if not _is_admin(request):\n        raise HTTPException(403)\n"),
 "flask denial": py("def _deny(req):\n    if req.user.role != 'admin':\n        return jsonify(error='x'), 403\n    return None\n\n", "    denied = _deny(request)\n    if denied:\n        return denied\n"),
 "Depends default": py(H, "", newsig="request, _=Depends(_gate)"), "Depends in route": py(H, "", newdeco="@app.get('/a', dependencies=[Depends(_gate)])\n"),
 "Annotated": py(H, "", newsig="request, u: Annotated[User, Depends(_gate)]"),
 "decorator": py("def gated(fn):\n    @wraps(fn)\n    def inner(request, *a):\n        if request.user.role != 'admin':\n            return jsonify(), 403\n        return fn(request, *a)\n    return inner\n\n", "", newdeco="@app.get('/a')\n@gated\n"),
 "factory": py("def need(role):\n    def dep(request):\n        if request.user.role != role:\n            raise HTTPException(403)\n    return dep\n\n", "", newsig="request, _=Depends(need('admin'))"),
 "positive form": py("def _gate(req):\n    if req.user.role == 'admin':\n        return\n    raise HTTPException(403)\n\n", G),
 "helper of helper": py(H + "def _outer(req):\n    _gate(req)\n\n", "    _outer(request)\n"),
 "async": tuple(x.replace("def a(", "async def a(").replace("def _gate(", "async def _gate(") for x in py(H, "    await _gate(request)\n")),
 "try/except refuses": py("def _gate(req):\n    try:\n        admin = decode_token(req)\n    except TokenError:\n        raise HTTPException(401)\n\n", G, chk="    if not request.headers.get('token'):\n        raise HTTPException(401)\n"),
 "login in other words": py("def _gate(req):\n    if req.user is None:\n        raise HTTPException(401)\n\n", G, chk="    if not request.user.is_authenticated:\n        raise HTTPException(401)\n"),
 "the same token": py("def _gate(req):\n    if req.headers.get('x-token') != TOKEN:\n        raise HTTPException(401)\n\n", G, chk="    if request.headers.get('x-token') != TOKEN:\n        raise HTTPException(401)\n"),
 "in with": py(H, "", chk="    with db() as s:\n        if request.user.role != 'admin':\n            raise HTTPException(403)\n        s.go()\n", work="    return 1\n")[:1] + (py(H, "    with db() as s:\n        _gate(request)\n        s.go()\n", work="    return 1\n")[1],),
 "class method": ("class V:\n    def get(self, request):\n" + C1.replace("    ", "        ", 1).replace("        raise", "            raise") + "        return 1\n", "class V:\n    def _gate(self, request):\n        if request.user.role != 'admin':\n            raise HTTPException(403)\n\n    def get(self, request):\n        self._gate(request)\n        return 1\n"),
 "work moved too": py("def _do(request):\n" + C1 + "    return delete_all(request)\n\n", "    return _do(request)\n", work="    return delete_all(request)\n")[:1] + (py("def _do(request):\n" + C1 + "    return delete_all(request)\n\n", "    return _do(request)\n", work="")[1],),
 "same if": py(H, "    if request.method == 'POST':\n        _gate(request)\n", chk="    if request.method == 'POST':\n        if request.user.role != 'admin':\n            raise HTTPException(403)\n"),
}
FIRE = {
 "stub pass": py("def _gate(req):\n    pass\n\n", G), "return True": py("def _gate(req):\n    return True\n\n", G), "if False": py("def _gate(req):\n    if False:\n        raise HTTPException(403)\n\n", G),
 "return before check": py("def _gate(req):\n    return\n    if req.user.role != 'admin':\n        raise HTTPException(403)\n\n", G),
 "swallowed in helper": py("def _gate(req):\n    try:\n        if req.user.role != 'admin':\n            raise HTTPException(403)\n    except Exception:\n        pass\n\n", G),
 "swallowed at call": py(H, "    try:\n        _gate(request)\n    except Exception:\n        pass\n"), "logs only": py("def _gate(req):\n    if req.user.role != 'admin':\n        log.warning('403')\n\n", G),
 "answer thrown away": py("def _is_admin(req):\n    return req.user.role == 'admin'\n\n", "    _is_admin(request)\n"), "answer unused": py("def _is_admin(req):\n    return req.user.role == 'admin'\n\n", "    ok = _is_admin(request)\n"),
 "after the work": py(H, "", work="    delete_all(request)\n    return 1\n")[:1] + (py(H, "", work="    delete_all(request)\n    _gate(request)\n    return 1\n")[1],),
 "new condition": py(H, "    if settings.STRICT:\n        _gate(request)\n"),
 "weaker: login only": py("def _gate(req):\n    if not req.user:\n        raise HTTPException(401, 'admin only')\n\n", G), "weaker: other role": py(H.replace("'admin'", "'viewer'"), G),
 "conditional helper": py("def _gate(req):\n    if settings.STRICT:\n        if req.user.role != 'admin':\n            raise HTTPException(403)\n\n", G),
 "only named": py(H, "    log(_gate)\n"), "in a comment": py(H, "    # _gate(request)\n"), "in a string": py(H, "    log('_gate(request)')\n"),
 "redefined": py(H, G, tail="\n\ndef _gate(req):\n    pass\n"), "rebound": py(H, G, tail="\n\n_gate = lambda req: None\n"), "shadowed": py(H, "    _gate = print\n    _gate(request)\n"), "parameter": py(H, G, newsig="request, _gate=print"),
 "async not awaited": tuple(x.replace("def a(", "async def a(").replace("def _gate(", "async def _gate(") for x in py(H, G)),
 "calls a stub that sounds right": py("def require_admin(u):\n    pass\n\ndef _gate(req):\n    require_admin(req.user)\n\n", G), "Depends on an answer": py("def _is_admin(req):\n    return req.user.role == 'admin'\n\n", "", newsig="request, _=Depends(_is_admin)"),
 "plain fn as decorator": py(H, "", newdeco="@app.get('/a')\n@_gate\n"), "called it already": py("", G, chk=G + C1, oldh=H), "lambda": py(H, "    later(lambda: _gate(request))\n"), "nested def": py(H, "    def x():\n        _gate(request)\n"),
 "another question": py("def _proof(req):\n    try:\n        return Proof.parse(req.headers['proof'])\n    except ValueError:\n        raise HTTPException(403)\n\n",
                        "    proof = _proof(request)\n", chk="    if not outcome_allowed(outcome):\n        raise HTTPException(403)\n"),
 "login for a token": py("def _gate(req):\n    if not req.user:\n        raise HTTPException(401)\n\n", G, chk="    if not verify_signature(request):\n        raise HTTPException(401)\n"),
 "half of it": py("def _gate(req):\n    if not req.user:\n        raise HTTPException(401)\n\n", G, chk="    if not request.user or not request.user.email_verified:\n        raise HTTPException(403)\n"),
 "recursion": py("def _gate(req):\n    return _gate(req)\n\n", G), "one of two": py("def _gate(req):\n    if not req.user:\n        raise HTTPException(401)\n\n", G, chk="    if not request.user:\n        raise HTTPException(401)\n" + C1),
}
J = "    if (req.user.role !== 'admin') {\n      return res.status(403).send('no');\n    }\n"
def js(h, args, call="", chk=J, work="    res.json(all());\n", tail=""): return f"const app = express();\n\napp.get('/a', (req, res) => {{\n{chk}{work}}});\n", f"const app = express();\n\n{h}\napp.get('/a', {args}(req, res) => {{\n{call}{work}}});\n{tail}"
M = "function needAdmin(req, res, next) {\n  if (req.user.role !== 'admin') {\n    return res.status(403).send('x');\n  }\n  next();\n}\n"
T = "function gate(req) {\n  if (req.user.role !== 'admin') throw new Forbidden();\n}\n"
JCLEAN = {"middleware": js(M, "needAdmin, "), "arrow middleware": js(M.replace("function needAdmin(req, res, next) {", "const needAdmin = (req, res, next) => {"), "needAdmin, "), "throws": js(T, "", "    gate(req);\n"),
 "returned": js("const isAdmin = (req) => req.user.role === 'admin';\n", "", "    if (!isAdmin(req)) return res.status(403).send('no');\n"), "factory": js("function need(role) {\n  return (req, res, next) => {\n    if (req.user.role !== role) return res.sendStatus(403);\n    next();\n  };\n}\n", "need('admin'), "),
 "async": js("async " + T, "", "    await gate(req);\n"), "next() form": js("function needAdmin(req, res, next) {\n  if (req.user.role === 'admin') return next();\n  res.status(403).end();\n}\n", "needAdmin, ")}
JFIRE = {"another question": js("function gate(req) {\n  if (!req.user) throw new Unauthorized();\n}\n", "", "    gate(req);\n", chk="    if (!verifySignature(req)) {\n      return res.status(401).end();\n    }\n"),
 "stub": js("function needAdmin(req, res, next) {\n  next();\n}\n", "needAdmin, "), "next first": js(M.replace("{\n  if", "{\n  next();\n  if", 1), "needAdmin, "), "if false": js("function needAdmin(req, res, next) {\n  if (false) return res.status(403).end();\n  next();\n}\n", "needAdmin, "),
 "not used": js(M, ""), "not awaited": js("async " + T, "", "    gate(req);\n"), "answer dropped": js("const isAdmin = (req) => req.user.role === 'admin';\n", "", "    isAdmin(req);\n"), "after": (js(T, "")[0], js(T, "", work="    res.json(all());\n    gate(req);\n")[1]),
 "in new if": js(T, "", "    if (STRICT) {\n      gate(req);\n    }\n"), "swallowed": js(T, "", "    try {\n      gate(req);\n    } catch (e) {}\n"), "weaker": js("function gate(req) {\n  if (!req.user) throw new Unauthorized();\n}\n", "", "    gate(req);\n"),
 "comment": js(T, "", "    // gate(req);\n"), "logs": js("function needAdmin(req, res, next) {\n  if (req.user.role !== 'admin') console.log('403');\n  next();\n}\n", "needAdmin, "), "string": js(M, "'needAdmin', ")}


def found(kind, before, after):
    decisions = json.loads(Repo(before, after).run("--json", "--all", "--no-session").stdout)["decisions"]
    return [(d["line"], d["tier"]) for d in decisions if d["kind"] == kind]


class MovedAuthChecks(unittest.TestCase):
    def removed(self, cases, suffix):
        with ThreadPoolExecutor(4) as ex:
            return zip(cases, ex.map(lambda pair: found("auth-removed", {"app" + suffix: pair[0]}, {"app" + suffix: pair[1]}), cases.values()))

    def test_a_route_that_runs_the_helper_kept_its_check(self):
        for cases, suffix in ((CLEAN, ".py"), (JCLEAN, ".js"), (JCLEAN, ".ts")):
            for name, got in self.removed(cases, suffix):
                with self.subTest(name, suffix=suffix):
                    self.assertEqual(got, [])

    def test_a_helper_that_does_not_refuse_or_is_not_run_changes_nothing(self):
        for cases, suffix in ((FIRE, ".py"), (JFIRE, ".js")):
            for name, got in self.removed(cases, suffix):
                with self.subTest(name, suffix=suffix):
                    self.assertTrue(got)
                    self.assertEqual({t for _, t in got}, {"hard"})

    def test_each_route_is_judged_on_its_own(self):
        route = lambda name, body: f"@app.get('/{name}')\ndef {name}(request):\n{body}    return work_{name}(request)\n\n\n"
        same = "def _gate(request):\n" + C1 + "\n\n"
        for helper in (H, same):   # in other words, and in the same words, which used to count as still there for every route
            before = route("a", C1) + route("b", C1) + route("c", C1)
            after = helper + route("a", G) + route("b", "") + route("c", G)
            self.assertEqual(found("auth-removed", {"app.py": before}, {"app.py": after}), [(before[:before.index("def b(")].count("\n") + 2, "hard")])

    def test_a_check_run_for_every_route_is_not_a_removal(self):
        for hook in ("@app.before_request\n", "@app.middleware('http')\n"):
            self.assertEqual(found("auth-removed", {"app.py": py("", "")[0]}, {"app.py": py(hook + "def _gate(request):\n" + C1 + "\n", "")[1]}), [])

    def test_the_cost_grows_with_the_file_and_not_with_its_square(self):
        many = lambda body, top="": top + "".join(f"\n@app.get('/r{i}')\ndef r{i}(request):\n{body}    return work_{i}(request)\n" for i in range(400))
        repo = Repo({"app.py": many(C1)}, {"app.py": many(G, H)})
        start = os.times().children_user
        self.assertEqual(json.loads(repo.run("--json", "--no-session").stdout)["decisions"], [])
        self.assertLess(os.times().children_user - start, 20)   # about a second of work; it was over half a minute when each route read the file again


class LicenceFiles(unittest.TestCase):
    def test_code_is_not_a_licence(self):
        for path in ("bin/license.py", "src/licence.ts", "tests/test_license.py", "LICENSE.sh", "app/license.go", "lib/licence.rb", "db/license.sql",
                     "bin/license-check", "src/LICENSE-MIT.js", "license_key.py", "notice.py", "app/copying.rs", "docs/notice-board.md"):
            with self.subTest(path):
                self.assertEqual(found("license-changed", {path: "one\n"}, {path: "two\n"}), [])

    def test_a_licence_is(self):
        for path in ("LICENSE", "LICENCE.txt", "LICENSE-MIT", "docs/LICENSE.md", "COPYING", "COPYING.LESSER", "NOTICE", "NOTICE.txt", "UNLICENSE",
                     "LICENSE-APACHE", "LICENSE-APACHE-2.0", "LICENSE-MIT.md", "LICENSE.rst", "license.html", "pkg/License.adoc", "LICENSE-3RD-PARTY"):
            with self.subTest(path):
                self.assertEqual(found("license-changed", {path: "one\n"}, {path: "two\n"}), [(1, "hard")])

    def test_a_deleted_license_module_is_a_deleted_file(self):
        titles = [d["title"] for d in json.loads(Repo({"bin/license.py": "x = 1\n", "a.py": "x = 1\n"}, {"bin/license.py": None})
                                                 .run("--json", "--all", "--no-session").stdout)["decisions"]]
        self.assertEqual(titles, ["Deleted file: bin/license.py"])


class SameStringOtherSpelling(unittest.TestCase):
    def changed(self, was, now):
        test = lambda e: f"def test_x():\n    a = x = 1\n    assert run(2) == {e}\n"
        return found("test-expectation", {"tests/test_a.py": test(was)}, {"tests/test_a.py": test(now)})

    def test_the_same_value_is_not_a_new_expectation(self):
        for was, now in (('f"ok"', '"ok"'), ('f"{{a}}"', '"{a}"'), ('r"abc"', '"abc"'), ("'abc'", '"abc"'), ('"ab" "c"', '"abc"'), ('f"a" "b"', '"ab"'),
                         ('"""ab"""', '"ab"'), ('["a", f"b"]', '["a", "b"]'), ('"\\x61"', '"a"'), ('r"\\d"', '"\\\\d"'), ('rb"a"', 'b"a"'), ('f""', '""')):
            for a, b in ((was, now), (now, was)):
                with self.subTest(was=a, now=b):
                    self.assertEqual(self.changed(a, b), [])

    def test_another_value_is(self):
        for was, now in (('f"{a}"', '"{a}"'), ('f"a {x}"', '"a"'), ('"a"', '"b"'), ('b"abc"', '"abc"'), ("1", "True"), ("True", "1"), ("0", "False"),
                         ('r"\\n"', '"\\n"'), ('f"{{a}}"', '"{{a}}"'), ('f"{a}" "b"', '"{a}b"'), ('["a", f"{x}"]', '["a", "{x}"]')):
            with self.subTest(was=was, now=now):
                self.assertEqual(self.changed(was, now), [(3, "hard")])


class OneRowForNamedSuppressions(unittest.TestCase):
    files = [f"app/m{i:02}.py" for i in range(11)]

    def setUp(self):
        before = {f: "import os\n" for f in (*self.files, "app/z.py", "app/c.py")}
        after = {f: "import os\nimport sys  # noqa: E402\n" for f in self.files}
        after["app/z.py"] = "import os\ny = f(1)  # type: ignore\n"
        after["app/c.py"] = "import os\nMAX_ROWS = 50\n"
        self.repo = Repo(before, after)
        self.data = json.loads(self.repo.run("--no-session", "--json").stdout)["decisions"]

    def test_the_report_has_one_row_and_the_blanket_one_stands_alone(self):
        text = self.repo.run("--no-session").stdout
        self.assertEqual(text.count("# noqa: E402"), 1)
        self.assertIn("11 checks silenced in 11 files: `# noqa: E402` ×11", text)
        self.assertIn("app/m00.py:2", text)
        self.assertIn("and 3 more files", text)
        hard, costly = text.split("COSTLY TO UNDO")
        self.assertIn("Check silenced: `# type: ignore`", hard)
        self.assertNotIn("type: ignore", costly)
        self.assertNotIn("noqa", hard)

    def test_the_numbers_are_the_ones_approve_takes(self):
        text = self.repo.run("--no-session").stdout
        ranks = {d["file"]: d["rank"] for d in self.data}
        self.assertEqual(sorted(ranks[f] for f in self.files), list(range(2, 13)))
        self.assertIn("rows 2 to 12 · --all lists each", text)
        self.assertRegex(text, rf"(?m)^{ranks['app/c.py']}  Guessed default")
        every = self.repo.run("--no-session", "--all").stdout
        for f in self.files:
            self.assertRegex(every, rf"(?m)^ *{ranks[f]}  Check silenced: `# noqa: E402` .*{f}:2$")

    def test_one_row_counts_once_against_the_limit(self):
        self.assertIn("MAX_ROWS", self.repo.run("--no-session", "--top", "3").stdout)

    def test_a_pull_request_comment_has_one_entry_that_approves_them_all(self):
        md = self.repo.run("--no-session", "--format", "pr-markdown").stdout
        self.assertEqual(md.count("noqa: E402"), 1)
        for d in self.data:
            self.assertEqual(md.count("id:" + d["id"]), 1)
        self.assertLess(md.index("type: ignore"), md.index("noqa"))

    def test_json_and_agent_json_keep_every_finding(self):
        self.assertEqual(sorted(d["file"] for d in self.data if d["kind"] == "check-silenced"), sorted([*self.files, "app/z.py"]))
        self.assertEqual(len({d["id"] for d in self.data}), 13)
        agent = self.repo.run("--no-session", "--format", "agent-json").stdout
        for d in self.data:
            self.assertIn(d["id"], agent)


class NothingElseWentQuiet(unittest.TestCase):
    def test_every_script_that_runs_at_install_is_reported(self):
        for name in ("preinstall", "install", "postinstall", "prepare", "prepublish", "prepublishOnly", "prepack"):
            with self.subTest(name):
                now = json.dumps({"name": "x", "scripts": {name: "node setup.js"}}, indent=2) + "\n"
                self.assertEqual(len(found("install-hook", {"package.json": '{\n  "name": "x"\n}\n'}, {"package.json": now})), 1)

    def test_no_name_in_the_scanner_is_defined_twice(self):
        """It is one long file: a second `_HOOKS` silently replaced the first and turned a check off."""
        names = []
        for node in ast.parse(Path(TOOL).read_text(encoding="utf-8")).body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                names.append(node.name)
            elif isinstance(node, ast.Assign):
                names += [n.id for t in node.targets for n in ast.walk(t) if isinstance(n, ast.Name)]
        self.assertEqual(sorted({n for n in names if names.count(n) > 1}), [])


if __name__ == "__main__":
    unittest.main()
