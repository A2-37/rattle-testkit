# Keeping first contributions useful

Use the [public roadmap](../ROADMAP.md) to connect a suggestion to a user need. Start with the [open starter queue](https://github.com/karthik1219/rattle-testkit/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22). A useful first task has one observable outcome, a known starting file, a small example and a focused check.

## Triage an idea

1. Search existing issues and pull requests first. Link related work and explain any remaining difference.
2. Reproduce the observation with public inputs. Identify whether it came from a Python simulation, saved evidence or a live compiler. A setup problem needs a working control before it can establish a compiler regression.
3. Split broad requests into independently testable changes. Reserve `good first issue` for a scoped task with clear instructions. Use `help wanted` for work open to contributors, including larger tasks. Add `documentation` or `accessibility` where relevant.
4. Check for an active volunteer before starting duplicate work. If someone asks for help, point to the smallest reproducible example. Leave room for the contributor to solve the problem.
5. Review the change and ask for the focused result and contributor checks. Close the issue when its acceptance criteria are met. If the queue empties, turn the next reproducible gap into a small task.

## Starter issue outline

```markdown
## What needs checking?
Describe one behavior and who depends on it.

## Where to start
Link one file or example. State whether the compiler is needed.

## How to verify
Give the command, the healthy control and the exact observation to check.
Include the smallest expected change and anything outside scope.

## Join in
Comment with your approach and link the issue in your pull request.
Use only public inputs and sanitized observations.
```

Use the [contributor guide](../CONTRIBUTING.md) for the development workflow and [support guide](../SUPPORT.md) for reporting routes.
