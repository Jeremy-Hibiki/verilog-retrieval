# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

NL -> RTL IR Benchmark: evaluate embedding models on natural-language-to-Verilog code retrieval. Built from CodeV SFT data (~87K entries).

## Commands

```bash
# Run the full pipeline
uv run python scripts/extract_and_clean.py        # Step 1: extract & clean raw JSONL
uv run python scripts/build_ir_datasets.py        # Step 2: build IR datasets
HF_HUB_OFFLINE=1 uv run python scripts/evaluate.py  # Step 3: evaluate models

# Quick debugging (--test N limits queries per dataset)
HF_HUB_OFFLINE=1 uv run python scripts/evaluate.py --test 200 voyageai/voyage-4-nano

# External tools used in extraction
verible-verilog-syntax <file>    # syntax check
verible-verilog-format <file>    # format code
```

No test suite or build step — it's a data pipeline + evaluation scripts project.

## Architecture

Three-stage pipeline, each script is independent:

1. **`extract_and_clean.py`** — reads `data/raw/codev_r1_sft.jsonl`, extracts RTL code blocks from LLM responses, filters (testbench, gate-level primitives, syntax errors), formats with Verible, saves to `data/clean/` as `{NNNNN}.{module}.txt/.v` pairs. File numbering preserves original JSONL line index (gaps where entries were filtered).

2. **`build_ir_datasets.py`** — reads `data/clean/`, produces IR datasets under `data/ir/`:
   - `original/` — raw {spec, RTL} pairs
   - `normalized/` — same with comments removed and top module renamed to `top`
   - `hard_<cat>/` — 20 per-category subsets (alu, ram, counter, fsm, mux, etc.) where retrieval is scoped to functionally similar modules only. Each is a standalone IR task.

3. **`evaluate.py`** — loads embedding models via Sentence-Transformers, runs `InformationRetrievalEvaluator` (Recall@{1,5,10,20}, NDCG@{1,5,10,20}, MRR@10). Auto-discovers all `hard_*` datasets. Outputs comparison table + saves JSON/CSV to `results/`. Supports `--test N` for quick validation. Uses flash-attention-2, GC/CUDA cleanup between models.

## Key Decisions

- Gate-level detection includes both standard cells (AND2X1 etc.) AND Verilog built-in primitives (`and(out, a, b);` style)
- Hard samples use keyword matching on module name + first 200 chars of RTL to assign categories
- Models must be pre-downloaded to HF cache; use `HF_HUB_OFFLINE=1` to avoid network timeouts
- `pyslang` is a dependency but not currently used (Verible CLI is used instead for syntax/format)
