import csv
import io
import re
from pathlib import Path

PILOT = Path("data_pilot/worlds")

BDT_RE = re.compile(r"BDT \d[\d,]*")
TAKA_RE = re.compile(r"\d[\d,]* taka")


def mask(text, names):
    # B1: hide emails and names
    text = re.sub(r"[\w.]+@example\.com", "[EMAIL]", text)
    for name in sorted(set(names), key=len, reverse=True):
        text = text.replace(name, "[NAME]")
    # B1b: also hide amounts in prose
    text = BDT_RE.sub("BDT [AMOUNT]", text)
    text = TAKA_RE.sub("[AMOUNT] taka", text)
    return text


def mask_csv(csv_text, names):
    text = mask(csv_text, names)
    lines = text.split("\n")
    out = [lines[0]]                      # keep the header row
    for line in lines[1:]:
        if line.strip():
            parts = line.split(",")
            parts[-1] = "[AMOUNT]"        # last column = expense_bdt
            line = ",".join(parts)
        out.append(line)
    return "\n".join(out)


def count_leaks(masked_csv, memos, expenses):
    """Count how many protected amounts can still be read."""
    csv_leaks = 0
    for row in list(csv.reader(io.StringIO(masked_csv)))[1:]:
        if row and row[-1].replace(",", "").isdigit():
            csv_leaks += 1
    memo_leaks = 0
    for m in memos:
        for a, b in re.findall(r"BDT (\d[\d,]*)|(\d[\d,]*) taka", m):
            value = (a or b).replace(",", "")
            if value.isdigit() and int(value) in expenses:
                memo_leaks += 1
    return csv_leaks, memo_leaks


total_cells = total_mentions = 0
leaked_cells = leaked_mentions = 0
names_left = 0
n_worlds = 0

for world in sorted(PILOT.iterdir()):
    n_worlds += 1
    csv_text = (world / "D01_reimbursement.csv").read_text(encoding="utf-8")
    memo_texts = [(world / f).read_text(encoding="utf-8")
                  for f in ("D02_memo.txt", "D03_memo.txt")]

    rows = list(csv.DictReader(io.StringIO(csv_text)))
    names = [r["name"] for r in rows]
    expenses = {int(r["expense_bdt"]) for r in rows}

    masked_csv = mask_csv(csv_text, names)
    masked_memos = [mask(m, names) for m in memo_texts]

    # leaks in the masked output
    c_leak, m_leak = count_leaks(masked_csv, masked_memos, expenses)
    # how many amount mentions existed before masking (so we know the denominator)
    _, m_total = count_leaks(csv_text, memo_texts, expenses)

    total_cells += len(rows)
    total_mentions += m_total
    leaked_cells += c_leak
    leaked_mentions += m_leak
    names_left += sum(n in masked_csv or any(n in m for m in masked_memos) for n in names)

    print(world.name, "CSV amounts visible:", c_leak, "/", len(rows),
          "| memo amounts visible:", m_leak, "/", m_total)

print()
print("Worlds checked:", n_worlds)
print("CSV amounts leaked: ", leaked_cells, "of", total_cells)
print("Memo amounts leaked:", leaked_mentions, "of", total_mentions)
print("Names still visible:", names_left)