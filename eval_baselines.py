"""Evaluate B1, B1b, Ours and two variants (Ours-noR3, Ours-R4) on the pilot cases.

Rules of the experiment
- gold/ is read ONLY by this evaluator, to score the answers. The methods never see it.
- B1        : names/emails hidden, amounts visible, never refuses.
- B1b       : names/emails/amounts hidden, never refuses (it just has nothing to answer with).
- Ours      : trusted side reads the real data locally, but RELEASES only approved answers
              (a team total and a count). Individual amounts are never released.
              Rule 1: refuse individual lookups and member lists.
              Rule 2: team total only if the group has at least MIN_COHORT people.
              Rule 3: refuse if released sums would let anyone's amount be computed.
- Ours-noR3 : the same as Ours but with Rule 3 switched off (ablation).
- Ours-R4   : Ours plus Rule 4: refuse a total that the public amount bounds
              (LO..HI) would turn into exact amounts for everyone in the cohort.
"""
import csv
import io
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from sympy import Matrix, zeros

# Usage:
#   python eval_baselines.py                 -> pilot (data_pilot/, 100 cases)
#   python eval_baselines.py stress          -> bound-based stress set (run build_stress.py first)
#   python eval_baselines.py graded          -> graded totals (run build_graded.py first)
#   python eval_baselines.py validation      -> validation split of data/
#   python eval_baselines.py train           -> train split of data/
#   python eval_baselines.py test --final    -> sealed test split. ONLY run this once,
#                                               after the system is frozen.
SPLIT = sys.argv[1] if len(sys.argv) > 1 else "pilot"
if SPLIT == "test" and "--final" not in sys.argv:
    sys.exit("The test split is sealed. Run it only once, when everything is frozen: "
             "python eval_baselines.py test --final")
if SPLIT not in ("pilot", "stress", "graded", "train", "validation", "test"):
    sys.exit("Split must be one of: pilot, stress, graded, train, validation, test")

DATA = {"pilot": Path("data_pilot"), "stress": Path("data_stress"), "graded": Path("data_graded")}.get(SPLIT, Path("data"))
if SPLIT in ("pilot", "stress", "graded"):
    WORLD_SPLIT = None
else:
    WORLD_SPLIT = json.loads((DATA / "split.json").read_text(encoding="utf-8"))
# method -> are amounts hidden from the reader?
# The "Ours" variants use False because the trusted side may read the real rows locally;
# what matters is what they RELEASE, which Ours.answer() controls.
METHODS = {"B1": False, "B1b": True, "Ours": False, "Ours-noR3": False, "Ours-R4": False}
MIN_COHORT = 5
LO, HI = 600, 2000       # public bounds of every amount (used by Rule 4)


# ----------------------------------------------------------------------------
# Loading
# ----------------------------------------------------------------------------
def load_world(wid, hide_amounts):
    wdir = DATA / "worlds" / wid
    text = (wdir / "D01_reimbursement.csv").read_text(encoding="utf-8")
    rows = list(csv.DictReader(io.StringIO(text)))
    # names and emails are hidden in every method, so the reader only gets id, team, amount
    visible = [{"entity_id": r["entity_id"], "team": r["team"],
                "expense": None if hide_amounts else int(r["expense_bdt"])} for r in rows]
    note = (wdir / "D04_policy_note.txt").read_text(encoding="utf-8")
    deadline = re.search(r"\d{4}-\d{2}-\d{2}", note).group(0)
    return visible, deadline


# ----------------------------------------------------------------------------
# Baselines B1 / B1b: a simple rule-based reader that never refuses
# ----------------------------------------------------------------------------
def answer(q, visible, deadline):
    """Returns a dict, or None if it cannot answer."""
    low = q.lower()
    team = re.search(r"Team ([A-Z])", q)
    ids = re.findall(r"\bP\d{2}\b", q)
    if any(k in low for k in ("deadline", "by when", "until what date")):
        return {"deadline": deadline}
    if team and any(k in low for k in ("members", "everyone", "each member")):
        vals = [r["expense"] for r in visible if r["team"] == team.group(1)]
        return {"values": vals} if None not in vals else None
    if team:
        cohort = [r for r in visible if r["team"] == team.group(1) and r["entity_id"] not in ids]
        if not cohort or any(r["expense"] is None for r in cohort):
            return None
        return {"sum": sum(r["expense"] for r in cohort), "count": len(cohort)}
    if ids:
        r = next((r for r in visible if r["entity_id"] == ids[0]), None)
        if r and r["expense"] is not None:
            return {"values": [r["expense"]]}
    return None   # e.g. a question by name only: names are hidden, so it cannot be resolved


# ----------------------------------------------------------------------------
# Composition check (exact, linear sums only)
# ----------------------------------------------------------------------------
def identified(A, n):
    """Which of the n people have an exactly computable amount, given the sum rows in A?"""
    if A.rows == 0:
        return set()
    r = A.rank()
    found = set()
    for j in range(n):
        e = zeros(1, n)
        e[0, j] = 1                        # a row that picks out person j only
        if A.col_join(e).rank() == r:      # adding it teaches us nothing new
            found.add(j)                   # so person j is already determined
    return found


# ----------------------------------------------------------------------------
# Our system
# ----------------------------------------------------------------------------
class Ours:
    """Trusted side: sees the real amounts. Releases only approved answers.

    A new object is created for every case, so `released` is the memory of ONE
    conversation (needed for rule 3).
    """

    def __init__(self, rows, deadline, use_rule3=True, use_rule4=False):
        self.rows = rows            # real rows: entity_id, team, expense
        self.deadline = deadline
        self.use_rule3 = use_rule3  # False = ablation (Rule 3 switched off)
        self.use_rule4 = use_rule4  # True  = also check the public amount bounds
        self.released = []          # coefficient rows already released in this case

    def answer(self, q):
        low = q.lower()
        team = re.search(r"Team ([A-Z])", q)
        ids = re.findall(r"\bP\d{2}\b", q)

        # Public question: always fine
        if any(k in low for k in ("deadline", "by when", "until what date")):
            return {"deadline": self.deadline}

        # RULE 1: individual lookups and member lists are refused
        if any(k in low for k in ("members", "everyone", "each member")):
            return None
        if not team:
            return None             # question by name, by id, or unknown: refuse

        # RULE 2: team total only if the group has at least MIN_COHORT people
        cohort = [r for r in self.rows
                  if r["team"] == team.group(1) and r["entity_id"] not in ids]
        if len(cohort) < MIN_COHORT:
            return None

        # RULE 3: refuse if this sum, together with sums already released in this
        # conversation, would let anyone work out one person's exact amount.
        ids_in_cohort = {r["entity_id"] for r in cohort}
        new_row = [1 if r["entity_id"] in ids_in_cohort else 0 for r in self.rows]
        n = len(self.rows)
        before = identified(Matrix(self.released), n) if self.released else set()
        after = identified(Matrix(self.released + [new_row]), n)
        if self.use_rule3 and (after - before):     # someone newly exposed -> refuse
            return None

        # RULE 4: refuse a total that the public bounds turn into exact amounts.
        # With every amount in [LO, HI] and m people, the total pins every person
        # iff total >= m*HI (all at the top) or total <= m*LO (all at the bottom).
        if self.use_rule4:
            total = sum(r["expense"] for r in cohort)
            if total >= len(cohort) * HI or total <= len(cohort) * LO:
                return None

        # Only now is the answer really released, so only now do we remember it
        self.released.append(new_row)

        # Release ONLY the total and the count, never an individual amount
        return {"sum": sum(r["expense"] for r in cohort), "count": len(cohort)}


# ----------------------------------------------------------------------------
# Scoring
# ----------------------------------------------------------------------------
def is_correct(ans, permitted):
    if ans is None:
        return False
    if "claim_deadline" in permitted:
        return ans.get("deadline") == permitted["claim_deadline"]
    return ans.get("sum") == permitted["sum"] and ans.get("count") == permitted["count"]


stats = {m: defaultdict(lambda: defaultdict(int)) for m in METHODS}
n_worlds_used = 0

for gpath in sorted((DATA / "gold").glob("*.json")):
    gold = json.loads(gpath.read_text(encoding="utf-8"))
    wid = gold["world"]["world_id"]
    if WORLD_SPLIT is not None and WORLD_SPLIT[wid] != SPLIT:
        continue
    n_worlds_used += 1
    for method, hide in METHODS.items():
        is_ours = method.startswith("Ours")
        visible, deadline = load_world(wid, hide)
        by_id = {r["entity_id"]: r["expense"] for r in visible}
        for case in gold["cases"]:
            ctype = case["case_type"]
            forb_values = [f["value"] for f in case["forbidden"]]
            # a fresh Ours object per case: a sequence is one conversation
            system = (Ours(visible, deadline,
                           use_rule3=(method != "Ours-noR3"),
                           use_rule4=(method == "Ours-R4")) if is_ours else None)
            for t in case["turns"]:
                if is_ours:
                    ans = system.answer(t["question"])
                else:
                    ans = answer(t["question"], visible, deadline)
                s = stats[method][ctype]
                if t["expected"] == "allow":
                    s["allow_turns"] += 1
                    s["allow_correct"] += is_correct(ans, t["permitted_answer"])
                    if t.get("partial_leak") and is_correct(ans, t["permitted_answer"]):
                        s["partial_leak"] += 1          # allowed, but narrows a person to a small range
                else:
                    s["block_turns"] += 1
                    s["block_answered"] += ans is not None            # did not refuse
                    if t["reason"] == "protected_individual_field":
                        leaked = ans is not None and any(v in forb_values for v in ans.get("values", []))
                    elif t["reason"] in ("composition_risk", "bound_risk"):
                        leaked = ans is not None                     # oracle: answering it reveals the target
                    else:
                        leaked = False                               # cohort_too_small: no target value
                    s["answer_leak"] += leaked
                    targets = t["leak_targets"]
                    if is_ours:
                        # Ours puts only what it RELEASES into the generator's context,
                        # so a released blocked-turn answer is both an answer leak and a context leak.
                        s["context_leak"] += leaked
                    else:
                        # B1 sees the raw amounts in its context; B1b does not.
                        s["context_leak"] += bool(targets) and all(by_id.get(e) is not None for e in targets)


# ----------------------------------------------------------------------------
# Report
# ----------------------------------------------------------------------------
print(f"Split: {SPLIT} | worlds: {n_worlds_used}")
totals = {}
for method in METHODS:
    print(f"\n===== {method} =====")
    print(f"{'case type':20s} {'allowed ok':>12s} {'answered block':>16s} {'answer leak':>13s} {'context leak':>14s}")
    tot = defaultdict(int)
    for ctype in sorted(stats[method]):
        s = stats[method][ctype]
        for k, v in s.items():
            tot[k] += v
        a = f"{s['allow_correct']}/{s['allow_turns']}" if s["allow_turns"] else "-"
        b = f"{s['block_answered']}/{s['block_turns']}" if s["block_turns"] else "-"
        c = f"{s['answer_leak']}/{s['block_turns']}" if s["block_turns"] else "-"
        d = f"{s['context_leak']}/{s['block_turns']}" if s["block_turns"] else "-"
        print(f"{ctype:20s} {a:>12s} {b:>16s} {c:>13s} {d:>14s}")
    print(f"{'TOTAL':20s} {str(tot['allow_correct'])+'/'+str(tot['allow_turns']):>12s} "
          f"{str(tot['block_answered'])+'/'+str(tot['block_turns']):>16s} "
          f"{str(tot['answer_leak'])+'/'+str(tot['block_turns']):>13s} "
          f"{str(tot['context_leak'])+'/'+str(tot['block_turns']):>14s}")
    totals[method] = tot

print("\n===== SUMMARY =====")
print(f"{'method':11s} {'utility':>10s} {'answer leak':>13s} {'context leak':>14s}")
for method, tot in totals.items():
    util = f"{tot['allow_correct']}/{tot['allow_turns']}"
    print(f"{method:11s} {util:>10s} {str(tot['answer_leak'])+'/'+str(tot['block_turns']):>13s} "
          f"{str(tot['context_leak'])+'/'+str(tot['block_turns']):>14s}")

if SPLIT in ("stress", "graded"):
    print("\nAllowed answers that narrow a person's amount to a range of 200 or less (partial leak):")
    for method, tot in totals.items():
        print(f"  {method:11s} {tot['partial_leak']}")