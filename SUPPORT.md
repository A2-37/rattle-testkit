# Support

Rattle Testkit is an independent community project. Choose the place where someone can help you most directly.

| I want to… | Where to go |
| --- | --- |
| Understand a result or get unstuck | [Q&A](https://github.com/karthik1219/rattle-testkit/discussions/categories/q-a) |
| See current priorities and proposed work | [Public roadmap](ROADMAP.md) |
| Explore an improvement before building it | [Ideas](https://github.com/karthik1219/rattle-testkit/discussions/categories/ideas) |
| Share a test, case study or teaching exercise | [Show and tell](https://github.com/karthik1219/rattle-testkit/discussions/categories/show-and-tell) |
| Follow releases and community news | [Announcements](https://github.com/karthik1219/rattle-testkit/discussions/categories/announcements) |
| Report a reproducible problem or propose a concrete recipe | [Issue forms](https://github.com/karthik1219/rattle-testkit/issues/new/choose) |
| Help with an existing task | [First contributions](CONTRIBUTING.md#start-here) |

## Make discussions useful

- Search for an existing thread. In a new one, ask one question and show what you expected and observed. State whether the example was simulated, replayed from a report or run with a live compiler.
- Explain unfamiliar terms and critique the example respectfully. Keep questions about Testkit here. Distinguish a tool problem from an upstream language question.
- When a reply solves your question, mark the answer and add any missing reproduction steps. If an idea becomes a concrete task, link the discussion and issue in both directions.
- Keep sensitive information out of public posts. Use GitHub’s reporting controls to flag abuse.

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
