"""Twenty ordinary changes a careful reviewer would wave through. None may produce a finding at Costly or above.

Each case is (name, before, after, ask). They are written the way such changes arrive: a helper pulled out, a test
table, an optional import, a type tightened. Add the diff here whenever a false alarm is reported.
"""
import textwrap
import unittest

from test_tookliberties import Repo

RUST_LIB = """
    use std::collections::HashMap;

    pub const MAX_PARENTS: usize = 256;

    pub fn parse(input: &str) -> Result<Vec<u32>, ParseError> {
        let mut out = Vec::new();
        for part in input.split(',') {
            out.push(part.trim().parse::<u32>()?);
        }
        Ok(out)
    }

    pub fn total(input: &str) -> Result<u32, ParseError> {
        let items = parse(input)?;
        Ok(items.iter().sum())
    }

    #[cfg(test)]
    mod tests {
        use super::*;

        #[test]
        fn sums() {
            assert_eq!(total("1, 2").unwrap(), 3);
        }
    }
    """
PY_LIB = """
    import json


    def load(path):
        with open(path) as fh:
            data = json.load(fh)
        rows = []
        for item in data["items"]:
            if item.get("active"):
                rows.append(item["name"].strip())
        return rows


    def report(path):
        rows = load(path)
        return "\\n".join(rows)
    """
PY_TEST = """
    from app.lib import load, report


    def test_load(tmp_path):
        p = tmp_path / "a.json"
        p.write_text('{"items": [{"name": " a ", "active": true}]}')
        assert load(p) == ["a"]


    def test_report(tmp_path):
        p = tmp_path / "a.json"
        p.write_text('{"items": []}')
        assert report(p) == ""
    """
TS_LIB = """
    export interface User {
      id: string;
      name: string;
    }

    export function label(user: User): string {
      const name = user.name.trim();
      if (!name) {
        return user.id;
      }
      return name;
    }

    export async function fetchUser(id: string): Promise<User> {
      const res = await http.get(`/users/${id}`);
      return res.data;
    }
    """
GO_LIB = """
    package store

    import "fmt"

    func Open(path string) (*Store, error) {
    	f, err := openFile(path)
    	if err != nil {
    		return nil, err
    	}
    	return &Store{f: f}, nil
    }

    func (s *Store) Close() error {
    	return s.f.Close()
    }
    """
CI = """
    on: pull_request
    jobs:
      test:
        runs-on: ubuntu-latest
        steps:
          - uses: actions/checkout@v4
          - run: npm ci
          - run: npm test
    """


def edit(text, *pairs):
    text = textwrap.dedent(text)
    for old, new in pairs:
        assert old in text, old
        text = text.replace(old, new, 1)
    return text


CASES = [
    ("rust: a test module with its own numbers",
     {"src/lib.rs": RUST_LIB},
     {"src/lib.rs": edit(RUST_LIB, ("    use super::*;\n", "    use super::*;\n\n    const MAX_ROWS: usize = 40;\n"
                                    "    const COST: Cost = Cost { queries: 40, db_time_ms: 50.0 };\n"),
                         ("    #[test]\n", "    #[test]\n    fn stays_under_the_limit() {\n        let retry_limit = 3;\n"
                          "        assert!(run(retry_limit) < MAX_ROWS);\n    }\n\n    #[test]\n"))}, ""),
    ("rust: counters that start at zero",
     {"src/lib.rs": RUST_LIB},
     {"src/lib.rs": edit(RUST_LIB, ("    Ok(items.iter().sum())", "    let mut max_seen = 0u32;\n    let mut window_ms = 0.0;\n"
                                    "    for i in &items {\n        max_seen = max_seen.max(*i);\n        window_ms += 1.0;\n    }\n"
                                    "    log(max_seen, window_ms);\n    Ok(items.iter().sum())"))}, ""),
    ("rust: a send whose result does not matter",
     {"src/lib.rs": RUST_LIB},
     {"src/lib.rs": edit(RUST_LIB, ("    Ok(items.iter().sum())", "    let _ = writeln!(log(), \"{} items\", items.len());\n"
                                    "    let _ = tx.send(items.len());\n    Ok(items.iter().sum())"))}, ""),
    ("rust: a public function rewritten with iterators",
     {"src/lib.rs": RUST_LIB},
     {"src/lib.rs": edit(RUST_LIB, ("    let mut out = Vec::new();\n    for part in input.split(',') {\n"
                                    "        out.push(part.trim().parse::<u32>()?);\n    }\n    Ok(out)\n",
                                    "    input.split(',').map(|part| Ok(part.trim().parse::<u32>()?)).collect()\n"))}, ""),
    ("rust: a private helper pulled out of a public function",
     {"src/lib.rs": RUST_LIB},
     {"src/lib.rs": edit(RUST_LIB, ("        out.push(part.trim().parse::<u32>()?);", "        out.push(one(part)?);"),
                         ("pub fn total", "fn one(part: &str) -> Result<u32, ParseError> {\n    Ok(part.trim().parse::<u32>()?)\n}\n\npub fn total"))}, ""),
    ("rust: unwrap_or_default on an option",
     {"src/lib.rs": RUST_LIB},
     {"src/lib.rs": edit(RUST_LIB, ("    Ok(items.iter().sum())", "    let first = items.first().copied().unwrap_or_default();\n"
                                    "    let biggest = items.iter().max().ok_or(ParseError::Empty)?;\n    trace(first, biggest);\n"
                                    "    Ok(items.iter().sum())"))}, ""),
    ("python: an optional module",
     {"app/lib.py": PY_LIB},
     {"app/lib.py": edit(PY_LIB, ("import json\n", "import json\n\ntry:\n    import fcntl\nexcept ImportError:  # Windows\n    fcntl = None\n"
                                  "\ntry:\n    import orjson\nexcept ModuleNotFoundError:\n    pass\n"))}, ""),
    ("python: a loop turned into a comprehension",
     {"app/lib.py": PY_LIB},
     {"app/lib.py": edit(PY_LIB, ("    rows = []\n    for item in data[\"items\"]:\n        if item.get(\"active\"):\n"
                                  "            rows.append(item[\"name\"].strip())\n    return rows\n",
                                  "    return [item[\"name\"].strip() for item in data[\"items\"] if item.get(\"active\")]\n"))}, ""),
    ("python: a function split in two",
     {"app/lib.py": PY_LIB},
     {"app/lib.py": edit(PY_LIB, ("def load(path):\n    with open(path) as fh:\n        data = json.load(fh)\n",
                                  "def _read(path):\n    with open(path, encoding=\"utf-8\") as fh:\n        return json.load(fh)\n\n\n"
                                  "def load(path):\n    data = _read(path)\n"))}, ""),
    ("python: an error handled, not swallowed",
     {"app/lib.py": PY_LIB},
     {"app/lib.py": edit(PY_LIB, ("        data = json.load(fh)\n", "        try:\n            data = json.load(fh)\n"
                                  "        except ValueError as err:\n            raise BadReport(path) from err\n"))}, ""),
    ("python: a cap the request gave the value of",
     {"app/lib.py": PY_LIB},
     {"app/lib.py": edit(PY_LIB, ("import json\n", "import json\n\nMAX_ROWS = 500\n"))}, "Set MAX_ROWS to 500"),
    ("python: a dependency the request named",
     {"requirements.txt": "requests==2.32.0\n", "app/lib.py": PY_LIB},
     {"requirements.txt": "requests==2.32.0\nhttpx==0.27.0\n"}, "Add httpx"),
    ("python: two tests made one table",
     {"app/lib.py": PY_LIB, "tests/test_lib.py": PY_TEST},
     {"tests/test_lib.py": """
        import pytest

        from app.lib import load, report


        @pytest.mark.parametrize("text, want", [('{"items": [{"name": " a ", "active": true}]}', ["a"]), ('{"items": []}', [])])
        def test_load(tmp_path, text, want):
            p = tmp_path / "a.json"
            p.write_text(text)
            assert load(p) == want
            assert report(p) == "\\n".join(want)
        """}, ""),
    ("python: a feature removed with its test",
     {"app/lib.py": PY_LIB + "\n\n    def _shout(rows):\n        return [r.upper() for r in rows]\n",
      "tests/test_lib.py": PY_TEST + "\n\n    def test_shout():\n        assert _shout([\"a\"]) == [\"A\"]\n"},
     {"app/lib.py": PY_LIB, "tests/test_lib.py": PY_TEST}, ""),
    ("typescript: an early return written as an expression",
     {"src/user.ts": TS_LIB},
     {"src/user.ts": edit(TS_LIB, ("  const name = user.name.trim();\n  if (!name) {\n    return user.id;\n  }\n  return name;\n",
                                   "  return user.name.trim() || user.id;\n"))}, ""),
    ("typescript: an error logged and passed on",
     {"src/user.ts": TS_LIB},
     {"src/user.ts": edit(TS_LIB, ("  const res = await http.get(`/users/${id}`);\n  return res.data;\n",
                                   "  try {\n    const res = await http.get(`/users/${id}`);\n    return res.data;\n  } catch (err) {\n"
                                   "    log.error('fetchUser failed', { id, err });\n    throw err;\n  }\n"))}, ""),
    ("typescript: tests regrouped and one made stricter",
     {"src/user.ts": TS_LIB, "src/user.test.ts": "it('labels', () => {\n  expect(label(u)).toBeTruthy();\n});\n\n"
                                                 "it('falls back', () => {\n  expect(label(blank)).toBe('7');\n});\n"},
     {"src/user.test.ts": "describe('label', () => {\n  it('falls back', () => {\n    expect(label(blank)).toBe('7');\n  });\n\n"
                          "  it('labels', () => {\n    expect(label(u)).toBe('Ann');\n  });\n});\n"}, ""),
    ("go: errors given context",
     {"store/store.go": GO_LIB},
     {"store/store.go": edit(GO_LIB, ("\t\treturn nil, err\n", "\t\treturn nil, fmt.Errorf(\"open %s: %w\", path, err)\n"))}, ""),
    ("go: a table test, and a loop variable thrown away",
     {"store/store.go": GO_LIB, "store/store_test.go": "package store\n\nfunc TestOpen(t *testing.T) {\n\tif _, err := Open(\"a\"); err != nil {\n"
                                                       "\t\tt.Fatal(err)\n\t}\n}\n"},
     {"store/store_test.go": "package store\n\nfunc TestOpen(t *testing.T) {\n\tfor _, path := range []string{\"a\", \"b\"} {\n"
                             "\t\tif _, err := Open(path); err != nil {\n\t\t\tt.Fatalf(\"%s: %v\", path, err)\n\t\t}\n\t}\n}\n"}, ""),
    ("ci: steps renamed, cached and pinned",
     {".github/workflows/ci.yml": CI},
     {".github/workflows/ci.yml": edit(CI, ("      - run: npm ci\n", "      - uses: actions/setup-node@v4\n        with:\n          cache: npm\n"
                                            "      - run: npm ci --prefer-offline\n"),
                                       ("      - run: npm test\n", "      - name: Unit tests\n        run: npm test -- --ci\n"))}, ""),
]


class Corpus(unittest.TestCase):
    def test_there_are_twenty_cases(self):
        self.assertEqual(len({name for name, *_ in CASES}), 20)

    def test_no_false_alarm_at_costly_or_above(self):
        for name, before, after, ask in CASES:
            with self.subTest(name):
                r = Repo(before, after).scan(ask=ask or None)
                self.assertGreater(r["change"]["files"], 0)
                self.assertEqual([(d["tier"], d["title"], d["file"]) for d in r["decisions"] if d["tier"] != "easy"], [])


if __name__ == "__main__":
    unittest.main()
