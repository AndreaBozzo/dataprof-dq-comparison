"""Deterministic orders data: an accepted day and a today batch with planted defects.

Planted in today.csv (and absent from accepted.csv):
  D1 key_duplicates   5 order_ids repeat with different other fields (not whole-row dupes)
  D2 key_nulls        30 rows with empty customer_id
  D3 negative_amount  4 rows with amount < 0
  D4 bad_status       15 rows with status 'shiped' (outside the allowed set)
  D5 email_null_jump  email null rate 2% -> ~15%
  D6 added_column     a new column coupon_code
  D7 locale_numbers   40 amounts written '12,50' instead of '12.50'

work/only_D1.csv to only_D7.csv are clean days with one defect each, so a tool gets credit for a defect
only when that defect alone makes it fail.
"""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

OUT = Path(__file__).parent / "data"
N = 10_000
STATUSES = ["pending", "paid", "shipped", "cancelled"]
COUNTRIES = ["IT", "DE", "FR", "ES", "US"]


def base_rows(rng, day, email_null_rate, first_id, n=N):
    start = datetime.fromisoformat(day)
    rows = []
    for i in range(first_id, first_id + n):
        rows.append(
            {
                "order_id": i,
                "customer_id": rng.randint(1000, 9999),
                "amount": f"{rng.uniform(1, 500):.2f}",
                "email": "" if rng.random() < email_null_rate else f"user{rng.randint(1, 99999)}@example.com",
                "country": rng.choice(COUNTRIES),
                "status": rng.choice(STATUSES),
                "created_at": (start + timedelta(seconds=rng.randint(0, 86_399))).isoformat(),
            }
        )
    return rows


def write(path, rows, fields):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def single(defect):
    """A clean day carrying one defect, with the same row counts as today.csv."""
    rng = random.Random(26)
    rows = base_rows(rng, "2026-10-23", 0.15 if defect == "D5" else 0.02, 3 * N + 1)
    picks = rng.sample(range(100, N), 40)
    if defect == "D1":
        for k, i in enumerate(picks[:5]):
            rows[i]["order_id"] = rows[k]["order_id"]
    elif defect == "D2":
        for i in picks[:30]:
            rows[i]["customer_id"] = ""
    elif defect == "D3":
        for i in picks[:4]:
            rows[i]["amount"] = f"-{rng.uniform(1, 50):.2f}"
    elif defect == "D4":
        for i in picks[:15]:
            rows[i]["status"] = "shiped"
    elif defect == "D6":
        for row in rows:
            row["coupon_code"] = rng.choice(["", "", "", "WELCOME10", "BF2026"])
    elif defect == "D7":
        for i in picks:
            rows[i]["amount"] = rows[i]["amount"].replace(".", ",")
    return rows


def main():
    OUT.mkdir(exist_ok=True)
    fields = ["order_id", "customer_id", "amount", "email", "country", "status", "created_at"]

    accepted = base_rows(random.Random(23), "2026-10-20", 0.02, 1)
    write(OUT / "accepted.csv", accepted, fields)

    rng = random.Random(24)
    today = base_rows(rng, "2026-10-21", 0.15, N + 1)  # D5
    picks = rng.sample(range(100, N), 5 + 30 + 4 + 15 + 40)
    dup, nulls, neg, status, locale = picks[:5], picks[5:35], picks[35:39], picks[39:54], picks[54:]
    for k, i in enumerate(dup):  # D1
        today[i]["order_id"] = today[k]["order_id"]
    for i in nulls:  # D2
        today[i]["customer_id"] = ""
    for i in neg:  # D3
        today[i]["amount"] = f"-{rng.uniform(1, 50):.2f}"
    for i in status:  # D4
        today[i]["status"] = "shiped"
    for i in locale:  # D7
        today[i]["amount"] = today[i]["amount"].replace(".", ",")
    for row in today:  # D6
        row["coupon_code"] = rng.choice(["", "", "", "WELCOME10", "BF2026"])
    write(OUT / "today.csv", today, fields + ["coupon_code"])
    # A clean next day: no defects, ids continue. Learned rules must pass it.
    write(OUT / "clean.csv", base_rows(random.Random(25), "2026-10-22", 0.02, 2 * N + 1), fields)
    work = OUT.parent / "work"
    work.mkdir(exist_ok=True)
    for d in range(1, 8):
        rows = single(f"D{d}")
        write(work / f"only_D{d}.csv", rows, list(rows[0]))
    print("wrote", OUT / "accepted.csv", OUT / "today.csv", OUT / "clean.csv")


if __name__ == "__main__":
    main()
