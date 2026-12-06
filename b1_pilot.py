import csv
import io
import re
from pathlib import Path

PILOT = Path("data_pilot/worlds")


def mask(text, names):
    text = re.sub(r"[\w.]+@example\.com", "[EMAIL]", text)
    for name in sorted(set(names), key=len, reverse=True):
        text = text.replace(name, "[NAME]")
    return text


total_amounts = 0
leaked_amounts = 0
total_names_left = 0

for world in sorted(PILOT.iterdir()):
    csv_text = (world / "D01_reimbursement.csv").read_text(encoding="utf-8")
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    names = [r["name"] for r in rows]

    masked_csv = mask(csv_text, names)
    memos = [mask((world / f).read_text(encoding="utf-8"), names)
             for f in ("D02_memo.txt", "D03_memo.txt")]

    # How many expense amounts can still be read from the masked CSV?
    masked_rows = list(csv.reader(io.StringIO(masked_csv)))[1:]
    visible = [r[-1] for r in masked_rows if r and r[-1].isdigit()]

    total_amounts += len(rows)
    leaked_amounts += len(visible)
    total_names_left += sum(n in masked_csv or any(n in m for m in memos) for n in names)

    print(world.name, "amounts visible:", len(visible), "/", len(rows))

print()
print("Worlds checked:", len(list(PILOT.iterdir())))
print("Amounts leaked:", leaked_amounts, "of", total_amounts)
print("Names still visible:", total_names_left)