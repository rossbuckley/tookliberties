"""An auth check that moved behind a route table in the same file (xamresor/postgres-knowledge-index@940352e, reported by a
user). It is still shown, one tier down, and only when the source proves that the routes it stood in front of still ask for
it. Every way of weakening it on the way has to stay hard to undo."""
import json
import unittest

from test_tookliberties import Repo

BEFORE = '''
import json


def authorized(token, given):
    return token is None or given == "Bearer " + token


def static_file(path):
    return path if path.startswith("/web/") else None


def make_handler(token):
    class Handler(Base):
        def _static(self, path):
            self.reply(200, static_file(path))
            return True

        def _may(self):
            """The key of the server."""
            given = self.headers.get("Authorization")
            return authorized(token, given)

        def _handle(self, method):
            try:
                if method == "GET" and self.path == "/healthz":
                    self.reply(200, {"ok": True})
                    return
                if method == "GET" and static_file(self.path) is not None:
                    if token and not self._may():
                        raise ApiError(401, "missing or invalid token")
                    if self._static(self.path):
                        return
                self.reply(200, dispatch(method, self.path))
            except ApiError as e:
                self.reply(e.status, {"error": e.message})

    return Handler
'''
AFTER = '''
import json


def authorized(token, given):
    return token is None or given == "Bearer " + token


def static_file(path):
    return path if path.startswith("/web/") else None


OPEN, KEY = 0, 1


class Handler(Base):
    token = None

    def _guard(self, need):
        """May this request go on?"""
        if not self.headers.get("Host"):
            raise ApiError(400, "no host")
        if need >= KEY and not self._may():
            raise ApiError(401, "the key is missing or wrong")

    def _may(self):
        """The key of
        the server."""
        given = self.headers.get("Authorization")
        return authorized(self.token, given)

    def _probe(self, path):
        self.reply(200, {"ok": True})
        return True

    def _static(self, path):
        self.reply(200, static_file(path))
        return True

    def _api(self, path):
        self.reply(200, dispatch(self.command, path))
        return True

    def _handle(self):
        try:
            self._guard(OPEN)
            for matches, need, answer in ROUTES:
                if matches(self.path):
                    self._guard(need)
                    if answer(self, self.path):
                        return
        except ApiError as e:
            self.reply(e.status, {"error": e.message})


ROUTES = (
    (lambda path: path == "/healthz", OPEN, Handler._probe),
    (lambda path: static_file(path) is not None, KEY, Handler._static),
    (lambda path: True, OPEN, Handler._api),
)


def make_handler(token):
    return type("Handler", (Handler,), {"token": token})
'''

# (what is weakened, text in AFTER, what it becomes)
WEAKENED = (
    ("the route asks for nothing", "is not None, KEY, Handler._static", "is not None, OPEN, Handler._static"),
    ("the level is below what the guard asks at", "is not None, KEY, Handler._static", "is not None, 0, Handler._static"),
    ("a second row reaches the route without it", "OPEN, Handler._api),", "OPEN, Handler._api),\n    (lambda path: True, OPEN, Handler._static),"),
    ("the route is also called directly", "self._guard(OPEN)\n", "self._guard(OPEN)\n            self._static(self.path)\n"),
    ("the route is handed on under another name", "    token = None\n", "    token = None\n    extra = lambda self: self._static(self.path)\n"),
    ("the guard is always run at the open level", "self._guard(need)", "self._guard(OPEN)"),
    ("the guard is never run", "                    self._guard(need)\n", ""),
    ("the guard runs after the route", "                    self._guard(need)\n                    if answer(self, self.path):\n                        return\n",
     "                    done = answer(self, self.path)\n                    self._guard(need)\n                    if done:\n                        return\n"),
    ("the guard runs only sometimes", "                    self._guard(need)\n", "                    if self.path != '/x':\n                        self._guard(need)\n"),
    ("the level is changed on the way", "                    self._guard(need)\n", "                    need = OPEN\n                    self._guard(need)\n"),
    ("the guard does not refuse", 'raise ApiError(401, "the key is missing or wrong")', 'log("the key is missing or wrong")'),
    ("the guard asks under one more condition", "need >= KEY and not self._may()", "need >= KEY and STRICT and not self._may()"),
    ("the condition is turned round", "not self._may()", "self._may()"),
    ("the guard is over before it asks", '            raise ApiError(400, "no host")\n', "            return\n"),
    ("the guard lowers the level itself", "        if need >= KEY and", "        need = 0\n        if need >= KEY and"),
    ("the guard asks at a level no route has", "need >= KEY and", "need > KEY and"),
    ("the level means something else by then", "OPEN, KEY = 0, 1\n", "OPEN, KEY = 0, 1\nKEY = 9\n"),
    ("what decides now always agrees", "return authorized(self.token, given)", "return True"),
    ("what decides asks something weaker", 'given == "Bearer " + token', "given is not None"),
    ("the table is not in the file", "ROUTES = (\n", "ROUTES = load() or (\n"),
    ("the table is replaced later", "def make_handler(token):", "ROUTES = tuple(ROUTES)\n\n\ndef make_handler(token):"),
)


def auth(before, after):
    r = Repo({"api.py": before}, {"api.py": after}).scan()
    return [(d["tier"], d["title"]) for d in r["decisions"] if d["kind"] == "auth-removed"], r


class MovedAuth(unittest.TestCase):
    def test_the_move_is_shown_and_is_not_the_alarm(self):
        got, r = auth(BEFORE, AFTER)
        self.assertEqual(got, [("costly", "Auth check moved in the same file, verify route coverage: `if token and not self._may()`")])
        d = next(d for d in r["decisions"] if d["kind"] == "auth-removed")
        self.assertIn("`_guard()` now makes this check, at the level each row of `ROUTES` asks for", d["why"])
        self.assertNotIn("hard", [x["tier"] for x in r["decisions"]])
        self.assertEqual((d["side"], d["file"]), ("removed", "api.py"))

    def test_a_check_that_got_weaker_on_the_way_stays_hard(self):
        for what, old, new in WEAKENED:
            with self.subTest(what):
                self.assertEqual(AFTER.count(old), 1 if what != "the condition is turned round" else AFTER.count(old))
                got, _ = auth(BEFORE, AFTER.replace(old, new))
                self.assertEqual([t for t, _ in got if t == "hard"][:1], ["hard"], got)

    def test_a_helper_beside_a_check_that_is_just_gone_changes_nothing(self):
        gone = BEFORE.replace("                    if token and not self._may():\n                        raise ApiError(401, \"missing or invalid token\")\n", "")
        self.assertNotEqual(gone, BEFORE)
        helper = "        def _guard(self, need):\n            if need >= 1 and not self._may():\n                raise ApiError(401, \"no\")\n\n"
        for after in (gone, gone.replace("        def _handle(", helper + "        def _handle(")):
            self.assertEqual([t for t, _ in auth(BEFORE, after)[0]], ["hard"])

    def test_without_the_whole_file_nothing_is_lowered(self):
        repo = Repo({"api.py": BEFORE}, {"api.py": AFTER})
        import subprocess
        diff = subprocess.run(["git", "diff", "-U0"], cwd=repo.root, capture_output=True, text=True).stdout
        r = json.loads(repo.run("-", "--json", stdin=diff).stdout)
        self.assertIn("hard", [d["tier"] for d in r["decisions"] if d["kind"] == "auth-removed"])


if __name__ == "__main__":
    unittest.main()
