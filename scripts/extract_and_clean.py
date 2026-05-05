#!/usr/bin/env python3
"""Extract and clean RTL data from CodeV SFT JSONL."""

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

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
    """Extract the first module name from RTL code."""
    m = re.search(r"module\s+(\w+)", code)
    return m.group(1) if m else None


def is_testbench(code: str) -> bool:
    """Check if code is a testbench."""
    # System task count
    sys_tasks = len(re.findall(
        r"\$(display|finish|monitor|dumpfile|dumpvars|fwrite|fopen|fclose|readmemh|readmemb|stime|time)",
        code,
    ))
    has_initial = bool(re.search(r"\binitial\b", code))

    # Module name suggests TB
    m = re.search(r"module\s+(\w+)", code)
    if m:
        name = m.group(1).lower()
        tb_name = "tb" in name or "test" in name or "checker" in name
    else:
        tb_name = False

    # Strong TB: system tasks + initial, or TB-named module with system tasks
    if sys_tasks >= 2 and has_initial:
        return True
    if sys_tasks >= 1 and tb_name and has_initial:
        return True
    if tb_name and has_initial and sys_tasks >= 1:
        return True

    return False


def is_gate_level(code: str) -> bool:
    """Check if code is gate-level / technology-mapped."""
    # Standard cell patterns
    gate_cells = re.findall(
        r"\b(AND\d*X\d|NAND\d*X\d|OR\d*X\d|NOR\d*X\d|INVX\d|BUF\d*X\d|"
        r"DFF\d*X\d|MUX\d*X\d|AOI\d*X\d|OAI\d*X\d|XOR\d*X\d|XNOR\d*X\d|"
        r"LATCH\d*X\d|PDK\w+)\b",
        code,
    )
    if len(gate_cells) >= 3:
        return True

    # Verilog built-in gate primitives used in structural style
    # Pattern: `and(out, a, b);` or `not(out, in);`
    primitives = r"\b(and|or|not|nand|nor|xor|xnor|buf|bufif[01]|notif[01])\s*\([^)]*\)\s*;"
    gate_prims = re.findall(primitives, code)
    if len(gate_prims) >= 3:
        return True

    # Instantiation-heavy with dot syntax for cells
    cell_insts = re.findall(r"\b\w+\s+\.\w+\s*\(", code)
    if len(cell_insts) >= 5:
        inst_names = re.findall(r"(\w+)\s+\.", code)
        cell_like = sum(1 for n in inst_names if re.match(r"[A-Z]+\d*X\d+", n))
        if cell_like >= 3:
            return True

    return False


def check_syntax(code: str) -> bool:
    """Check RTL code syntax using verible-verilog-syntax."""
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
    """Format RTL code using verible-verilog-format."""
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


def get_batch_dir(index: int) -> str:
    """Get the batch directory name for a given index."""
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
        "success": 0,
    }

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
                    f"fmt_fail={stats['format_fail']}"
                )

            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue

            prompt = d.get("prompt", "")
            response = d.get("response", "")

            # Extract RTL code
            code = extract_rtl_code(response)
            if code is None:
                stats["no_code_block"] += 1
                continue

            # Check for module
            top_module = extract_top_module(code)
            if top_module is None:
                stats["no_module"] += 1
                continue

            # Filter testbench
            if is_testbench(code):
                stats["testbench"] += 1
                continue

            # Filter gate-level
            if is_gate_level(code):
                stats["gate_level"] += 1
                continue

            # Syntax check
            if not check_syntax(code):
                stats["syntax_fail"] += 1
                continue

            # Format
            formatted = format_code(code)
            if formatted is None:
                stats["format_fail"] += 1
                continue

            # Save files using raw_idx (original line number)
            batch_dir = get_batch_dir(raw_idx)
            out_dir = Path(CLEAN_DIR) / batch_dir
            out_dir.mkdir(parents=True, exist_ok=True)

            fname = f"{raw_idx:05d}.{top_module}"
            txt_path = out_dir / f"{fname}.txt"
            v_path = out_dir / f"{fname}.v"

            txt_path.write_text(prompt)
            v_path.write_text(formatted)

            stats["success"] += 1

    # Save stats
    stats_path = Path(CLEAN_DIR) / "stats.json"
    stats_path.write_text(json.dumps(stats, indent=2))

    print("\n=== Final Stats ===")
    for k, v in stats.items():
        print(f"  {k}: {v}")
    print(f"\nTotal cleaned: {stats['success']}")


if __name__ == "__main__":
    main()
