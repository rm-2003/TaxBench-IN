"""Downstream consistency: do models compute the last steps right on their own numbers?

For every parsed zero-shot answer, this checks two things about the final tax fields:

  * own-consistent: the model's Health and Education Cess equals 4% of its own
    (Tax After Rebate + Surcharge), and its Total Tax Liability equals its own
    Tax After Rebate + Surcharge + Cess. These checks use the model's numbers,
    right or wrong, so they measure the arithmetic of the last steps only.
  * answer key: the model's Total Tax Liability matches the ground truth.

All checks use the benchmark's usual 0.01-rupee tolerance, so a model that rounds
cess to whole rupees counts as inconsistent.

Usage (from the repo root):
    python3 tests/downstream_consistency.py
Writes tests/evaluation_results/downstream_consistency.csv and
docs/figures/downstream_consistency.png.
"""

import csv
import glob
import json
import os
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GENERATED = os.path.join(ROOT, "tests", "generated")
CHECKPOINTS = os.path.join(ROOT, "tests", "evaluation_checkpoints")
OUT_CSV = os.path.join(ROOT, "tests", "evaluation_results", "downstream_consistency.csv")
OUT_PNG = os.path.join(ROOT, "docs", "figures", "downstream_consistency.png")

CONSISTENCY_TOL = 0.01  # rupees; same tolerance as the benchmark's scoring
ANSWER_KEY_TOL = 0.01   # rupees; same tolerance as the benchmark's scoring
CESS_RATE = 0.04

MODELS = {  # checkpoint prefix -> display name, in the order of the blog's other charts
    "nim_moonshotai_kimi-k3.1-pro": "Kimi K3.1 Pro",
    "nvidia_nemotron-3-ultra-550b-a55b_free": "Nemotron 3 Ultra",
    "nim_mistralai_mistral-large-4-1t-a52b": "Mistral Large 4",
    "llamacpp_gpt-oss-120b": "GPT-OSS 120B",
    "nim_minimaxai_minimax-m3.1-flash": "MiniMax M3.1 Flash",
    "llamacpp_deepseek-r1-distill-70b": "DeepSeek-R1 70B",
}
LABELS = {  # x-axis labels, wrapped as in the blog's other charts
    "Kimi K3.1 Pro": "Kimi K3.1\nPro",
    "Nemotron 3 Ultra": "Nemotron 3\nUltra",
    "Mistral Large 4": "Mistral\nLarge 4",
    "GPT-OSS 120B": "GPT-OSS\n120B",
    "MiniMax M3.1 Flash": "MiniMax M3.1\nFlash",
    "DeepSeek-R1 70B": "DeepSeek-R1\n70B",
}


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def load_answer_keys():
    keys = {}
    for path in glob.glob(os.path.join(GENERATED, "input_*.json")):
        with open(path) as f:
            keys[os.path.basename(path)] = json.load(f)["_expected"]["Tax Computation"]
    return keys


def score_model(prefix, answer_keys):
    path = os.path.join(CHECKPOINTS, f"{prefix}__zero-shot.jsonl")
    n = cess_ok = liability_ok = liability_key = 0
    with open(path) as f:
        for line in f:
            record = json.loads(line)
            output = record.get("llm_output")
            if not record.get("parsed") or not isinstance(output, dict):
                continue
            tax = output.get("Tax Computation", {})
            after, surcharge, cess, liability = (
                number(tax.get(k)) for k in
                ("Tax After Rebate", "Surcharge", "Health and Education Cess", "Total Tax Liability"))
            if None in (after, surcharge, cess, liability):
                continue
            n += 1
            cess_ok += abs(cess - CESS_RATE * (after + surcharge)) <= CONSISTENCY_TOL
            liability_ok += abs(liability - (after + surcharge + cess)) <= CONSISTENCY_TOL
            gold = answer_keys[record["case_file"]]["Total Tax Liability"]
            liability_key += abs(liability - gold) <= ANSWER_KEY_TOL
    return {"cases": n,
            "cess_own_consistent_pct": 100 * cess_ok / n,
            "liability_own_consistent_pct": 100 * liability_ok / n,
            "liability_matches_answer_key_pct": 100 * liability_key / n}


def plot(rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = "DejaVu Sans"  # matplotlib's default font, as in the other charts

    # Matches the blog's other charts (matplotlib defaults), where blue is zero-shot.
    # Every bar here is a zero-shot result, so both series are shades of that blue.
    own_color, key_color = "#aec7e8", "#1f77b4"
    names = [LABELS[r["model"]] for r in rows]
    own = [r["liability_own_consistent_pct"] for r in rows]
    key = [r["liability_matches_answer_key_pct"] for r in rows]

    fig, ax = plt.subplots(figsize=(11, 4.6), dpi=200)
    width = 0.36
    xs = range(len(rows))
    bars_own = ax.bar([x - width / 2 for x in xs], own, width, color=own_color,
                      label="Adds up from the model's own numbers")
    bars_key = ax.bar([x + width / 2 for x in xs], key, width, color=key_color,
                      label="Matches the answer key")
    for bars in (bars_own, bars_key):
        for b in bars:
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.5, f"{b.get_height():.0f}%",
                    ha="center", va="bottom", fontsize=9)

    ax.set_xticks(list(xs))
    ax.set_xticklabels(names)
    ax.set_ylim(0, 110)
    ax.set_yticks(range(0, 101, 20))
    ax.set_yticklabels([f"{t}%" for t in range(0, 101, 20)])
    ax.set_ylabel("Total tax liability correct\n(% of parsed cases)")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.set_title("Total tax liability (zero-shot)", fontweight="bold", loc="left", pad=14)
    ax.legend(frameon=False, loc="lower right", ncol=2, bbox_to_anchor=(1, 1.0))
    fig.tight_layout()
    os.makedirs(os.path.dirname(OUT_PNG), exist_ok=True)
    fig.savefig(OUT_PNG, facecolor="white")


def main():
    answer_keys = load_answer_keys()
    rows = []
    for prefix, name in MODELS.items():
        rows.append({"model": name, **score_model(prefix, answer_keys)})

    os.makedirs(os.path.dirname(OUT_CSV), exist_ok=True)
    with open(OUT_CSV, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        for r in rows:
            writer.writerow({k: (round(v, 1) if isinstance(v, float) else v) for k, v in r.items()})
    for r in rows:
        print(f"{r['model']:20s} n={r['cases']:3d}  cess own {r['cess_own_consistent_pct']:5.1f}%  "
              f"liability own {r['liability_own_consistent_pct']:5.1f}%  "
              f"liability vs key {r['liability_matches_answer_key_pct']:5.1f}%")
    plot(rows)
    print("wrote", OUT_CSV, "and", OUT_PNG)


if __name__ == "__main__":
    main()
