#!/usr/bin/env python3
"""Compare the ITD Income & Tax Calculator results for all 569 cases with the answer keys
currently in tests/generated/ (run it after regenerating them with the corrected engine).

Input: docs/ground_truth_validation/itd_all_569.csv, one row per case with the
calculator's taxable income and total tax, as entered on the calculator from the
head-level values (salary, capital gains by rate, other sources, deductions).

A case agrees when both taxable income and total tax are within Rs 1 of the key
(the calculator drops paise). Disagreements are split into:
  - 80G: taxable income differs and the case claims 80G. The calculator's single 80G box
    applies the 10% qualifying limit; the benchmark's donations are 100% deductible
    without limit, so this is a limitation of the calculator, not an engine error.
  - rounding: taxable income agrees and tax differs by at most Rs 5. The calculator drops
    paise at each step (e.g. surcharge and cess separately); the engine keeps them, so
    high-income surcharge cases can differ by a rupee or two.
  - other: anything else. Investigate these.

Usage:
    python3 validation/compare_itd_full.py
    python3 validation/compare_itd_full.py --itd validation/itd_all_569.csv --out mismatches.csv
"""

import argparse
import csv
import json
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent  # repo root
TOL = 1.0
ROUNDING = 5.0  # taxable income agrees and tax differs by at most this: paise rounding


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--itd", default=str(PROJECT_DIR / "validation" / "itd_all_569.csv"))
    ap.add_argument("--keys", default=str(PROJECT_DIR / "generated_tests"))
    ap.add_argument("--out", help="write every disagreement to this CSV")
    args = ap.parse_args()

    itd = {r["Case"]: r for r in csv.DictReader(open(args.itd))}
    rows, agree, g80, rnd, other, missing = [], 0, [], [], [], []
    for f in sorted(Path(args.keys).glob("input_*.json")):
        case = f.stem
        if case not in itd:
            missing.append(case)
            continue
        e = json.loads(f.read_text())["_expected"]
        key_ti = e["Total Taxable Income"]
        key_tax = e["Tax Computation"]["Total Tax Liability"]
        itd_ti = float(itd[case]["ITD Taxable Income"])
        itd_tax = float(itd[case]["ITD Total Tax"])
        ti_ok = abs(itd_ti - key_ti) <= TOL
        tax_ok = abs(itd_tax - key_tax) <= TOL
        if ti_ok and tax_ok:
            agree += 1
            continue
        claims_80g = (e.get("Deductions", {}).get("80G") or 0) > 0
        if not ti_ok and claims_80g:
            kind = "80G"
        elif ti_ok and abs(itd_tax - key_tax) <= ROUNDING:
            kind = "rounding"
        else:
            kind = "other"
        row = {"Case": case, "Kind": kind, "Key Taxable Income": key_ti, "ITD Taxable Income": itd_ti,
               "Key Total Tax": key_tax, "ITD Total Tax": itd_tax,
               "Tax difference (ITD - key)": round(itd_tax - key_tax, 2)}
        rows.append(row)
        {"80G": g80, "rounding": rnd, "other": other}[kind].append(row)

    n = agree + len(rows)
    print(f"{n} cases compared: {agree} agree within Rs {TOL:.0f} on taxable income and total tax")
    print(f"  {len(g80)} differ because of the calculator's 80G qualifying limit (not an engine error)")
    print(f"  {len(rnd)} differ only by paise rounding (tax within Rs {ROUNDING:.0f}, taxable income agrees)")
    print(f"  {len(other)} other disagreements")
    for r in other[:40]:
        print(f"    {r['Case']}: taxable {r['ITD Taxable Income']:,.0f} (key {r['Key Taxable Income']:,.0f}), "
              f"tax {r['ITD Total Tax']:,.0f} (key {r['Key Total Tax']:,.2f})")
    if missing:
        print(f"  {len(missing)} answer keys have no calculator result: {', '.join(missing[:10])}")
    if args.out and rows:
        with open(args.out, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(f"disagreements written to {args.out}")
    sys.exit(1 if other else 0)


if __name__ == "__main__":
    main()
