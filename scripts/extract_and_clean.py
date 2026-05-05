#!/usr/bin/env python3
"""Extract, clean, and deduplicate RTL data from CodeV SFT JSONL."""

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import pyslang

RAW_PATH = "data/raw/codev_r1_sft.jsonl"
CLEAN_DIR = "data/clean"
BATCH_SIZE = 10000


def extract_rtl_code(response: str) -> str | None:
    """Extract the first RTL code block from a response."""
    blocks = re.findall(r"```[^\n]*\n(.*?)```", response, re.DOTALL)
    if not blocks:
        return None
    code = blocks[0].strip()
    if not code:
        return None
    return code


def extract_top_module(code: str) -> str | None:
    m = re.search(r"module\s+(\w+)", code)
    return m.group(1) if m else None


def is_testbench(code: str) -> bool:
    sys_tasks = len(re.findall(
        r"\$(display|finish|monitor|dumpfile|dumpvars|fwrite|fopen|fclose|readmemh|readmemb|stime|time)",
        code,
    ))
    has_initial = bool(re.search(r"\binitial\b", code))

    m = re.search(r"module\s+(\w+)", code)
    if m:
        name = m.group(1).lower()
        tb_name = "tb" in name or "test" in name or "checker" in name
    else:
        tb_name = False

    if sys_tasks >= 2 and has_initial:
        return True
    if sys_tasks >= 1 and tb_name and has_initial:
        return True
    if tb_name and has_initial and sys_tasks >= 1:
        return True

    return False


def is_gate_level(code: str) -> bool:
    gate_cells = re.findall(
        r"\b(AND\d*X\d|NAND\d*X\d|OR\d*X\d|NOR\d*X\d|INVX\d|BUF\d*X\d|"
        r"DFF\d*X\d|MUX\d*X\d|AOI\d*X\d|OAI\d*X\d|XOR\d*X\d|XNOR\d*X\d|"
        r"LATCH\d*X\d|PDK\w+)\b",
        code,
    )
    if len(gate_cells) >= 3:
        return True

    primitives = r"\b(and|or|not|nand|nor|xor|xnor|buf|bufif[01]|notif[01])\s*\([^)]*\)\s*;"
    gate_prims = re.findall(primitives, code)
    if len(gate_prims) >= 3:
        return True

    cell_insts = re.findall(r"\b\w+\s+\.\w+\s*\(", code)
    if len(cell_insts) >= 5:
        inst_names = re.findall(r"(\w+)\s+\.", code)
        cell_like = sum(1 for n in inst_names if re.match(r"[A-Z]+\d*X\d+", n))
        if cell_like >= 3:
            return True

    return False


def check_syntax(code: str) -> bool:
    with tempfile.NamedTemporaryFile(mode="w", suffix=".v", delete=False) as f:
        f.write(code)
        f.flush()
        try:
            result = subprocess.run(
                ["verible-verilog-syntax", f.name],
                capture_output=True,
                text=True,
                timeout=10,
            )
            return result.returncode == 0
        except (subprocess.TimeoutExpired, Exception):
            return False
        finally:
            os.unlink(f.name)


def format_code(code: str) -> str | None:
    with tempfile.NamedTemporaryFile(mode="w", suffix=".v", delete=False) as f:
        f.write(code)
        f.flush()
        try:
            result = subprocess.run(
                ["verible-verilog-format", f.name],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                return result.stdout
            return None
        except (subprocess.TimeoutExpired, Exception):
            return None
        finally:
            os.unlink(f.name)


def normalize_ast(code: str) -> str | None:
    """Parse RTL and produce a canonical string with all identifiers replaced."""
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


def get_batch_dir(index: int) -> str:
    start = (index // BATCH_SIZE) * BATCH_SIZE
    end = start + BATCH_SIZE - 1
    return f"{start:05d}-{end:05d}"


def main():
    stats = {
        "total": 0,
        "no_code_block": 0,
        "no_module": 0,
        "testbench": 0,
        "gate_level": 0,
        "syntax_fail": 0,
        "format_fail": 0,
        "duplicate": 0,
        "success": 0,
    }

    seen_exact = set()
    seen_normalized = set()

    with open(RAW_PATH) as f:
        for raw_idx, line in enumerate(f):
            stats["total"] += 1

            if stats["total"] % 5000 == 0:
                print(
                    f"Processed {stats['total']}, "
                    f"success={stats['success']}, "
                    f"no_code={stats['no_code_block']}, "
                    f"no_mod={stats['no_module']}, "
                    f"tb={stats['testbench']}, "
                    f"gate={stats['gate_level']}, "
                    f"syntax_fail={stats['syntax_fail']}, "
                    f"dup={stats['duplicate']}"
                )

            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue

            prompt = d.get("prompt", "")
            response = d.get("response", "")

            code = extract_rtl_code(response)
            if code is None:
                stats["no_code_block"] += 1
                continue

            top_module = extract_top_module(code)
            if top_module is None:
                stats["no_module"] += 1
                continue

            if is_testbench(code):
                stats["testbench"] += 1
                continue

            if is_gate_level(code):
                stats["gate_level"] += 1
                continue

            if not check_syntax(code):
                stats["syntax_fail"] += 1
                continue

            formatted = format_code(code)
            if formatted is None:
                stats["format_fail"] += 1
                continue

            # Exact dedup
            exact_key = hash(formatted)
            if exact_key in seen_exact:
                stats["duplicate"] += 1
                continue
            seen_exact.add(exact_key)

            # AST-normalized dedup (identifier-agnostic)
            norm = normalize_ast(formatted)
            if norm is not None:
                norm_key = hash(norm)
                if norm_key in seen_normalized:
                    stats["duplicate"] += 1
                    continue
                seen_normalized.add(norm_key)

            # Write files
            batch_dir = get_batch_dir(raw_idx)
            out_dir = Path(CLEAN_DIR) / batch_dir
            out_dir.mkdir(parents=True, exist_ok=True)

            fname = f"{raw_idx:05d}.{top_module}"
            (out_dir / f"{fname}.txt").write_text(prompt)
            (out_dir / f"{fname}.v").write_text(formatted)

            stats["success"] += 1

    stats_path = Path(CLEAN_DIR) / "stats.json"
    stats_path.write_text(json.dumps(stats, indent=2))

    print("\n=== Final Stats ===")
    for k, v in stats.items():
        print(f"  {k}: {v}")
    print(f"\nTotal cleaned: {stats['success']}")


if __name__ == "__main__":
    main()
