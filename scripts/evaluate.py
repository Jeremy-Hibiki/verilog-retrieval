#!/usr/bin/env python3
"""Evaluate IR models on the NL->RTL benchmark."""

import json
import os
import sys
from pathlib import Path

from sentence_transformers import SentenceTransformer
from sentence_transformers.sentence_transformer.evaluation import InformationRetrievalEvaluator

DATA_DIR = Path("data/ir")

MODELS = [
    "voyageai/voyage-4-nano",
    "Qwen/Qwen3-Embedding-0.6B",
    "Qwen/Qwen3-Embedding-4B",
    "jinaai/jina-embeddings-v4-vllm-code",
]

DATASETS = ["original", "normalized", "hard_samples"]


def load_dataset(name: str):
    """Load an IR dataset."""
    ds_dir = DATA_DIR / name
    queries = json.loads((ds_dir / "queries.json").read_text())
    corpus = json.loads((ds_dir / "corpus.json").read_text())
    relevant_docs_raw = json.loads((ds_dir / "relevant_docs.json").read_text())
    relevant_docs = {k: set(v) for k, v in relevant_docs_raw.items()}
    return queries, corpus, relevant_docs


def evaluate_model(model_name: str, dataset_name: str, output_dir: Path):
    """Evaluate a single model on a single dataset."""
    print(f"\n{'='*60}")
    print(f"Model: {model_name}")
    print(f"Dataset: {dataset_name}")
    print(f"{'='*60}")

    queries, corpus, relevant_docs = load_dataset(dataset_name)

    print(f"  Queries: {len(queries)}, Corpus: {len(corpus)}")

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

    results = evaluator(model, output_path=str(output_dir))

    print(f"\n  Results for {model_name} on {dataset_name}:")
    for key in sorted(results.keys()):
        if any(metric in key for metric in ["Recall", "NDCG", "MRR"]):
            print(f"    {key}: {results[key]:.4f}")

    return results


def main():
    model_list = sys.argv[1:] if len(sys.argv) > 1 else MODELS
    datasets = DATASETS

    all_results = {}

    for model_name in model_list:
        for ds_name in datasets:
            ds_dir = DATA_DIR / ds_name
            if not ds_dir.exists():
                print(f"Dataset {ds_name} not found, skipping.")
                continue

            output_dir = Path("results") / model_name.replace("/", "_") / ds_name
            output_dir.mkdir(parents=True, exist_ok=True)

            try:
                results = evaluate_model(model_name, ds_name, output_dir)
                all_results[f"{model_name}/{ds_name}"] = results
            except Exception as e:
                print(f"Error evaluating {model_name} on {ds_name}: {e}")
                all_results[f"{model_name}/{ds_name}"] = {"error": str(e)}

    # Save combined results
    results_path = Path("results") / "all_results.json"
    results_path.write_text(json.dumps(all_results, indent=2, default=str))
    print(f"\nAll results saved to {results_path}")


if __name__ == "__main__":
    main()
