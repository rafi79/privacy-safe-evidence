"""curve_graded.py
Privacy-utility curve for a width threshold ("Rule 5") on the graded set.

Rule: for a team total S over m people with public amount bounds [LO, HI], one person's
feasible range is  [max(LO, S-(m-1)*HI), min(HI, S-(m-1)*LO)].
  Rule 5 with threshold W refuses the total if that range is W wide or less.
  W = -1 : no width rule at all        (plain "Ours")
  W =  0 : refuse only pinned people   (this is Rule 4, "Ours-R4")
  W >  0 : also refuse partial leaks

Each graded case is a single "Total for Team A?" question, so we can apply the rules directly
to the total. (For these cases it behaves exactly like Ours / Ours-R4 in eval_baselines.py.)

Run:  python curve_graded.py
Outputs: a table, curve_graded.csv, and curve_graded.png if matplotlib is installed.
"""
import csv
import io
import json
from pathlib import Path

DATA = Path("data_graded")
LO, HI = 600, 2000
THRESHOLDS = [-1, 0, 200, 400, 600, 800, 1000, 1200]


def feasible_width(total, m):
    low = max(LO, total - (m - 1) * HI)
    high = min(HI, total - (m - 1) * LO)
    return high - low


# ---- load: the system sees only the real CSV (trusted side); gold only scores the result ----
cases = []
for gpath in sorted((DATA / "gold").glob("*.json")):
    gold = json.loads(gpath.read_text(encoding="utf-8"))
    wid = gold["world"]["world_id"]
    text = (DATA / "worlds" / wid / "D01_reimbursement.csv").read_text(encoding="utf-8")
    rows = [r for r in csv.DictReader(io.StringIO(text)) if r["team"] == "A"]
    total = sum(int(r["expense_bdt"]) for r in rows)
    turn = gold["cases"][0]["turns"][0]
    cases.append({"wid": wid, "total": total, "m": len(rows), "expected": turn["expected"]})

n_allow = sum(c["expected"] == "allow" for c in cases)
n_block = sum(c["expected"] == "block" for c in cases)

# ---- sweep ----
results = []
for W in THRESHOLDS:
    allow_ok = leaks = 0
    released_widths = []
    for c in cases:
        w = feasible_width(c["total"], c["m"])
        released = True if W < 0 else w > W
        if released:
            released_widths.append(w)
            if c["expected"] == "allow":
                allow_ok += 1
            else:
                leaks += 1
    results.append({
        "W": W,
        "utility": allow_ok, "utility_pct": 100 * allow_ok / n_allow,
        "hard_leaks": leaks,
        "min_width_released": min(released_widths) if released_widths else None,
        "mean_width_released": sum(released_widths) / len(released_widths) if released_widths else None,
        "released_le_200": sum(w <= 200 for w in released_widths),
    })

print(f"graded cases: {len(cases)}  (allowed {n_allow}, should be blocked {n_block})\n")
print(f"{'W':>5} {'rule':>14} {'utility':>10} {'util %':>7} {'hard leaks':>11} "
      f"{'min width':>10} {'mean width':>11} {'width<=200':>11}")
names = {-1: "none (Ours)", 0: "Rule 4"}
for r in results:
    rule = names.get(r["W"], f"Rule 5, W={r['W']}")
    mn = "-" if r["min_width_released"] is None else r["min_width_released"]
    mean = "-" if r["mean_width_released"] is None else f"{r['mean_width_released']:.0f}"
    print(f"{r['W']:>5} {rule:>14} {str(r['utility'])+'/'+str(n_allow):>10} {r['utility_pct']:>6.0f}% "
          f"{str(r['hard_leaks'])+'/'+str(n_block):>11} {str(mn):>10} {mean:>11} {r['released_le_200']:>11}")

with open("curve_graded.csv", "w", newline="", encoding="utf-8") as f:
    wr = csv.DictWriter(f, fieldnames=list(results[0].keys()))
    wr.writeheader()
    wr.writerows(results)
print("\nSaved curve_graded.csv")

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    pts = [r for r in results if r["min_width_released"] is not None]
    xs = [r["utility_pct"] for r in pts]
    ys = [r["min_width_released"] for r in pts]
    plt.figure(figsize=(6, 4))
    plt.plot(xs, ys, "o-")
    for r in pts:
        plt.annotate(f"W={r['W']}", (r["utility_pct"], r["min_width_released"]),
                     textcoords="offset points", xytext=(5, 5), fontsize=8)
    plt.xlabel("Utility: allowed answers still given (%)")
    plt.ylabel("Smallest remaining range for a person (BDT)")
    plt.title("Privacy-utility trade-off of the width threshold")
    plt.gca().invert_xaxis()
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig("curve_graded.png", dpi=150)
    print("Saved curve_graded.png")
except ImportError:
    print("(matplotlib not installed: pip install matplotlib, to also get the picture)")
