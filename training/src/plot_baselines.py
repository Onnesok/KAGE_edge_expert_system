"""Generate plots for baseline CV outputs (AE, VAE, MLP).

Reads baseline outputs from experiments/plots_baselines:
  <model>_cv_metrics.json
  <model>_cv_predictions.json

Writes plots in the same directory:
  <model>_cv_metrics_bars.png
  <model>_cv_window_metrics_bars.png
  <model>_cv_confusion_matrix.png
  <model>_cv_roc_curve.png
  <model>_cv_score_distribution.png
  <model>_cv_per_category_metrics.png

Usage:
  python -m src.plot_baselines --config config/temporal_config.yaml
  python -m src.plot_baselines --models ae vae mlp
"""

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np
import yaml
from sklearn.metrics import (  # noqa: E402
    confusion_matrix,
    precision_recall_fscore_support,
    roc_auc_score,
    roc_curve,
)


METRIC_KEYS = ("accuracy", "precision", "recall", "f1", "roc_auc")


def _best_threshold(y, prob, metric="balanced_accuracy"):
    y = np.asarray(y).astype(int)
    prob = np.asarray(prob, dtype=float)
    if len(np.unique(y)) < 2:
        return 0.5

    cands = np.unique(np.concatenate([[0.0, 1.0], prob]))
    best_t, best_s = 0.5, -1.0
    for t in cands:
        pred = (prob >= t).astype(int)
        if metric == "balanced_accuracy":
            tpr = ((pred == 1) & (y == 1)).sum() / max((y == 1).sum(), 1)
            tnr = ((pred == 0) & (y == 0)).sum() / max((y == 0).sum(), 1)
            s = 0.5 * (tpr + tnr)
        else:
            p, r, _f1, _ = precision_recall_fscore_support(
                y, pred, average="binary", zero_division=0
            )
            s = 2 * p * r / max(p + r, 1e-9)
        if s > best_s:
            best_s, best_t = float(s), float(t)
    return best_t


def _plot_metric_bars(cv, out_dir, model, level="video"):
    if level == "window":
        folds = cv.get("window_folds", [])
        mean = cv.get("window_mean", {})
        fname = f"{model}_cv_window_metrics_bars.png"
        title_lvl = "Window-Level"
    else:
        folds = cv.get("folds", [])
        mean = cv.get("mean", {})
        fname = f"{model}_cv_metrics_bars.png"
        title_lvl = "Video-Level"

    if not folds:
        return

    n = len(folds)
    x = np.arange(len(METRIC_KEYS))
    width = 0.8 / max(n, 1)
    fig, ax = plt.subplots(figsize=(9, 5))
    for i, f in enumerate(folds):
        vals = [f.get(k, np.nan) for k in METRIC_KEYS]
        ax.bar(x + i * width - 0.4 + width / 2, vals, width,
               label=f"Fold {i + 1}", alpha=0.85)

    means = [mean.get(k, np.nan) for k in METRIC_KEYS]
    for xi, mv in zip(x, means):
        if not np.isnan(mv):
            ax.hlines(mv, xi - 0.4, xi + 0.4, colors="black",
                      linestyles="--", lw=1.5)
            ax.text(xi, min(mv + 0.02, 1.02), f"{mv:.2f}",
                    ha="center", fontsize=9, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels([k.replace("roc_auc", "AUC").upper() for k in METRIC_KEYS])
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Score")
    ax.set_title(f"{model.upper()} {cv.get('k', 'k')}-Fold CV {title_lvl} Metrics")
    ax.legend(ncol=max(1, n), fontsize=8, loc="lower right")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / fname, dpi=150)
    plt.close(fig)


def _plot_pooled(preds, out_dir, model, threshold_metric):
    y = np.asarray(preds.get("y_true", []), dtype=int)
    prob = np.asarray(preds.get("y_prob", []), dtype=float)
    if len(y) == 0:
        return

    thr = _best_threshold(y, prob, threshold_metric)
    pred = (prob >= thr).astype(int)

    # Confusion matrix
    cm = confusion_matrix(y, pred, labels=[0, 1])
    fig, ax = plt.subplots(figsize=(5, 4))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks([0, 1]); ax.set_yticks([0, 1])
    ax.set_xticklabels(["Normal", "Anomaly"])
    ax.set_yticklabels(["Normal", "Anomaly"])
    ax.set_xlabel("Predicted")
    ax.set_ylabel("True")
    ax.set_title(f"{model.upper()} Pooled OOF Confusion Matrix")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(cm[i, j]), ha="center", va="center",
                    color="black", fontweight="bold")
    fig.colorbar(im)
    fig.tight_layout()
    fig.savefig(out_dir / f"{model}_cv_confusion_matrix.png", dpi=150)
    plt.close(fig)

    # ROC curve
    if len(np.unique(y)) > 1:
        auc = roc_auc_score(y, prob)
        fpr, tpr, _ = roc_curve(y, prob)
        fig, ax = plt.subplots(figsize=(5, 5))
        ax.plot(fpr, tpr, color="royalblue", lw=2, label=f"AUC = {auc:.3f}")
        ax.plot([0, 1], [0, 1], "k:", label="Random")
        ax.set_xlabel("False Positive Rate")
        ax.set_ylabel("True Positive Rate")
        ax.set_title(f"{model.upper()} Pooled OOF ROC Curve")
        ax.legend(loc="lower right")
        fig.tight_layout()
        fig.savefig(out_dir / f"{model}_cv_roc_curve.png", dpi=150)
        plt.close(fig)

    # Score distribution
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.hist(prob[y == 0], bins=20, alpha=0.6, label="Normal", color="royalblue")
    ax.hist(prob[y == 1], bins=20, alpha=0.6, label="Anomaly", color="tomato")
    ax.axvline(thr, color="k", ls="--", label=f"Threshold ({thr:.3f})")
    ax.set_xlabel("Mean Anomaly Score per Video")
    ax.set_ylabel("Count")
    ax.set_title(f"{model.upper()} Pooled OOF Score Distribution")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / f"{model}_cv_score_distribution.png", dpi=150)
    plt.close(fig)


def _plot_per_category(preds, out_dir, model, threshold_metric):
    y = np.asarray(preds.get("y_true", []), dtype=int)
    prob = np.asarray(preds.get("y_prob", []), dtype=float)
    cats = np.asarray(preds.get("category", []))
    if len(y) == 0 or len(cats) != len(y):
        return

    thr = _best_threshold(y, prob, threshold_metric)
    uniq = sorted(set(cats.tolist()))
    metrics = {"recall": [], "precision": [], "f1": [], "roc_auc": []}
    labels = []

    for c in uniq:
        m = cats == c
        yc = y[m]
        sc = prob[m]
        pred = (sc >= thr).astype(int)
        p, r, f1, _ = precision_recall_fscore_support(
            yc, pred, average="binary", zero_division=0
        )
        auc = roc_auc_score(yc, sc) if len(np.unique(yc)) > 1 else np.nan
        labels.append(c)
        metrics["recall"].append(float(r))
        metrics["precision"].append(float(p))
        metrics["f1"].append(float(f1))
        metrics["roc_auc"].append(float(auc) if not np.isnan(auc) else 0.0)

    if not labels:
        return

    keys = ["recall", "precision", "f1", "roc_auc"]
    x = np.arange(len(labels))
    width = 0.8 / len(keys)
    fig, ax = plt.subplots(figsize=(max(8, 1.6 * len(labels)), 5))
    for i, k in enumerate(keys):
        vals = metrics[k]
        ax.bar(x + i * width - 0.4 + width / 2, vals, width,
               label=("AUC" if k == "roc_auc" else k), alpha=0.85)
    ax.set_xticks(x)
    ax.set_xticklabels([c.replace("_", "\n") for c in labels], fontsize=8)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Score")
    ax.set_title(f"{model.upper()} Per-Category Metrics (Pooled OOF)")
    ax.legend(ncol=len(keys), fontsize=9, loc="lower right")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / f"{model}_cv_per_category_metrics.png", dpi=150)
    plt.close(fig)


def _plot_one_model(model, out_dir, threshold_metric):
    metrics_path = out_dir / f"{model}_cv_metrics.json"
    preds_path = out_dir / f"{model}_cv_predictions.json"
    if not metrics_path.exists() or not preds_path.exists():
        print(f"Skipping {model}: missing CV files.")
        return False

    with open(metrics_path, "r", encoding="utf-8") as fh:
        cv = json.load(fh)
    with open(preds_path, "r", encoding="utf-8") as fh:
        preds = json.load(fh)

    _plot_metric_bars(cv, out_dir, model, level="video")
    _plot_metric_bars(cv, out_dir, model, level="window")
    _plot_pooled(preds, out_dir, model, threshold_metric)
    _plot_per_category(preds, out_dir, model, threshold_metric)
    print(f"Generated baseline plots for {model} in {out_dir}")
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=str,
                        default="config/temporal_config.yaml")
    parser.add_argument("--models", nargs="*", default=None,
                        help="Optional subset: ae vae mlp")
    args = parser.parse_args()

    with open(args.config, "r", encoding="utf-8") as fh:
        config = yaml.safe_load(fh)

    out_dir = Path(config.get("logging", {}).get(
        "plots_dir", "experiments/plots_temporal")).parent / "plots_baselines"
    out_dir.mkdir(parents=True, exist_ok=True)

    models = args.models if args.models else ["ae", "vae", "mlp"]
    threshold_metric = config.get("validation", {}).get(
        "threshold_metric", "balanced_accuracy")

    any_done = False
    for m in models:
        any_done = _plot_one_model(m, out_dir, threshold_metric) or any_done

    if not any_done:
        raise FileNotFoundError(
            f"No baseline CV files found in {out_dir}. "
            "Run src.train_baselines with --cv first."
        )


if __name__ == "__main__":
    main()