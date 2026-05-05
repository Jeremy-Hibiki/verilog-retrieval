#!/usr/bin/env python3
"""Build IR datasets from cleaned RTL data."""

import json
import re
from pathlib import Path

CLEAN_DIR = Path("data/clean")
OUTPUT_DIR = Path("data/ir")


def load_clean_data():
    """Load all cleaned {spec, rtl} pairs."""
    pairs = []
    for batch_dir in sorted(CLEAN_DIR.iterdir()):
        if not batch_dir.is_dir() or batch_dir.name == "__pycache__":
            continue
        for v_file in sorted(batch_dir.glob("*.v")):
            txt_file = v_file.with_suffix(".txt")
            if not txt_file.exists():
                continue
            spec = txt_file.read_text()
            rtl = v_file.read_text()
            pair_id = v_file.stem  # e.g., "00000.adder"
            pairs.append({"id": pair_id, "spec": spec, "rtl": rtl})
    return pairs


def build_original_dataset(pairs):
    """Build original {Spec, RTL} IR dataset."""
    queries = {}
    corpus = {}
    relevant_docs = {}

    for p in pairs:
        qid = f"q_{p['id']}"
        cid = f"c_{p['id']}"
        queries[qid] = p["spec"]
        corpus[cid] = p["rtl"]
        relevant_docs[qid] = {cid}

    return {"queries": queries, "corpus": corpus, "relevant_docs": relevant_docs}


def normalize_rtl(code: str) -> str:
    """Normalize RTL code: remove comments, rename top module to 'top'."""
    # Remove single-line comments
    code = re.sub(r"//.*$", "", code, flags=re.MULTILINE)
    # Remove multi-line comments
    code = re.sub(r"/\*.*?\*/", "", code, flags=re.DOTALL)
    # Remove empty lines
    lines = [line for line in code.split("\n") if line.strip()]
    code = "\n".join(lines)

    # Rename first (top) module to 'top'
    first_module = re.search(r"module\s+(\w+)", code)
    if first_module:
        old_name = first_module.group(1)
        code = re.sub(rf"\bmodule\s+{re.escape(old_name)}\b", "module top", code)
        # Also update instantiation references if module name matches
        code = re.sub(rf"\b{re.escape(old_name)}\s+\(", "top (", code)

    return code


def build_normalized_dataset(pairs):
    """Build normalized IR dataset."""
    queries = {}
    corpus = {}
    relevant_docs = {}

    for p in pairs:
        qid = f"q_{p['id']}"
        cid = f"c_{p['id']}"
        queries[qid] = p["spec"]
        corpus[cid] = normalize_rtl(p["rtl"])
        relevant_docs[qid] = {cid}

    return {"queries": queries, "corpus": corpus, "relevant_docs": relevant_docs}


def categorize_modules(pairs):
    """Categorize modules by functional type for hard sample construction."""
    categories = {}

    functional_keywords = {
        "alu": ["alu", "arith", "add", "sub", "mul", "div", "accumulator"],
        "counter": ["counter", "cnt"],
        "shift_register": ["shift", "shifter"],
        "mux": ["mux", "multiplexer", "selector"],
        "decoder": ["decoder", "encoder", "decode", "encode"],
        "register": ["register", "reg_file", "regfile"],
        "fsm": ["fsm", "state_machine", "controller", "ctrl"],
        "ram": ["ram", "memory", "mem"],
        "fifo": ["fifo", "buffer", "queue"],
        "uart": ["uart", "serial", "baud"],
        "spi": ["spi"],
        "i2c": ["i2c"],
        "timer": ["timer", "pwm"],
        "comparator": ["comparator", "compare"],
        "priority_encoder": ["priority", "arbiter", "arb"],
        "parity": ["parity", "crc", "checksum"],
        "clock_divider": ["clock_div", "clk_div", "divider", "prescaler"],
        "pipeline": ["pipeline", "pipe"],
        "display": ["display", "seven_seg", "sevenseg", "segment"],
        "fifo": ["fifo"],
    }

    for p in pairs:
        module_name = p["id"].split(".")[1] if "." in p["id"] else p["id"]
        name_lower = module_name.lower()
        rtl_lower = p["rtl"].lower()

        matched = set()
        for cat, keywords in functional_keywords.items():
            for kw in keywords:
                if kw in name_lower or kw in rtl_lower[:200]:
                    matched.add(cat)

        if not matched:
            matched = {"other"}

        for cat in matched:
            if cat not in categories:
                categories[cat] = []
            categories[cat].append(p)

    return categories


def build_hard_samples_dataset(pairs):
    """Build per-category hard sample IR datasets.

    Each category is a standalone retrieval task: corpus contains only modules
    of that category, so the model must distinguish among functionally similar
    designs (e.g. different ALU widths/ops).
    """
    categories = categorize_modules(pairs)
    datasets = {}

    for cat, cat_pairs in categories.items():
        if len(cat_pairs) < 5:
            continue

        queries = {}
        corpus = {}
        relevant_docs = {}

        for p in cat_pairs:
            qid = f"q_{p['id']}"
            cid = f"c_{p['id']}"
            queries[qid] = p["spec"]
            corpus[cid] = p["rtl"]
            relevant_docs[qid] = {cid}

        datasets[cat] = {
            "queries": queries,
            "corpus": corpus,
            "relevant_docs": relevant_docs,
        }

    return datasets


def save_dataset(dataset, name):
    """Save IR dataset to JSON files."""
    out_dir = OUTPUT_DIR / name
    out_dir.mkdir(parents=True, exist_ok=True)

    (out_dir / "queries.json").write_text(json.dumps(dataset["queries"], indent=2, ensure_ascii=False))
    (out_dir / "corpus.json").write_text(json.dumps(dataset["corpus"], indent=2, ensure_ascii=False))
    (out_dir / "relevant_docs.json").write_text(
        json.dumps(
            {k: list(v) for k, v in dataset["relevant_docs"].items()},
            indent=2,
        )
    )

    print(f"  Saved {name}: queries={len(dataset['queries'])}, corpus={len(dataset['corpus'])}")


def main():
    print("Loading cleaned data...")
    pairs = load_clean_data()
    print(f"  Loaded {len(pairs)} pairs")

    if not pairs:
        print("No cleaned data found. Run extract_and_clean.py first.")
        return

    print("\nBuilding original dataset...")
    original = build_original_dataset(pairs)
    save_dataset(original, "original")

    print("\nBuilding normalized dataset...")
    normalized = build_normalized_dataset(pairs)
    save_dataset(normalized, "normalized")

    print("\nBuilding hard samples datasets (per-category)...")
    hard_datasets = build_hard_samples_dataset(pairs)
    for cat, ds in sorted(hard_datasets.items()):
        save_dataset(ds, f"hard_{cat}")

    # Save category stats
    cat_stats = {cat: len(ds["queries"]) for cat, ds in sorted(hard_datasets.items(), key=lambda x: -len(x[1]["queries"]))}
    (OUTPUT_DIR / "category_stats.json").write_text(json.dumps(cat_stats, indent=2))
    print(f"\nCategory stats:")
    for cat, count in cat_stats.items():
        print(f"  {cat}: {count}")


if __name__ == "__main__":
    main()
