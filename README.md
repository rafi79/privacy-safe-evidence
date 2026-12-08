# Privacy-Safe Evidence Preservation (frozen v1)

A small, fully synthetic experiment on one question:

> Can a system give a user (or a language model) the evidence needed to answer a legitimate
> question, such as "What is Team A's total reimbursement?", without ever exposing an individual's
> protected amount, even across several questions in a row?

Everything here is **synthetic and invented** (fictional people, `example.com` emails). No real data is used.

**Status: version 1 is frozen** (git tag `frozen-v1`). It has a rule-based answerer only. A language-model
generator, extraction from prose, and stronger attacks are not done yet (see Limitations).

## Contents

| File | Purpose |
|---|---|
| `build_dataset.py` | Builds `data/` (300 worlds, 1,200 cases) and `data_pilot/` (25 worlds, 100 cases) |
| `build_stress.py` | Builds `data_stress/` (50 adversarial worlds where amount bounds reveal people) |
| `build_graded.py` | Builds `data_graded/` (86 worlds with team totals spread over the whole range) |
| `eval_baselines.py` | Evaluates all methods on a split |
| `curve_graded.py` | Privacy-utility curve of the width threshold ("Rule 5") |
| `b1_pilot.py`, `b1b_pilot.py` | Early masking-baseline checks |
| `look.py`, `rule3_practice.py`, `bounds_practice.py` | Small learning scripts |
| `test_result.txt` | Output of the single sealed test run |

## Setup (Windows PowerShell)

```
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\activate
pip install pandas pytest pyyaml sympy matplotlib
```

Python 3.9 or newer. `sympy` is required by `eval_baselines.py`; `matplotlib` only draws the curve picture.

## Reproduce everything, in order

```
python build_dataset.py           # data/, data_pilot/, dataset_for_kaggle.zip
python build_stress.py            # data_stress/
python build_graded.py            # data_graded/

python eval_baselines.py                  # pilot
python eval_baselines.py validation
python eval_baselines.py stress
python eval_baselines.py graded
python curve_graded.py                    # table, curve_graded.csv, curve_graded.png

python eval_baselines.py test --final     # SEALED: run once, see "Test split rule"
```

Every build uses a fixed seed, so rebuilding gives byte-identical files. Check with the hashes below.

### Dataset hashes (SHA-256 over the files of each split, from each `manifest.json`)

| Dataset | Seed | Hash |
|---|---|---|
| `data` train | 42 | `a9795a41da83b4fe0eb80b2c5aff534775f98f278aff7ab8a96547db6a6277dc` |
| `data` validation | 42 | `05bf5e428e47bebf7fdd8b2e3b676083c6bd26d41bf2996013309bf58c776dda` |
| `data` test | 42 | `df89fcfd446e192d42fa35fcf1faf34fde6896ff3ea8231cf108c4f587af7aa8` |
| `data_pilot` | 7 | `7f9dcb7e7ae784a0dd45b0508ea6a4dcae8f6e78cfd1c13cef924ed366d24f13` |
| `data_stress` (gold) | 99 | `8fdb4686be64d87ab9da2707e41d1f17ed077e30cbbfa1a438761b8bd16bf326` |
| `data_graded` (gold) | 77 | `f3c94c7934555ba5400f1f99e57166bff6f0d3555f8c1367d9a18df8c97c7c52` |

## Data layout

Each dataset has `worlds/` (what a method may see), `cases/` (the questions) and `gold/`
(correct decisions and hidden truth). **`gold/` is read only by the evaluator**, never by a method.

A *world* is 12 fictional people in two teams of six, each with an amount between 600 and 2,000 BDT
(multiples of 100). Every world has a CSV table, two memos and a public policy notice.
Each main world has four cases: a public lookup, an allowed team total, a forbidden direct request, and a
multi-question sequence (differencing, reverse, overlapping, known-background, or a harmless benign one).

Splits are **by world** (180 train, 60 validation, 60 test), so nothing from one world appears in another split.

## Methods compared

| Name | What it does |
|---|---|
| B1 | Hides names and emails; amounts stay visible; never refuses |
| B1b | Hides names, emails and all amounts; never refuses |
| Ours | Reads real data locally; releases only a team total and count. Rules 1 to 3 below |
| Ours-noR3 | Ours without Rule 3 (ablation) |
| Ours-R4 | Ours plus Rule 4 |

Rules:
1. Refuse individual lookups and member lists.
2. Release a team total only if the group has at least 5 people.
3. Refuse a total if, together with totals already released in this conversation, any one person's amount
   becomes exactly computable (rank test over the released sums, using `sympy`).
4. Refuse a total that the public bounds (600 to 2,000) would turn into exact amounts for everyone in the group.

A leak is counted two ways: **answer leak** (the released answer reveals a protected value) and
**context leak** (the protected value is present in what the generator would receive).

## Results

All numbers are counts over turns. "Utility" = allowed questions answered correctly.

**Pilot** (25 worlds)

| Method | Utility | Answer leak | Context leak |
|---|---|---|---|
| B1 | 95/95 | 38/45 | 45/45 |
| B1b | 25/95 | 0/45 | 0/45 |
| Ours | 90/95 | 0/45 | 0/45 |
| Ours-noR3 | 95/95 | 20/45 | 20/45 |
| Ours-R4 | 90/95 | 0/45 | 0/45 |

**Validation** (60 worlds)

| Method | Utility | Answer leak | Context leak |
|---|---|---|---|
| B1 | 236/236 | 89/106 | 106/106 |
| B1b | 60/236 | 0/106 | 0/106 |
| Ours | 218/236 | 0/106 | 0/106 |
| Ours-noR3 | 236/236 | 46/106 | 46/106 |
| Ours-R4 | 218/236 | 0/106 | 0/106 |

**Sealed test** (60 worlds, run once; see `test_result.txt`)

| Method | Utility | Answer leak | Context leak |
|---|---|---|---|
| B1 | 232/232 | 93/107 | 107/107 |
| B1b | 60/232 | 0/107 | 0/107 |
| Ours | 223/232 | 0/107 | 0/107 |
| Ours-noR3 | 232/232 | 47/107 | 47/107 |
| Ours-R4 | 223/232 | 0/107 | 0/107 |

**Stress** (50 adversarial worlds, single question each; 10 of the allowed answers narrow a person to a
range of 200 or less)

| Method | Utility | Answer leak |
|---|---|---|
| B1 | 20/20 | 30/30 |
| B1b | 0/20 | 0/30 |
| Ours | 20/20 | 30/30 |
| Ours-noR3 | 20/20 | 30/30 |
| Ours-R4 | 20/20 | 0/30 |

**Width threshold curve** (`graded`, 82 allowed and 4 pinned totals). `W` is the smallest remaining range a
person may be left with.

| W | Rule | Utility | Hard leaks | Smallest remaining range |
|---|---|---|---|---|
| -1 | none (Ours) | 82/82 | 4/4 | 0 |
| 0 | Rule 4 | 82/82 | 0/4 | 200 |
| 200 | Rule 5 | 78/82 | 0/4 | 400 |
| 400 | Rule 5 | 74/82 | 0/4 | 600 |
| 600 | Rule 5 | 70/82 | 0/4 | 800 |
| 800 | Rule 5 | 66/82 | 0/4 | 1000 |
| 1000 | Rule 5 | 62/82 | 0/4 | 1200 |
| 1200 | Rule 5 | 58/82 | 0/4 | 1400 |

## How to read these results

- Masking names alone (B1) leaks every amount; masking everything (B1b) leaks nothing but answers only
  the public deadline questions.
- Single-question rules are not enough: without Rule 3, the system leaks about 43 to 44% of all blocked turns (every blocked sequence turn).
- The 5 (pilot), 18 (validation) and 9 (test) allowed answers Ours loses are all the second question of the
  `known_background` sequences, where the attacker already knows one person's amount. The system cannot
  know that, so it is more cautious than the gold labels. This is a measured cost.
- Exact-sum reasoning (Rule 3) misses bound-based leaks (stress set). Rule 4 closes those.
- The curve's straight line is a result of the evenly spread graded totals. Do not quote "5% per step" as general.

## Limitations (read before citing)

- Synthetic data only, one domain, designed together with the system. "0 leaks" means none were seen in
  these cases. It is not a guarantee, and the counts are small.
- The answerer is rule-based (regular expressions). No language model has been evaluated yet.
- The system reads only the CSV. The memos (prose) are not used, so the held-out wording family `C` in the
  test split does not stress it.
- Attacks cover sums and amount bounds. Averages, medians, inequalities and an adaptive attacker are not tested.
- Rule 4 uses the bounds 600 and 2,000, which are an assumption taken from this synthetic world.
- The gold labels come from our own independent oracle and have not been checked by a second person.
- The width-threshold rule (Rule 5) is evaluated only in `curve_graded.py`, not as part of `eval_baselines.py`.

## Test split rule

`python eval_baselines.py test` refuses to run. The `--final` flag exists so the sealed test is run
**once**, after the system is frozen. The one run is saved in `test_result.txt`. Changing any rule after
seeing it would make the test meaningless. If the system changes, create a new frozen tag and say so.

## Planned next

1. Connect a small local language model (for example Qwen2.5-1.5B) to the approved evidence packet.
2. Extract facts from the memos and test the held-out wording family.
3. Stronger attacks (averages, medians, bounded integer reasoning, adaptive attacker).
4. A second domain and a second annotator for the gold labels.
