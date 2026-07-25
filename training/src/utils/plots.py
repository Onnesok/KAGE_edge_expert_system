"""
Rich, thesis-grade plotting helpers shared by `evaluate.py` and `plot_cv.py`.

All functions take aligned arrays:
    y_true : (N,) 0/1 ground-truth labels
    y_prob : (N,) anomaly probabilities in [0, 1]
    cats   : (N,) anomaly-category string per sample (its normal + anomaly
             clips share the same category)
    threshold : decision threshold

and write a PNG to ``out_dir``. ``prefix`` namespaces the files (e.g. ``cv``
for cross-validation, ``eval`` for the single-model test split) and
``level_txt`` is a human label such as ``"Video-Level"``.
"""

from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from sklearn.metrics import (confusion_matrix, roc_curve, roc_auc_score,
                             precision_recall_curve, average_precision_score)

from utils.metrics import binary_metrics, REPORT_KEYS


def _categories(cats):
    return sorted(set(np.asarray(cats).tolist()))


def _grid_shape(n):
    cols = int(np.ceil(np.sqrt(n)))
    rows = int(np.ceil(n / cols))
    return rows, cols


# --------------------------------------------------------------------- #
# 1. Per-type confusion-matrix heatmap grid  ("heatmap of all types")
# --------------------------------------------------------------------- #
def plot_per_category_confusion_grid(y_true, y_prob, cats, threshold,
                                     out_dir, prefix, level_txt):
    """One small confusion-matrix heatmap per anomaly type, in a grid."""
    cats = np.asarray(cats)
    y_true = np.asarray(y_true).astype(int)
    pred = (np.asarray(y_prob) >= threshold).astype(int)
    names = _categories(cats)
    if not names:
        return
    rows, cols = _grid_shape(len(names))
    fig, axes = plt.subplots(rows, cols, figsize=(3.1 * cols, 2.9 * rows))
    axes = np.atleast_1d(axes).ravel()
    for ax, cat in zip(axes, names):
        m = cats == cat
        cm = confusion_matrix(y_true[m], pred[m], labels=[0, 1])
        im = ax.imshow(cm, cmap='Blues', vmin=0)
        ax.set_xticks([0, 1]); ax.set_yticks([0, 1])
        ax.set_xticklabels(['N', 'A'], fontsize=8)
        ax.set_yticklabels(['N', 'A'], fontsize=8)
        ax.set_xlabel('Pred', fontsize=8); ax.set_ylabel('True', fontsize=8)
        ax.set_title(cat.replace('_', ' '), fontsize=9)
        thresh = cm.max() / 2 if cm.max() else 0.5
        for i in range(2):
            for j in range(2):
                ax.text(j, i, str(cm[i, j]), ha='center', va='center',
                        fontsize=9, fontweight='bold',
                        color='white' if cm[i, j] > thresh else 'black')
    for ax in axes[len(names):]:
        ax.axis('off')
    fig.suptitle(f'Per-Anomaly-Type Confusion Matrices ({level_txt})',
                 fontsize=12)
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    fig.savefig(out_dir / f'{prefix}_per_category_confusion_grid.png', dpi=150)
    plt.close(fig)


# --------------------------------------------------------------------- #
# 2. Per-type metrics heatmap  (categories x metrics)
# --------------------------------------------------------------------- #
def plot_per_category_metrics_heatmap(y_true, y_prob, cats, threshold,
                                      out_dir, prefix, level_txt):
    """Heatmap with one row per anomaly type and one column per metric."""
    cats = np.asarray(cats)
    y_true = np.asarray(y_true).astype(int)
    y_prob = np.asarray(y_prob, dtype=float)
    names = _categories(cats)
    if not names:
        return
    metric_cols = ['recall', 'specificity', 'precision', 'f1',
                   'balanced_accuracy', 'mcc', 'roc_auc', 'pr_auc',
                   'accuracy']
    mat = np.full((len(names), len(metric_cols)), np.nan)
    for r, cat in enumerate(names):
        m = cats == cat
        mm = binary_metrics(y_true[m], y_prob[m], threshold)
        for c, key in enumerate(metric_cols):
            v = mm.get(key)
            mat[r, c] = np.nan if v is None else v

    cmap = LinearSegmentedColormap.from_list(
        'rg', ['#d73027', '#fee08b', '#1a9850'])
    fig, ax = plt.subplots(figsize=(1.05 * len(metric_cols) + 2,
                                    0.55 * len(names) + 2))
    im = ax.imshow(mat, cmap=cmap, vmin=0, vmax=1, aspect='auto')
    ax.set_xticks(range(len(metric_cols)))
    ax.set_xticklabels([c.replace('roc_auc', 'AUC').replace('pr_auc', 'PR-AUC')
                        .replace('balanced_accuracy', 'bal-acc')
                        for c in metric_cols], rotation=35, ha='right',
                       fontsize=9)
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels([n.replace('_', ' ') for n in names], fontsize=9)
    for r in range(len(names)):
        for c in range(len(metric_cols)):
            v = mat[r, c]
            txt = 'n/a' if np.isnan(v) else f'{v:.2f}'
            ax.text(c, r, txt, ha='center', va='center', fontsize=8,
                    color='black')
    ax.set_title(f'Per-Anomaly-Type Metric Heatmap ({level_txt})',
                 fontsize=12)
    fig.colorbar(im, ax=ax, fraction=0.025, pad=0.02)
    fig.tight_layout()
    fig.savefig(out_dir / f'{prefix}_per_category_heatmap.png', dpi=150)
    plt.close(fig)


# --------------------------------------------------------------------- #
# 3. Per-type ROC overlay
# --------------------------------------------------------------------- #
def plot_per_category_roc(y_true, y_prob, cats, out_dir, prefix, level_txt):
    cats = np.asarray(cats)
    y_true = np.asarray(y_true).astype(int)
    y_prob = np.asarray(y_prob, dtype=float)
    names = _categories(cats)
    fig, ax = plt.subplots(figsize=(6, 6))
    drew = False
    for cat in names:
        m = cats == cat
        if len(np.unique(y_true[m])) < 2:
            continue
        fpr, tpr, _ = roc_curve(y_true[m], y_prob[m])
        auc = roc_auc_score(y_true[m], y_prob[m])
        ax.plot(fpr, tpr, lw=1.8,
                label=f'{cat.replace("_", " ")} ({auc:.3f})')
        drew = True
    if not drew:
        plt.close(fig)
        return
    ax.plot([0, 1], [0, 1], 'k:', label='Random')
    ax.set_xlabel('False Positive Rate'); ax.set_ylabel('True Positive Rate')
    ax.set_title(f'ROC by Anomaly Type ({level_txt})')
    ax.legend(fontsize=8, loc='lower right')
    fig.tight_layout()
    fig.savefig(out_dir / f'{prefix}_per_category_roc.png', dpi=150)
    plt.close(fig)


# --------------------------------------------------------------------- #
# 4. Per-type Precision-Recall overlay
# --------------------------------------------------------------------- #
def plot_per_category_pr(y_true, y_prob, cats, out_dir, prefix, level_txt):
    cats = np.asarray(cats)
    y_true = np.asarray(y_true).astype(int)
    y_prob = np.asarray(y_prob, dtype=float)
    names = _categories(cats)
    fig, ax = plt.subplots(figsize=(6, 6))
    drew = False
    for cat in names:
        m = cats == cat
        if len(np.unique(y_true[m])) < 2:
            continue
        prec, rec, _ = precision_recall_curve(y_true[m], y_prob[m])
        ap = average_precision_score(y_true[m], y_prob[m])
        ax.plot(rec, prec, lw=1.8,
                label=f'{cat.replace("_", " ")} ({ap:.3f})')
        drew = True
    if not drew:
        plt.close(fig)
        return
    ax.set_xlabel('Recall'); ax.set_ylabel('Precision')
    ax.set_ylim(0, 1.02)
    ax.set_title(f'Precision-Recall by Anomaly Type ({level_txt})')
    ax.legend(fontsize=8, loc='lower left')
    fig.tight_layout()
    fig.savefig(out_dir / f'{prefix}_per_category_pr.png', dpi=150)
    plt.close(fig)


# --------------------------------------------------------------------- #
# 5. Per-type score distribution (box plot, normal vs anomaly)
# --------------------------------------------------------------------- #
def plot_per_category_score_box(y_true, y_prob, cats, threshold,
                                out_dir, prefix, level_txt):
    """Boxplot of anomaly scores per type, split into normal vs anomaly."""
    cats = np.asarray(cats)
    y_true = np.asarray(y_true).astype(int)
    y_prob = np.asarray(y_prob, dtype=float)
    names = _categories(cats)
    if not names:
        return
    fig, ax = plt.subplots(figsize=(max(8, 1.5 * len(names)), 5))
    positions, tick_pos, tick_lab = [], [], []
    normal_data, anom_data = [], []
    for i, cat in enumerate(names):
        m = cats == cat
        normal_data.append(y_prob[m & (y_true == 0)])
        anom_data.append(y_prob[m & (y_true == 1)])
        tick_pos.append(i * 2.5 + 0.5)
        tick_lab.append(cat.replace('_', '\n'))

    for i in range(len(names)):
        p0, p1 = i * 2.5, i * 2.5 + 1.0
        if len(normal_data[i]):
            b0 = ax.boxplot(normal_data[i], positions=[p0], widths=0.8,
                            patch_artist=True, showfliers=False)
            for box in b0['boxes']:
                box.set_facecolor('royalblue'); box.set_alpha(0.6)
        if len(anom_data[i]):
            b1 = ax.boxplot(anom_data[i], positions=[p1], widths=0.8,
                            patch_artist=True, showfliers=False)
            for box in b1['boxes']:
                box.set_facecolor('tomato'); box.set_alpha(0.6)
    ax.axhline(threshold, color='k', ls='--', lw=1,
               label=f'Threshold ({threshold:.3f})')
    ax.set_xticks(tick_pos); ax.set_xticklabels(tick_lab, fontsize=8)
    ax.set_ylabel('Anomaly Score'); ax.set_ylim(-0.02, 1.02)
    ax.set_title(f'Score Distribution by Anomaly Type ({level_txt})')
    handles = [plt.Rectangle((0, 0), 1, 1, fc='royalblue', alpha=0.6),
               plt.Rectangle((0, 0), 1, 1, fc='tomato', alpha=0.6)]
    ax.legend(handles + [plt.Line2D([0], [0], color='k', ls='--')],
              ['Normal', 'Anomaly', f'Threshold ({threshold:.3f})'],
              fontsize=8, loc='center right')
    fig.tight_layout()
    fig.savefig(out_dir / f'{prefix}_per_category_score_box.png', dpi=150)
    plt.close(fig)


# --------------------------------------------------------------------- #
# 6. Per-type sample-count bars (data balance overview)
# --------------------------------------------------------------------- #
def plot_per_category_counts(y_true, cats, out_dir, prefix, level_txt):
    cats = np.asarray(cats)
    y_true = np.asarray(y_true).astype(int)
    names = _categories(cats)
    if not names:
        return
    pos = [int(((cats == c) & (y_true == 1)).sum()) for c in names]
    neg = [int(((cats == c) & (y_true == 0)).sum()) for c in names]
    x = np.arange(len(names))
    fig, ax = plt.subplots(figsize=(max(8, 1.4 * len(names)), 4.5))
    ax.bar(x - 0.2, neg, 0.4, label='Normal', color='royalblue', alpha=0.8)
    ax.bar(x + 0.2, pos, 0.4, label='Anomaly', color='tomato', alpha=0.8)
    for xi, (n, p) in enumerate(zip(neg, pos)):
        ax.text(xi - 0.2, n, str(n), ha='center', va='bottom', fontsize=8)
        ax.text(xi + 0.2, p, str(p), ha='center', va='bottom', fontsize=8)
    ax.set_xticks(x)
    ax.set_xticklabels([n.replace('_', '\n') for n in names], fontsize=8)
    ax.set_ylabel('Count')
    ax.set_title(f'Sample Balance by Anomaly Type ({level_txt})')
    ax.legend(fontsize=9)
    ax.grid(axis='y', alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / f'{prefix}_per_category_counts.png', dpi=150)
    plt.close(fig)


# --------------------------------------------------------------------- #
# 7. Overall Precision-Recall curve
# --------------------------------------------------------------------- #
def plot_overall_pr(y_true, y_prob, out_dir, prefix, level_txt):
    y_true = np.asarray(y_true).astype(int)
    y_prob = np.asarray(y_prob, dtype=float)
    if len(np.unique(y_true)) < 2:
        return
    prec, rec, _ = precision_recall_curve(y_true, y_prob)
    ap = average_precision_score(y_true, y_prob)
    baseline = y_true.mean()
    fig, ax = plt.subplots(figsize=(5.5, 5.5))
    ax.plot(rec, prec, color='seagreen', lw=2, label=f'AP = {ap:.3f}')
    ax.axhline(baseline, color='k', ls=':', label=f'Baseline ({baseline:.2f})')
    ax.set_xlabel('Recall'); ax.set_ylabel('Precision')
    ax.set_ylim(0, 1.02)
    ax.set_title(f'Precision-Recall Curve ({level_txt})')
    ax.legend(loc='lower left')
    fig.tight_layout()
    fig.savefig(out_dir / f'{prefix}_pr_curve.png', dpi=150)
    plt.close(fig)


# --------------------------------------------------------------------- #
# Convenience: render the whole per-type plot suite in one call.
# --------------------------------------------------------------------- #
def plot_full_suite(y_true, y_prob, cats, threshold, out_dir, prefix,
                    level_txt):
    out_dir = Path(out_dir)
    plot_overall_pr(y_true, y_prob, out_dir, prefix, level_txt)
    if cats is None or len(cats) != len(y_true):
        return
    plot_per_category_confusion_grid(
        y_true, y_prob, cats, threshold, out_dir, prefix, level_txt)
    plot_per_category_metrics_heatmap(
        y_true, y_prob, cats, threshold, out_dir, prefix, level_txt)
    plot_per_category_roc(y_true, y_prob, cats, out_dir, prefix, level_txt)
    plot_per_category_pr(y_true, y_prob, cats, out_dir, prefix, level_txt)
    plot_per_category_score_box(
        y_true, y_prob, cats, threshold, out_dir, prefix, level_txt)
    plot_per_category_counts(y_true, cats, out_dir, prefix, level_txt)
