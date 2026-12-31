# Support

Thanks for using rattle-testkit. This guide explains where to look for help and what details make a report easier to act on.

## Before opening an issue

- Read the [README](README.md) for setup and usage guidance.
- Check [CONTRIBUTING.md](CONTRIBUTING.md) if your question is about contributing.
- Search [existing issues](https://github.com/karthik1219/rattle-testkit/issues) to see whether the problem has already been reported.
- For report problems, try a small example with invented data. For `compare_reports.py`, use two reports from real commands. Demo reports are rejected.

## Opening an issue

Use the [reproducible bug form](https://github.com/karthik1219/rattle-testkit/issues/new?template=bug-report.yml) for consistent failures or the [intermittent failure form](https://github.com/karthik1219/rattle-testkit/issues/new?template=intermittent-failure.yml) for mixed results. Include the following details.

- Your operating system and Python version, from `python3 --version` or `py --version` on Windows.
- The rattle-testkit version or commit you are using.
- A redacted version of the command you ran, for example whether you used `testkit.py`, `compare_reports.py`, or `verify_live.py`.
- A small sample report or input that shows the problem, with private data removed.
- What you expected to happen and what happened instead.
- Clear steps that reproduce the problem, plus relevant error messages or test output.

## Protect private data

Remove credentials, tokens, private URLs, local paths, account identifiers and personal data from commands, reports, logs and screenshots before posting. If you accidentally publish a credential, revoke or rotate it immediately.

## Security reports

Do not report security vulnerabilities in a public issue. Contact the maintainers privately before sharing sensitive details.
