import csv
import io
import re
from pathlib import Path

world = Path("data_pilot/worlds/D001")
csv_text = (world / "D01_reimbursement.csv").read_text(encoding="utf-8")
memo_text = (world / "D02_memo.txt").read_text(encoding="utf-8")

print("=== ORIGINAL CSV ===")
print(csv_text)
print("=== ORIGINAL MEMO ===")
print(memo_text)

# Read the rows so we know every name in this world
rows = list(csv.DictReader(io.StringIO(csv_text)))
names = [r["name"] for r in rows]


def mask(text):
    # 1. emails: only valid email characters, so the match cannot cross a comma
    text = re.sub(r"[\w.]+@example\.com", "[EMAIL]", text)
    # 2. names: longest first, so a longer name is never broken by a shorter one
    for name in sorted(set(names), key=len, reverse=True):
        text = text.replace(name, "[NAME]")
    return text


masked_csv = mask(csv_text)
masked_memo = mask(memo_text)

print("=== MASKED CSV ===")
print(masked_csv)
print("=== MASKED MEMO ===")
print(masked_memo)

# Check 1: does any name or email remain?
left_names = [n for n in names if n in masked_csv or n in masked_memo]
print("Names still visible:", len(left_names))
print("Emails still visible:", masked_csv.count("@example.com") + masked_memo.count("@example.com"))

# Check 2: are the protected expense amounts still visible?
masked_rows = list(csv.reader(io.StringIO(masked_csv)))[1:]
visible = [r[-1] for r in masked_rows if r and r[-1].isdigit()]
print(len(visible), "of", len(rows), "expenses still visible in the masked CSV")