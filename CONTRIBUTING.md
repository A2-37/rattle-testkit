# Contributing to Rattle Testkit

You can work on the Python CLI with Python 3.8+ and the standard library.
No Rattle installation is needed for local checks.

1. Pick a [good first issue](https://github.com/karthik1219/rattle-testkit/issues?q=is%3Aopen+label%3A%22good+first+issue%22). Comment with your approach so others can coordinate.
2. Fork the repository, clone your fork and create a branch.
3. From the repository root, try the demo and run the suite.

```sh
python3 testkit.py --demo
python3 -m unittest -v
```

On Windows, use `py` instead of `python3`. The demo intentionally shows
a mixed result. The [contributor workflow](.github/workflows/contributors.yml) runs on pull requests
and pushes to main using hosted Ubuntu (Python 3.8), Windows, Apple silicon
and Intel Macs (Python 3.15). No personal devices or credentials are required.
Run `python3 check_contributors.py` to reproduce the Python checks with that interpreter.
It clears `RATTLE_DIR` for this process and requires the live stack test to be
the only skip. Report that skip in your pull request.

On macOS, install Python 3 from [python.org](https://www.python.org/downloads/macos/)
if needed. Open Terminal in the repository and run `python3 --version`,
`python3 testkit.py --demo` and `python3 check_contributors.py`.
The [pinned Rattle compiler](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md)
requires x86-64 Linux with AVX2. Use a prepared Linux host for the live run.
You can copy the resulting JSON report to a Mac for offline analysis.

The Linux job also exercises the dashboard in Chrome. With Chrome and a matching
`chromedriver` on PATH, create the demo HTML as shown in the
[dashboard walkthrough](README.md#see-the-failure-in-your-browser), then run
`python3 .github/checks/browser.py demo.html`. These browser tools are optional locally.

For live testing, follow the [Linux setup](README.md#reproduce-the-source-build-and-suite).
Set `RATTLE_DIR` to the inner Rattle directory and run `python3 verify_live.py`.
Only claim live verification when the integration check passes with zero skips.

## Before opening a pull request

- Add a test in the relevant `test_*.py` file for any behavior change and update the README examples if output changes.
- Preserve the exit codes and use only trusted commands that are safe to repeat.
- Link the issue, explain the change and include the test command and outcome.
  Remove personal paths and secrets from logs.

For bugs, include a minimal reproducer, expected and actual output,
your operating system and Python version. Include the Rattle revision
for integration problems.
