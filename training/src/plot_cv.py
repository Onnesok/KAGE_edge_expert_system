"""
Generate thesis-grade plots from cross-validation outputs.

Reads:
  experiments/plots_temporal/cv_metrics.json      (per-fold + mean/std)
  experiments/plots_temporal/cv_predictions.json  (pooled out-of-fold, video-level)

Writes PNGs to the same plots dir:
  cv_metrics_bars.png        per-fold metric bars with mean line
  cv_confusion_matrix.png    pooled OOF confusion matrix (video-level)
  cv_roc_curve.png           pooled OOF ROC curve (every video predicted once)
  cv_score_distribution.png  pooled OOF anomaly-score histogram

Usage:
    python -m src.plot_cv --config config/temporal_config.yaml
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import yaml
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from sklearn.metrics import (confusion_matrix, roc_curve, roc_auc_score,
                             precision_recall_fscore_support, accuracy_score)

sys.path.append(str(Path(__file__).resolve().parent))
from utils.metrics import (binary_metrics, print_per_category_table)  # noqa: E402
from utils.plots import plot_full_suite  # noqa: E402


METRIC_KEYS = ('accuracy', 'precision', 'recall', 'f1', 'roc_auc')


def _best_threshold(y, prob, metric='f1'):
    """Pick the threshold (over observed scores) that maximises the metric.

    metric: 'f1' or 'balanced_accuracy'.
    """
    y = np.asarray(y)
    cands = np.unique(np.concatenate([[0.0, 1.0], prob]))
    best_t, best_s = 0.5, -1.0
    for t in cands:
        pred = (prob >= t).astype(int)
        if metric == 'balanced_accuracy':
            tpr = ((pred == 1) & (y == 1)).sum() / max((y == 1).sum(), 1)
            tnr = ((pred == 0) & (y == 0)).sum() / max((y == 0).sum(), 1)
            s = 0.5 * (tpr + tnr)
        else:
            _, _, s, _ = precision_recall_fscore_support(
                y, pred, average='binary', zero_division=0)
        if s > best_s:
            best_s, best_t = s, float(t)
    return best_t


def plot_metric_bars(cv, out_dir, level='video'):
    """Per-fold metric bars. level='video' or 'window'."""
    if level == 'window':
        folds = cv.get('window_folds')
        mean = cv.get('window_mean')
        fname = 'cv_window_metrics_bars.png'
        title_lvl = 'Window-Level'
    else:
        folds = cv['folds']
        mean = cv['mean']
        fname = 'cv_metrics_bars.png'
        title_lvl = 'Video-Level'
    if not folds:
        print(f"No {level}-level fold metrics found; skipping {fname}.")
        return
    n = len(folds)
    x = np.arange(len(METRIC_KEYS))
    width = 0.8 / n
    fig, ax = plt.subplots(figsize=(9, 5))
    for i, f in enumerate(folds):
        vals = [f[k] if f[k] is not None else np.nan for k in METRIC_KEYS]
        ax.bar(x + i * width - 0.4 + width / 2, vals, width,
               label=f'Fold {i + 1}', alpha=0.85)
    means = [mean[k] for k in METRIC_KEYS]
    for xi, mv in zip(x, means):
        ax.hlines(mv, xi - 0.4, xi + 0.4, colors='black',
                  linestyles='--', lw=1.5)
        ax.text(xi, mv + 0.02, f'{mv:.2f}', ha='center',
                fontsize=9, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels([k.replace('roc_auc', 'AUC').upper() for k in METRIC_KEYS])
    ax.set_ylim(0, 1.05)
    ax.set_ylabel('Score')
    ax.set_title(f"{cv['k']}-Fold CV {title_lvl} Metrics (dashed = mean)")
    ax.legend(ncol=n, fontsize=8, loc='lower right')
    ax.grid(axis='y', alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / fname, dpi=150)
    plt.close(fig)


def plot_pooled(preds_path, out_dir, level='video'):
    with open(preds_path) as fh:
        d = json.load(fh)
    if level == 'window':
        y = np.asarray(d.get('window_y_true', []), dtype=int)
        prob = np.asarray(d.get('window_y_prob', []), dtype=float)
        prefix = 'cv_window'
        lvl_txt = 'Window-Level'
        score_xlabel = 'Anomaly Score per Window'
    else:
        y = np.asarray(d.get('y_true', []), dtype=int)
        prob = np.asarray(d.get('y_prob', []), dtype=float)
        prefix = 'cv'
        lvl_txt = 'Video-Level'
        score_xlabel = 'Mean Anomaly Score per Video'
    if len(y) == 0:
        print(f"No pooled {level}-level predictions; skipping those plots.")
        return
    thr = _best_threshold(y, prob, d.get('threshold_metric', 'f1'))
    pred = (prob >= thr).astype(int)

    acc = accuracy_score(y, pred)
    pr, rc, f1, _ = precision_recall_fscore_support(
        y, pred, average='binary', zero_division=0)
    auc = roc_auc_score(y, prob) if len(np.unique(y)) > 1 else float('nan')
    print(f"Pooled OOF ({lvl_txt}, {len(y)} samples)  "
          f"thr={thr:.3f}  F1={f1:.3f}  AUC={auc:.3f}  "
          f"P={pr:.3f}  R={rc:.3f}  acc={acc:.3f}")

    # Confusion matrix
    cm = confusion_matrix(y, pred, labels=[0, 1])
    fig, ax = plt.subplots(figsize=(5, 4))
    im = ax.imshow(cm, cmap='Blues')
    ax.set_xticks([0, 1]); ax.set_yticks([0, 1])
    ax.set_xticklabels(['Normal', 'Anomaly'])
    ax.set_yticklabels(['Normal', 'Anomaly'])
    ax.set_xlabel('Predicted'); ax.set_ylabel('True')
    ax.set_title(f'Pooled OOF Confusion Matrix ({lvl_txt})')
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(cm[i, j]), ha='center', va='center',
                    color='black', fontweight='bold')
    fig.colorbar(im); fig.tight_layout()
    fig.savefig(out_dir / f'{prefix}_confusion_matrix.png', dpi=150)
    plt.close(fig)

    # ROC curve
    if len(np.unique(y)) > 1:
        fpr, tpr, _ = roc_curve(y, prob)
        fig, ax = plt.subplots(figsize=(5, 5))
        ax.plot(fpr, tpr, color='royalblue', lw=2, label=f'AUC = {auc:.3f}')
        ax.plot([0, 1], [0, 1], 'k:', label='Random')
        ax.set_xlabel('False Positive Rate'); ax.set_ylabel('True Positive Rate')
        ax.set_title(f'Pooled OOF ROC Curve ({lvl_txt})')
        ax.legend(loc='lower right')
        fig.tight_layout()
        fig.savefig(out_dir / f'{prefix}_roc_curve.png', dpi=150)
        plt.close(fig)

    # Score distribution
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.hist(prob[y == 0], bins=20, alpha=0.6, label='Normal', color='royalblue')
    ax.hist(prob[y == 1], bins=20, alpha=0.6, label='Anomaly', color='tomato')
    ax.axvline(thr, color='k', ls='--', label=f'Threshold ({thr:.3f})')
    ax.set_xlabel(score_xlabel); ax.set_ylabel('Count')
    ax.set_title(f'Pooled OOF Score Distribution ({lvl_txt})')
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / f'{prefix}_score_distribution.png', dpi=150)
    plt.close(fig)


def plot_pooled_per_category(preds_path, out_dir):
    """Per-anomaly-type metrics + rich plots from pooled OOF predictions.

    Every video is predicted exactly once across the folds, so this is the
    most trustworthy per-type breakdown. The decision threshold is the same
    pooled threshold used for the overall pooled report.
    """
    with open(preds_path) as fh:
        d = json.load(fh)
    y = np.asarray(d.get('y_true', []), dtype=int)
    prob = np.asarray(d.get('y_prob', []), dtype=float)
    cats = np.asarray(d.get('category', []))
    if len(y) == 0 or len(cats) != len(y):
        print("No per-category info in cv_predictions.json "
              "(re-run CV to regenerate); skipping per-type breakdown.")
        return
    thr = _best_threshold(y, prob, d.get('threshold_metric', 'f1'))

    per_cat = {}
    for cat in sorted(set(cats.tolist())):
        m = cats == cat
        per_cat[cat] = binary_metrics(y[m], prob[m], thr)

    print("\n" + "=" * 60)
    print("Per-anomaly-type metrics (pooled OOF, VIDEO-level)")
    print("=" * 60)
    print_per_category_table(per_cat)

    with open(out_dir / 'cv_per_category_metrics.json', 'w') as fh:
        json.dump({'threshold': thr, 'per_category': per_cat}, fh, indent=2)

    # Grouped bar chart per category.
    cats_list = list(per_cat.keys())
    keys = ['recall', 'precision', 'f1', 'roc_auc']
    x = np.arange(len(cats_list))
    width = 0.8 / len(keys)
    fig, ax = plt.subplots(figsize=(max(8, 1.6 * len(cats_list)), 5))
    for i, k in enumerate(keys):
        vals = [per_cat[c].get(k) if per_cat[c].get(k) is not None
                and not np.isnan(per_cat[c].get(k, np.nan)) else 0.0
                for c in cats_list]
        ax.bar(x + i * width - 0.4 + width / 2, vals, width,
               label=k.replace('roc_auc', 'AUC'), alpha=0.85)
    ax.set_xticks(x)
    ax.set_xticklabels([c.replace('_', '\n') for c in cats_list], fontsize=8)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel('Score')
    ax.set_title('Per-Anomaly-Type Metrics (Pooled OOF, Video-Level)')
    ax.legend(ncol=len(keys), fontsize=9, loc='lower right')
    ax.grid(axis='y', alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / 'cv_per_category_metrics.png', dpi=150)
    plt.close(fig)

    # Rich per-type plot suite at video-level (heatmaps, ROC/PR, boxes...).
    plot_full_suite(y, prob, cats, thr, out_dir, 'cv_video', 'Video-Level')

    # And at window-level if those predictions were stored.
    wy = np.asarray(d.get('window_y_true', []), dtype=int)
    wprob = np.asarray(d.get('window_y_prob', []), dtype=float)
    wcats = np.asarray(d.get('window_category', []))
    if len(wy) and len(wcats) == len(wy):
        wthr = _best_threshold(wy, wprob, d.get('threshold_metric', 'f1'))
        plot_full_suite(wy, wprob, wcats, wthr, out_dir,
                        'cv_window', 'Window-Level')
    print(f"Saved per-type breakdown + plot suite to {out_dir}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=str,
                        default="config/temporal_config.yaml")
    args = parser.parse_args()
    with open(args.config) as fh:
        config = yaml.safe_load(fh)
    out_dir = Path(config['logging'].get(
        'plots_dir', 'experiments/plots_temporal'))
    out_dir.mkdir(parents=True, exist_ok=True)

    cv_path = out_dir / 'cv_metrics.json'
    preds_path = out_dir / 'cv_predictions.json'
    if not cv_path.exists():
        raise FileNotFoundError(
            f"{cv_path} not found. Run: python -m src.train "
            f"--config {args.config} --cv 5")

    with open(cv_path) as fh:
        cv = json.load(fh)
    plot_metric_bars(cv, out_dir, level='video')
    plot_metric_bars(cv, out_dir, level='window')
    print(f"Saved metric-bar plots to {out_dir}")

    if preds_path.exists():
        plot_pooled(preds_path, out_dir, level='video')
        plot_pooled(preds_path, out_dir, level='window')
        plot_pooled_per_category(preds_path, out_dir)
        print(f"Saved pooled OOF plots (video + window) to {out_dir}")
    else:
        print(f"{preds_path} not found (re-run CV to generate pooled plots).")


if __name__ == "__main__":
    main()
