"""Run the suite on every core: `python3 tests/run.py`, or `python3 tests/run.py test_init test_action` for some files.

Each test builds its own throwaway repository, so they do not depend on each other. This hands them out in small groups
to separate `python -m unittest` processes. It runs exactly the tests that `python3 -m unittest discover -s tests` finds,
fails if a group ran fewer than it was given, and prints the output of every group that failed.
"""
import os
import re
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
GROUP = 6


def each(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from each(item)
        else:
            yield item


def run(ids):
    p = subprocess.run([sys.executable, "-m", "unittest", *ids], cwd=HERE, capture_output=True, text=True)
    ran = re.search(r"^Ran (\d+) tests?", p.stderr, re.M)
    skipped = re.search(r"skipped=(\d+)", p.stderr)
    ok = p.returncode == 0 and ran is not None and int(ran.group(1)) == len(ids)
    return ok, len(ids), int(skipped.group(1)) if skipped else 0, p.stdout + p.stderr


def main() -> int:
    began = time.time()
    names = [Path(a).stem for a in sys.argv[1:]] or [p.stem for p in sorted(HERE.glob("test_*.py"))]
    sys.path.insert(0, str(HERE))
    found = list(each(unittest.defaultTestLoader.loadTestsFromNames(names)))
    broken = [t for t in found if type(t).__name__ == "_FailedTest"]
    if broken or not found:
        print("could not load:", ", ".join(t.id() for t in broken) or "no tests found")
        return 1
    ids = [t.id() for t in found]
    # Dealt out rather than cut into runs: slow tests sit next to each other in a file.
    count = max(1, -(-len(ids) // GROUP))
    groups = [ids[i::count] for i in range(count)]
    with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
        results = list(pool.map(run, groups))
    failed = [out for ok, _, _, out in results if not ok]
    for out in failed:
        print(out)
    skipped = sum(r[2] for r in results)
    print(f"{len(ids)} tests in {time.time() - began:.0f}s" + (f", {skipped} skipped" if skipped else "")
          + (f", {len(failed)} of {count} groups FAILED" if failed else ", all passed"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
