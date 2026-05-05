#!/usr/bin/env python3
"""Find and remove duplicate RTL files using AST-normalized comparison.

Two levels of dedup:
  1. Exact: formatted code hash (identical after Verible formatting)
  2. Normalized: AST with identifiers replaced → structural duplicates
     (same logic, different variable/module names)

Usage:
    uv run scripts/dedup.py           # report only
    uv run scripts/dedup.py --remove  # remove duplicates, keep first occurrence
"""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import pyslang

CLEAN_DIR = Path("data/clean")


def normalize_ast(code: str) -> str | None:
    """Parse RTL, replace all identifiers with sequential placeholders, return canonical JSON."""
    counter = [0]
    id_map = {}

    def norm_id(name):
        if name not in id_map:
            id_map[name] = f"ID{counter[0]}"
            counter[0] += 1
        return id_map[name]

    def visit(node):
        if isinstance(node, dict):
            result = {}
            for k, v in node.items():
                if k == "trivia":
                    continue
                if k == "text" and isinstance(v, str):
                    kind = node.get("kind", "")
                    if kind in ("Identifier", "IdentifierName", "IdentifierToken"):
                        result[k] = norm_id(v)
                    else:
                        result[k] = v
                else:
                    result[k] = visit(v)
            return result
        elif isinstance(node, list):
            return [visit(item) for item in node]
        return node

    try:
        tree = pyslang.SyntaxTree.fromText(code)
        return json.dumps(visit(json.loads(tree.root.to_json())), sort_keys=True)
    except Exception:
        return None


def main():
    do_remove = "--remove" in sys.argv

    # Collect all .v files
    v_files = []
    for batch_dir in sorted(CLEAN_DIR.iterdir()):
        if not batch_dir.is_dir() or batch_dir.name.startswith("_"):
            continue
        for v_file in sorted(batch_dir.glob("*.v")):
            v_files.append(v_file)

    print(f"Scanning {len(v_files)} RTL files...")

    # Pass 1: exact dedup
    exact_groups = defaultdict(list)
    for vf in v_files:
        code = vf.read_text()
        exact_groups[hash(code)].append(vf)

    exact_dup_count = sum(len(g) - 1 for g in exact_groups.values() if len(g) > 1)

    # Pass 2: AST-normalized dedup (among non-exact-dup leaders)
    norm_groups = defaultdict(list)
    leaders = [g[0] for g in exact_groups.values()]
    for vf in leaders:
        code = vf.read_text()
        norm = normalize_ast(code)
        key = norm if norm else f"__parse_fail__{vf}"
        norm_groups[key].append(vf)

    norm_dup_count = sum(len(g) - 1 for g in norm_groups.values() if len(g) > 1)

    # Report
    print(f"\n=== Dedup Report ===")
    print(f"Total files:    {len(v_files)}")
    print(f"Exact dupes:    {exact_dup_count}")
    print(f"AST-normalized dupes (beyond exact): {norm_dup_count}")
    print(f"Total to remove: {exact_dup_count + norm_dup_count}")

    # Show AST-normalized duplicate groups (more interesting)
    print(f"\n=== AST-Normalized Duplicate Groups (top 20) ===")
    sorted_groups = sorted(
        [g for g in norm_groups.values() if len(g) > 1],
        key=lambda g: -len(g),
    )
    for group in sorted_groups[:20]:
        print(f"\n  Group ({len(group)} files):")
        for vf in group[:5]:
            print(f"    {vf.relative_to(CLEAN_DIR)}")
        if len(group) > 5:
            print(f"    ... and {len(group) - 5} more")

    if not do_remove:
        print(f"\nRun with --remove to delete duplicates (keep first in each group).")
        return

    # Remove duplicates
    to_remove = set()
    for g in exact_groups.values():
        to_remove.update(g[1:])  # keep first
    for g in norm_groups.values():
        to_remove.update(g[1:])  # keep first

    removed = 0
    for vf in to_remove:
        txt_file = vf.with_suffix(".txt")
        vf.unlink()
        if txt_file.exists():
            txt_file.unlink()
        removed += 1

    print(f"\nRemoved {removed} duplicate files.")
    print(f"Remaining: {len(v_files) - removed}")


if __name__ == "__main__":
    main()
