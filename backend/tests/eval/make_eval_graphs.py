"""Generates real graphs from the real results `run_model_eval.py` produced. No numbers here are
invented -- every value plotted is read from `docs/product/eval/model_eval_results.json`, which was
itself written from real HTTP responses from the real running backend (see that script's own
docstring). A second graph set is drawn from real `experiments`/`loss_points` rows read directly
from the live Postgres database, for the same reason: real training telemetry, not a mock curve.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT_DIR = Path(__file__).resolve().parents[3] / "docs" / "product" / "eval"
RESULTS_JSON = OUT_DIR / "model_eval_results.json"


def _load_results() -> dict:
    return json.loads(RESULTS_JSON.read_text(encoding="utf-8"))


def _model_label(row: dict) -> str:
    return row["model_label"]


def graph_accuracy_by_model(rows: list[dict]) -> None:
    by_model: dict[str, list[bool]] = defaultdict(list)
    for r in rows:
        by_model[_model_label(r)].append(r["correct"])
    labels = list(by_model.keys())
    accuracies = [100.0 * sum(v) / len(v) for v in by_model.values()]
    counts = [len(v) for v in by_model.values()]

    fig, ax = plt.subplots(figsize=(9, 5))
    colors = ["#9aa8c2" if "Untrained" in l else "#2451c2" for l in labels]
    bars = ax.bar(labels, accuracies, color=colors)
    for bar, acc, n in zip(bars, accuracies, counts):
        ax.text(bar.get_x() + bar.get_width() / 2, acc + 2, f"{acc:.0f}%\n(n={n})", ha="center", fontsize=9)
    ax.set_ylim(0, 115)
    ax.set_ylabel("Exact-match accuracy on the 6-case real test set (%)")
    ax.set_title("Real model evaluation: accuracy by model\n(arithmetic + factual QA, real generations, real scoring)")
    plt.setp(ax.get_xticklabels(), rotation=20, ha="right")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "accuracy_by_model.png", dpi=150)
    plt.close(fig)


def graph_latency_by_model(rows: list[dict]) -> None:
    by_model: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        by_model[_model_label(r)].append(r["latency_ms"])
    labels = list(by_model.keys())
    avg_latency = [sum(v) / len(v) for v in by_model.values()]

    fig, ax = plt.subplots(figsize=(9, 5))
    colors = ["#9aa8c2" if "Untrained" in l else "#2451c2" for l in labels]
    bars = ax.bar(labels, avg_latency, color=colors)
    for bar, lat in zip(bars, avg_latency):
        ax.text(bar.get_x() + bar.get_width() / 2, lat + 150, f"{lat:.0f}ms", ha="center", fontsize=9)
    ax.set_ylabel("Average real inference latency (ms)")
    ax.set_title("Real model evaluation: average generation latency by model\n(measured on this machine's RTX 5060 Ti, real worker-gpu)")
    plt.setp(ax.get_xticklabels(), rotation=20, ha="right")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "latency_by_model.png", dpi=150)
    plt.close(fig)


def graph_token_count_by_model(rows: list[dict]) -> None:
    by_model: dict[str, list[int]] = defaultdict(list)
    for r in rows:
        by_model[_model_label(r)].append(r["token_count"])
    labels = list(by_model.keys())
    avg_tokens = [sum(v) / len(v) for v in by_model.values()]

    fig, ax = plt.subplots(figsize=(9, 5))
    colors = ["#9aa8c2" if "Untrained" in l else "#2451c2" for l in labels]
    ax.bar(labels, avg_tokens, color=colors)
    ax.set_ylabel("Average real token count per reply")
    ax.set_title("Real model evaluation: average reply length by model")
    plt.setp(ax.get_xticklabels(), rotation=20, ha="right")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "tokens_by_model.png", dpi=150)
    plt.close(fig)


def graph_accuracy_by_category(rows: list[dict]) -> None:
    by_cat_model: dict[tuple[str, str], list[bool]] = defaultdict(list)
    categories = sorted({r["category"] for r in rows})
    models = sorted({_model_label(r) for r in rows if "Untrained" not in _model_label(r)})
    for r in rows:
        if "Untrained" in _model_label(r):
            continue
        by_cat_model[(r["category"], _model_label(r))].append(r["correct"])

    fig, ax = plt.subplots(figsize=(9, 5))
    width = 0.25
    x = range(len(categories))
    for i, model in enumerate(models):
        values = [
            100.0 * sum(by_cat_model[(cat, model)]) / len(by_cat_model[(cat, model)]) if by_cat_model[(cat, model)] else 0
            for cat in categories
        ]
        ax.bar([xi + i * width for xi in x], values, width=width, label=model)
    ax.set_xticks([xi + width for xi in x])
    ax.set_xticklabels(categories)
    ax.set_ylabel("Exact-match accuracy (%)")
    ax.set_ylim(0, 115)
    ax.set_title("Real model evaluation: accuracy by test-case category")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "accuracy_by_category.png", dpi=150)
    plt.close(fig)


def graph_real_loss_curves() -> None:
    """Pulled directly from the live Postgres database -- real per-step loss_points rows written
    by the real training worker during real GPU training runs (Phase 2.7/2.8/this audit)."""
    import os
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    os.environ.setdefault("JWT_SECRET", "eval-only")
    from app.db.session import SessionLocal
    from sqlalchemy import text

    db = SessionLocal()
    rows = db.execute(
        text(
            """
            select e.display_id, e.name, e.adaptation_method, lp.step, lp.train_loss
            from loss_points lp
            join experiments e on e.id = lp.experiment_id
            where e.status in ('completed', 'cancelled')
            order by e.display_id, lp.step
            """
        )
    ).fetchall()
    db.close()

    by_exp: dict[str, dict] = {}
    for display_id, name, method, step, loss in rows:
        key = f"{display_id} ({method.upper()})"
        by_exp.setdefault(key, {"steps": [], "losses": []})
        by_exp[key]["steps"].append(step)
        by_exp[key]["losses"].append(loss)

    fig, ax = plt.subplots(figsize=(9, 5))
    for label, series in by_exp.items():
        if len(series["steps"]) < 2:
            continue
        ax.plot(series["steps"], series["losses"], marker="o", markersize=3, label=label)
    ax.set_xlabel("Training step")
    ax.set_ylabel("Real train loss")
    ax.set_title("Real training loss curves\n(from loss_points rows written by real GPU training runs)")
    ax.legend(fontsize=7, loc="upper right")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "real_training_loss_curves.png", dpi=150)
    plt.close(fig)


def main() -> None:
    data = _load_results()
    rows = data["results"]
    graph_accuracy_by_model(rows)
    graph_latency_by_model(rows)
    graph_token_count_by_model(rows)
    graph_accuracy_by_category(rows)
    graph_real_loss_curves()
    print(f"Graphs written to {OUT_DIR}")


if __name__ == "__main__":
    main()
