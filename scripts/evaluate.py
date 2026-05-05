#!/usr/bin/env python3
"""Evaluate IR models on the NL->RTL benchmark.

Usage:
    HF_HUB_OFFLINE=1 uv run scripts/evaluate.py [options] [model1 model2 ...]

Examples:
    # All models, all datasets
    HF_HUB_OFFLINE=1 uv run scripts/evaluate.py

    # Specific models
    HF_HUB_OFFLINE=1 uv run scripts/evaluate.py voyageai/voyage-4-nano Qwen/Qwen3-Embedding-0.6B

    # Specific datasets
    HF_HUB_OFFLINE=1 uv run scripts/evaluate.py -d original normalized hard_alu

    # Quick test
    HF_HUB_OFFLINE=1 uv run scripts/evaluate.py --test 200 voyageai/voyage-4-nano
"""

import gc
import json
import os
from pathlib import Path

import torch
from sentence_transformers import SentenceTransformer
from sentence_transformers.sentence_transformer.evaluation import (
    InformationRetrievalEvaluator,
)

DATA_DIR = Path("data/ir")
RESULTS_DIR = Path("results")

MODELS = [
    "voyageai/voyage-4-nano",
    "Qwen/Qwen3-Embedding-0.6B",
    "Qwen/Qwen3-Embedding-4B",
    "jinaai/jina-embeddings-v4-vllm-code",
]

DATASETS = ["original", "normalized"]


def discover_datasets():
    """Return list of all available dataset names, including hard_* categories."""
    datasets = [d for d in DATASETS if (DATA_DIR / d).exists()]
    for d in sorted(DATA_DIR.iterdir()):
        if d.is_dir() and d.name.startswith("hard_") and (d / "queries.json").exists():
            datasets.append(d.name)
    return datasets

METRICS = [
    "recall@1",
    "recall@5",
    "recall@10",
    "recall@20",
    "ndcg@1",
    "ndcg@5",
    "ndcg@10",
    "ndcg@20",
    "mrr@10",
]

DISPLAY_NAMES = {m: m.capitalize() for m in METRICS}
DISPLAY_NAMES.update({f"ndcg@{k}": f"NDCG@{k}" for k in [1, 5, 10, 20]})


def load_dataset(name: str, limit: int = 0):
    ds_dir = DATA_DIR / name
    queries = json.loads((ds_dir / "queries.json").read_text())
    corpus = json.loads((ds_dir / "corpus.json").read_text())
    relevant_docs_raw = json.loads((ds_dir / "relevant_docs.json").read_text())
    relevant_docs = {k: set(v) for k, v in relevant_docs_raw.items()}

    if limit > 0:
        q_items = list(queries.items())[:limit]
        queries = dict(q_items)
        relevant_docs = {k: relevant_docs[k] for k in queries if k in relevant_docs}
        c_ids = set()
        for v in relevant_docs.values():
            c_ids.update(v)
        corpus = {k: corpus[k] for k in c_ids}

    return queries, corpus, relevant_docs


def cleanup():
    """Release GPU memory and run garbage collection."""
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        torch.cuda.synchronize()


@torch.no_grad()
def evaluate_one(model_name: str, dataset_name: str, output_dir: Path, limit: int = 0) -> dict:
    """Evaluate one model on one dataset, return metrics dict."""
    queries, corpus, relevant_docs = load_dataset(dataset_name, limit=limit)

    offline = os.environ.get("HF_HUB_OFFLINE", "0") == "1"
    model = SentenceTransformer(
        model_name,
        trust_remote_code=True,
        model_kwargs={
            "attn_implementation": "flash_attention_2",
            # "torch_dtype": "bfloat16",
        },
        local_files_only=offline,
    )

    evaluator = InformationRetrievalEvaluator(
        queries=queries,
        corpus=corpus,
        relevant_docs=relevant_docs,
        ndcg_at_k=[1, 5, 10, 20],
        accuracy_at_k=[1],
        precision_recall_at_k=[1, 5, 10, 20],
        mrr_at_k=[10],
        name=f"{model_name.replace('/', '_')}_{dataset_name}",
        show_progress_bar=True,
        batch_size=16,
    )

    results = evaluator(model, output_path=str(output_dir))

    # Explicit cleanup
    del model
    cleanup()

    return results


def _get_metric(all_results: dict, model: str, dataset: str, metric: str):
    """Look up a metric value matching '{sanitized_model}_cosine_{metric}'."""
    results = all_results.get(f"{model}/{dataset}", {})
    prefix = model.replace("/", "_") + f"_{dataset}_cosine_{metric}"
    return results.get(prefix)


def print_table(all_results: dict, models: list[str], datasets: list[str]):
    short_names = [m.split("/")[-1] for m in models]
    col_w = max(max(len(n) for n in short_names), 16)
    ds_w = max(max(len(d) for d in datasets), 10)
    metric_w = 12

    sep = (
        "+"
        + "-" * (ds_w + metric_w + 3)
        + ("+" + "-" * (col_w + 2)) * len(models)
        + "+"
    )

    print(f"\n{'=' * 80}")
    print("EVALUATION RESULTS SUMMARY")
    print(f"{'=' * 80}")

    for ds in datasets:
        print(f"\n--- {ds} ---")
        print(sep)
        header = f"| {'Metric':<{ds_w + metric_w + 2}}"
        for name in short_names:
            header += f" | {name:>{col_w}}"
        header += " |"
        print(header)
        print(sep)

        for metric in METRICS:
            display = DISPLAY_NAMES[metric]
            row = f"| {display:<{ds_w + metric_w + 2}}"
            for model in models:
                val = _get_metric(all_results, model, ds, metric)
                row += f" | {val:>{col_w}.4f}" if val is not None else f" | {'N/A':>{col_w}}"
            row += " |"
            print(row)
        print(sep)

    print()


def save_results(all_results: dict):
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    raw_path = RESULTS_DIR / "all_results.json"
    raw_path.write_text(json.dumps(all_results, indent=2, default=str))

    models = sorted({k.rsplit("/", 1)[0] for k in all_results if "/" in k})
    datasets = sorted({k.rsplit("/", 1)[1] for k in all_results if "/" in k})
    short_names = [m.split("/")[-1] for m in models]

    csv_path = RESULTS_DIR / "summary.csv"
    with open(csv_path, "w") as f:
        f.write("dataset,metric," + ",".join(short_names) + "\n")
        for ds in datasets:
            for metric in METRICS:
                display = DISPLAY_NAMES[metric]
                vals = []
                for model in models:
                    v = _get_metric(all_results, model, ds, metric)
                    vals.append(f"{v:.4f}" if v is not None else "")
                f.write(f"{ds},{display}," + ",".join(vals) + "\n")

    print(f"Raw results: {raw_path}")
    print(f"CSV summary: {csv_path}")


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Evaluate IR models on NL->RTL benchmark",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("models", nargs="*", help="Model names to evaluate (default: all)")
    parser.add_argument("-d", "--datasets", nargs="+", help="Datasets to evaluate (default: all). Use 'hard' as shorthand for all hard_* datasets.")
    parser.add_argument("--test", type=int, default=0, metavar="N", help="Use only first N queries for quick testing")
    parser.add_argument("--list", action="store_true", help="List available datasets and exit")
    args = parser.parse_args()

    all_available = discover_datasets()

    if args.list:
        print("Available datasets:\n")
        base = [d for d in all_available if not d.startswith("hard_")]
        hard = [d for d in all_available if d.startswith("hard_")]
        for ds in base:
            q = json.loads((DATA_DIR / ds / "queries.json").read_text())
            print(f"  {ds} ({len(q)} queries)")
        if hard:
            print(f"\n  Hard samples ({len(hard)} categories):")
            for ds in hard:
                q = json.loads((DATA_DIR / ds / "queries.json").read_text())
                label = ds.removeprefix("hard_")
                print(f"    {label:20s} ({len(q)} queries)")
        return

    models = args.models or MODELS
    # Resolve dataset args: "hard" expands to all hard_*
    if args.datasets:
        datasets = []
        for d in args.datasets:
            if d == "hard":
                datasets.extend(d2 for d2 in all_available if d2.startswith("hard_"))
            else:
                datasets.append(d)
    else:
        datasets = all_available
    # Validate dataset names
    unknown = set(datasets) - set(all_available)
    if unknown:
        parser.error(f"Unknown datasets: {', '.join(sorted(unknown))}. Available: {', '.join(all_available)}")

    limit = args.test

    if limit:
        print(f"[TEST MODE] Using first {limit} queries per dataset")

    all_results: dict = {}

    for model_name in models:
        for ds_name in datasets:
            label = f"{model_name}/{ds_name}"
            suffix = f"_test{limit}" if limit else ""
            output_dir = RESULTS_DIR / model_name.replace("/", "_") / f"{ds_name}{suffix}"
            output_dir.mkdir(parents=True, exist_ok=True)

            print(f"\n>>> {label}")
            try:
                results = evaluate_one(model_name, ds_name, output_dir, limit=limit)
                all_results[label] = results
                for metric in METRICS:
                    val = _get_metric(all_results, model_name, ds_name, metric)
                    if val is not None:
                        print(f"    {DISPLAY_NAMES[metric]}: {val:.4f}")
            except Exception as e:
                print(f"    ERROR: {e}")
                all_results[label] = {"error": str(e)}

    print_table(all_results, models, datasets)
    save_results(all_results)


if __name__ == "__main__":
    main()
