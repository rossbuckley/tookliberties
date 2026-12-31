# Contributing

Thanks for looking. tookliberties is one file, `tookliberties`, Python 3.9+ standard library only. Please keep it that way: no dependencies, no second module.

## Run the tests

```
python3 tests/run.py                          # all of them, on every core: a few minutes
python3 tests/run.py test_trust test_init     # some of them
```

Each test builds a throwaway git repo, makes a change and runs the real command. `python3 -m unittest discover -s tests` runs the same tests one after another, which takes over ten minutes.

## A false alarm, or a decision it missed

Open an issue with:

- `tookliberties --version`
- the smallest diff that shows it (`git diff | tookliberties -` reproduces most cases)
- what was asked, if `--ask` or a session was involved
- what you expected and what it printed

## Changing a detector

- Add a test that builds the case and runs the command, next to the tests for that kind of decision.
- Run the new or changed check over real commits before claiming it works, and say in the pull request how many it flagged and how many of those were right. The README's Limits section lists the numbers so far.
- When unsure, show the decision. A false alarm costs a glance; a decision wrongly hidden is what this tool exists to prevent.
- Scores and the reasons behind them live in the `KINDS` table at the top of the file.

## Security

A way to get a decision past tookliberties, or past the `PreToolUse` guard, is a security issue: report it privately as described in [SECURITY.md](SECURITY.md), not in a public issue.
