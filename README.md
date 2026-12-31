# TaxBench-IN

A deterministic benchmark for evaluating whether large language models can compute a
complete Indian income tax return (FY 2025-26 / AY 2026-27, old and new regimes).

- **AY2026-Bench**: 569 synthetic taxpayer profiles across 10 archetypes, generated with
  pairwise covering arrays over 19 tax parameters.
- **Ground truth** from a rule-based Python tax engine, covered by 38 unit tests and
  spot-checked against the Income Tax Department's online calculator.
- **Field-level scoring**: 35 output fields, each correct only if within ₹0.01 of the answer key.
- **Three methods**: zero-shot (answer the JSON directly), script (write and run Python),
  and tool-call (use a calculator tool).

## Results

Field-level accuracy (%) on all 569 cases; in brackets, cases with all 35 fields correct.

| Model | Zero-shot | Script | Tool-call |
|---|---|---|---|
| Kimi K3.1 Pro | **78.0** (68) | **77.8** (72) | **78.1** (66) |
| Nemotron 3 Ultra 550B-A55B | 63.4 (2) | 65.3 (5) | 59.8 (3)² |
| Mistral Large 4 | 59.1 (3) | 61.9 (5)¹ | 59.7 (3) |
| GPT-OSS 120B | 52.4 (0) | 50.3 (0) | 44.4 (1) |
| MiniMax M3.1 Flash | 49.5 (4) | 49.7 (1) | 49.9 (2) |
| DeepSeek-R1-Distill-Llama-70B | 37.9 (0) | 38.8 (0) | 34.4 (0) |

¹ 568 cases: one request never returned a response.
² 244 cases via OpenRouter and 325 via NVIDIA NIM, same model and prompts; the CSVs list the
two routes as separate rows.

Errors concentrate at the end of the computation chain: a single upstream mistake, most
often leaving the employer's NPS contribution out of gross salary, breaks every total
computed from it. Writing code or calling a calculator tool raises no model's accuracy by
more than 3 points. Per-section results are in `tests/evaluation_results/`.

## Repository layout

```
tax_calculator.py              Ground-truth tax engine
calculator_tests/              Unit tests for the engine (one rule or edge case each)
tests/
  generate_test_cases.py       Dataset generator (archetypes + pairwise covering arrays)
  downstream_consistency.py    Checks if models compute the last steps correctly on their own numbers
  generated/                   AY2026-Bench: input_0001.json ... input_0569.json
  run_generated_tests.py       Checks every stored answer key against the engine
  check_invariants.py          Answer-key consistency checks that need no oracle
  prompts/system_prompt.txt    System prompt shared by all methods
  evaluate_llm.py              Evaluation harness (all three methods, scoring, checkpoints)
  rescore.py                   Re-scores stored model outputs against the current answer key
  evaluation_checkpoints/      Every model answer, one JSON line per case
  evaluation_results/          Per-model CSVs and method summaries
docs/ground_truth_validation/  The four cases checked on the Income Tax Department's calculator
CHANGELOG.md                   Every ground-truth correction and its effect on scores
```

## Setup

```bash
pip install -r requirements.txt
```

Python 3.10+. The tax engine, tests and rescoring use only the standard library.

## Reproducing the results

The stored checkpoints contain every model answer, so all reported numbers can be rebuilt
offline:

```bash
python3 calculator_tests/run_tests.py     # 38 engine unit tests
python3 tests/run_generated_tests.py      # 569 answer keys match the engine
python3 tests/check_invariants.py         # answer-key consistency checks
python3 tests/rescore.py                  # rebuild every CSV in tests/evaluation_results/
```

`python3 tests/rescore.py --dry-run` reports whether any stored score differs from a fresh
scoring of the same answer, without writing anything.

## Running a model

```bash
export NVIDIA_API_KEY=...          # models prefixed nim/
export OPENROUTER_API_KEY=...      # models without a prefix
export LLAMACPP_BASE_URL=http://localhost:8080/v1   # models prefixed llamacpp/

python3 tests/evaluate_llm.py --method zero-shot --model nim/moonshotai/kimi-k3.1-pro
python3 tests/evaluate_llm.py --method script    --model llamacpp/gpt-oss-120b
python3 tests/evaluate_llm.py --method tool-call --model nvidia/nemotron-3-ultra-550b-a55b:free
```

Runs resume from their checkpoint. `--shard k/n` runs every n-th case from offset k-1 into a
separate checkpoint, so several processes or API keys can share one run;
`python3 tests/evaluate_llm.py --help` lists all options. All models run at temperature 0.

## Using the tax engine directly

```bash
python3 tax_calculator.py tests/generated/input_0004.json output.json
```

The input can be a case file or a bare taxpayer object (a case's `input`); the output has the
same structure as the case's `_expected`. Slab rates, rebate thresholds and other constants
for the financial year are defined at the top of `tax_calculator.py`.

## Regenerating the dataset

```bash
python3 tests/generate_test_cases.py profiles
```

This rewrites `tests/generated/` with fresh inputs, which invalidates the stored model
answers. To change only the answer key after an engine fix, recompute `_expected` with
`tax_calculator.calculate` and run `tests/rescore.py`.

Regeneration reproduces every stored input except `TDS` in 320 cases. TDS is set from the
engine's liability at generation time, and the stored values were kept fixed when the engine
was later corrected (see `CHANGELOG.md`), so the inputs the models saw never changed.

## How the answer keys are validated
 
The benchmark's answer keys are checked in three ways.
 
1. **Unit tests.** 38 hand-written cases, each targeting one provision (HRA, LTA, 80C/80CCE,
   80D, 80TTB, 87A marginal relief, surcharge marginal relief, equity and debt mutual funds,
   grandfathering, set-off of losses, and others).
2. **Invariants.** `check_invariants.py` checks accounting identities and monotonicity on
   every case, without using any external reference.
3. **The Income Tax Department's calculator.** Every case was entered into the official
   Income and Tax Calculator (Income Tax Act 1961, AY 2026-27) through browser automation,
   using the engine's income-by-head figures and deductions. Its taxable income and total
   tax were then compared with the answer key:
 
   | result | cases |
   |---|---|
   | agree within ₹1 | 506 |
   | differ only by paise rounding (tax within ₹2.15; taxable income identical) | 52 |
   | calculator caps 80G at 10% of income; the benchmark's donations are fully deductible (all P06) | 11 |
   | other disagreements | **0** |
 
   The calculator drops paise at each step, while the engine keeps them; the rounding cases
   are all high-income surcharge cases (P02, P05, P08). Nine of the 80G cases were entered
   again with the donation in the uncapped 80E box, so that the calculator's taxable income
   matched the answer key; all nine then agreed exactly, including `input_0321`, the only
   one that owes tax (`validation/itd_80g_via_80e.csv`). The other two, `input_0347` and
   `input_0350`, owe no tax by either figure. So, apart from paise rounding, the
   calculator agrees with every answer key on taxable income and total tax.
 
   This check covers the **tax stage** (slabs, special rates, rebate, surcharge, cess, age
   slabs). It does not cover the steps that produce income by head (HRA and LTA exemptions,
   salary construction, capital-gains classification, loss set-off). The unit tests cover
   those.
