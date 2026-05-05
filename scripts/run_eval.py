#!/usr/bin/env python3
"""Run all models, collect results, print summary table, and save."""

import json
import os
import sys
from pathlib import Path

from evaluate import DATASETS, MODELS, load_dataset

from sentence_transformers import SentenceTransformer
from sentence_transformers.sentence_transformer.evaluation import (
    InformationRetrievalEvaluator,
)

RESULTS_DIR = Path("results")
METRICS = [
    "Recall@1",
    "Recall@5",
    "Recall@10",
    "Recall@20",
    "NDCG@1",
    "NDCG@5",
    "NDCG@10",
    "NDCG@20",
    "MRR@10",
]


def run_one(model_name: str, dataset_name: str, output_dir: Path) -> dict:
    """Evaluate one model on one dataset, return metrics dict."""
    queries, corpus, relevant_docs = load_dataset(dataset_name)

    offline = os.environ.get("HF_HUB_OFFLINE", "0") == "1"
    model = SentenceTransformer(
        model_name,
        trust_remote_code=True,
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
        name=f"{model_name}_{dataset_name}",
        show_progress_bar=True,
    )

    return evaluator(model, output_path=str(output_dir))


def print_table(all_results: dict, models: list[str], datasets: list[str]):
    """Print a formatted comparison table."""
    # Header
    short_names = [m.split("/")[-1] for m in models]
    col_w = max(max(len(n) for n in short_names), 16)
    ds_w = max(max(len(d) for d in datasets), 10)
    metric_w = 12

    sep = "+" + "-" * (ds_w + metric_w + 3) + ("+" + "-" * (col_w + 2)) * len(models) + "+"

    print(f"\n{'=' * 80}")
    print("EVALUATION RESULTS SUMMARY")
    print(f"{'=' * 80}")

    for ds in datasets:
        # Dataset header
        print(f"\n--- {ds} ---")
        print(sep)
        header = f"| {'Metric':<{ds_w + metric_w + 2}}"
        for name in short_names:
            header += f" | {name:>{col_w}}"
        header += " |"
        print(header)
        print(sep)

        for metric in METRICS:
            key_suffix = metric.replace("@", "_at_k_")
            row = f"| {metric:<{ds_w + metric_w + 2}}"
            for model in models:
                val = all_results.get(f"{model}/{ds}", {}).get(key_suffix)
                if val is not None:
                    row += f" | {val:>{col_w}.4f}"
                else:
                    row += f" | {'N/A':>{col_w}}"
            row += " |"
            print(row)
        print(sep)

    print()


def save_results(all_results: dict):
    """Save raw results and a CSV summary."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    # Raw JSON
    raw_path = RESULTS_DIR / "all_results.json"
    raw_path.write_text(json.dumps(all_results, indent=2, default=str))

    # CSV summary
    csv_path = RESULTS_DIR / "summary.csv"
    models = sorted({k.rsplit("/", 1)[0] for k in all_results if "/" in k})
    datasets = sorted({k.rsplit("/", 1)[1] for k in all_results if "/" in k})
    short_names = [m.split("/")[-1] for m in models]

    with open(csv_path, "w") as f:
        f.write("dataset,metric," + ",".join(short_names) + "\n")
        for ds in datasets:
            for metric in METRICS:
                key_suffix = metric.replace("@", "_at_k_")
                vals = []
                for model in models:
                    v = all_results.get(f"{model}/{ds}", {}).get(key_suffix)
                    vals.append(f"{v:.4f}" if v is not None else "")
                f.write(f"{ds},{metric}," + ",".join(vals) + "\n")

    print(f"Raw results:   {raw_path}")
    print(f"CSV summary:   {csv_path}")


def main():
    models = sys.argv[1:] if len(sys.argv) > 1 else MODELS
    datasets = [d for d in DATASETS if (Path("data/ir") / d).exists()]

    all_results: dict = {}

    for model_name in models:
        for ds_name in datasets:
            label = f"{model_name}/{ds_name}"
            output_dir = RESULTS_DIR / model_name.replace("/", "_") / ds_name
            output_dir.mkdir(parents=True, exist_ok=True)

            print(f"\n>>> Evaluating {label} ...")
            try:
                results = run_one(model_name, ds_name, output_dir)
                all_results[label] = results
            except Exception as e:
                print(f"    ERROR: {e}")
                all_results[label] = {"error": str(e)}

    print_table(all_results, models, datasets)
    save_results(all_results)


if __name__ == "__main__":
    main()
