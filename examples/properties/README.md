# Which defects do the examples miss?

A page holds ten rows. How many pages does row 201 need? A test for 21 rows exercises the same rounding rule, but it will miss a special case for 201. Try a model-based property over generated inputs, then measure how much it adds to a small suite.

## Predict the differences offline

The [lab](../../property_lab.py) uses three independent Python models to generate expected results. Each generated Rattle test checks that the implementation agrees with its model **for every input in that batch**. A failing assertion ends that case.

| Implementation | Examples | Property over bytes | Independent mutations |
| --- | --- | --- | --- |
| [Orders](../projects/orders/src/lib.rt) | 0, 6, 13 | Accept exactly the members of 1 through 12 | Allow zero, exclude twelve, change AND to OR |
| [Fares](../projects/fares/src/lib.rt) | 3, 12, 40 | Charge 5 from age 18, 2 from age 6, otherwise 0 | Extend free or youth pricing by one year, charge youths 5 |
| [Pages](../projects/pages/src/lib.rt) | 0, 20, 21 | Divide rows plus nine by ten using Python integer division | Drop rounding, invert the divisibility check, round 201 down |

The model uses wider integers for pagination so 255 rows still yield 26 pages. The generated test compares Rattle values to a table of byte-sized answers. Inspect the generator without compiling anything.

```bash
python3 -c 'from property_lab import generate; print(generate(42, 32))'
python3 -m unittest test_property_lab
```

## Run the experiment

Use a trusted [prepared disposable module](../projects/README.md#prepare-a-disposable-workspace) outside Git. From the Testkit root, give each run a fresh output name. The existing compiler builds test packages only. The original projects stay untouched.

```bash
python3 property_lab.py --workspace "$RATTLE_DIR" --seed 43 --size 32 --output "$LAB/sample43"
python3 property_lab.py --workspace "$RATTLE_DIR" --seed 42 --size 32 --output "$LAB/sample42"
python3 property_lab.py --workspace "$RATTLE_DIR" --size 256 --output "$LAB/all-bytes"
```

The first 12 values cover boundaries. The rest are sampled without replacement using a local Python random generator. Size ranges from 12 to 256. The default is 32 with seed 42. Save `mutation.json` with the source and Python versions to confirm the exact input order on replay. Changing the seed changes the sampled tail. With 256 inputs only the order varies.

Each fresh `property_*` folder holds inspectable Rattle source, a Bazel build and a case manifest. The lab stages controls plus nine single-edit variants side by side and runs the 24 cases three times without cached test results. Each pair of suites checks the same implementations. Every mutant has its own test so an assertion in one cannot mask the next. Never edit the generated tests to improve the score.

## Interpret the evidence

On Linux under WSL with Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56` we observed the following.

| Inputs | Examples killed | Properties killed | Survived properties |
| --- | --- | --- | --- |
| Seed 43, size 32 | 5/9 | 8/9 | `pages_special` |
| Seed 42, size 32 | 5/9 | 9/9 | None |
| All 256 bytes | 5/9 | 9/9 | None |

Look for 201 in the input lists. At 201 rows the correct answer is 21 and the mutant returns 20. Turn that observation into a permanent regression test. For orders add twelve. For fares add ages six and eighteen.

- A **kill** means the corresponding mutant case failed in all three attempts while all six controls passed. A survivor passed all three attempts. Inspect `sample/dashboard.html` and `sample/candidate.json` to check individual cases. Their target failures and JUnit failures are intentional.
- The lab exits 0 when the measurement is complete, including when mutants survive. Only use `mutation.json` as a completed score. The lab exits 2 for invalid setup, incomplete evidence, failed controls, ignored cases, timeouts or inconsistent attempts. Keep diagnostic material local.
- The denominator is nine hand-written changes per suite. This measures sensitivity to those specific defects. Even exhaustive byte coverage cannot rule out an incorrect model, prove a contract or predict sensitivity to arbitrary defects. There is no automatic shrinking or isolation of the first failing value inside a batch.
