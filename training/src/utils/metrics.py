"""
Shared metric helpers for evaluation and cross-validation reporting.

`binary_metrics` returns a rich set of binary-classification metrics from
ground-truth labels, anomaly probabilities and a decision threshold. It is
used for the overall report AND for the per-anomaly-type breakdown, so the
numbers are always computed the same way.
"""

import numpy as np
from sklearn.metrics import (accuracy_score, precision_recall_fscore_support,
                             roc_auc_score, average_precision_score,
                             matthews_corrcoef, confusion_matrix)


# Order used when printing metric tables.
REPORT_KEYS = ('accuracy', 'balanced_accuracy', 'precision', 'recall',
               'specificity', 'f1', 'mcc', 'roc_auc', 'pr_auc')


def binary_metrics(y_true, y_prob, threshold):
    """Compute a rich set of binary metrics.

    Args:
        y_true:    iterable of 0/1 ground-truth labels.
        y_prob:    iterable of anomaly probabilities in [0, 1].
        threshold: decision threshold; pred = prob >= threshold.

    Returns a dict with accuracy, balanced_accuracy, precision,
    recall (sensitivity/TPR), specificity (TNR), f1, mcc, roc_auc,
    pr_auc (average precision) and the confusion counts tn/fp/fn/tp,
    plus sample counts. AUC/PR-AUC are NaN when only one class is present.
    """
    y_true = np.asarray(y_true).astype(int)
    y_prob = np.asarray(y_prob, dtype=float)
    pred = (y_prob >= threshold).astype(int)
    both = len(np.unique(y_true)) > 1

    out = {
        'n': int(len(y_true)),
        'n_pos': int((y_true == 1).sum()),
        'n_neg': int((y_true == 0).sum()),
    }
    if len(y_true) == 0:
        for k in REPORT_KEYS:
            out[k] = float('nan')
        out.update({'tn': 0, 'fp': 0, 'fn': 0, 'tp': 0})
        return out

    out['accuracy'] = float(accuracy_score(y_true, pred))
    p, r, f1, _ = precision_recall_fscore_support(
        y_true, pred, average='binary', zero_division=0)
    out['precision'] = float(p)
    out['recall'] = float(r)          # sensitivity / TPR

    tn, fp, fn, tp = confusion_matrix(
        y_true, pred, labels=[0, 1]).ravel()
    out['tn'], out['fp'] = int(tn), int(fp)
    out['fn'], out['tp'] = int(fn), int(tp)
    out['specificity'] = float(tn / (tn + fp)) if (tn + fp) else float('nan')
    out['f1'] = float(f1)
    out['balanced_accuracy'] = (
        float(0.5 * (out['recall'] + out['specificity']))
        if not np.isnan(out['specificity']) else float('nan'))
    try:
        out['mcc'] = float(matthews_corrcoef(y_true, pred))
    except Exception:
        out['mcc'] = float('nan')
    out['roc_auc'] = float(roc_auc_score(y_true, y_prob)) if both else float('nan')
    out['pr_auc'] = (float(average_precision_score(y_true, y_prob))
                     if both else float('nan'))
    return out


def _fmt(v):
    return "  n/a " if v is None or (isinstance(v, float) and np.isnan(v)) \
        else f"{v:.3f}"


def print_metrics(title, m):
    """Pretty-print a single rich-metric dict."""
    print(f"\n{title}")
    print(f"  samples   : {m['n']}  (pos {m['n_pos']} / neg {m['n_neg']})")
    print(f"  TP {m['tp']}  FP {m['fp']}  FN {m['fn']}  TN {m['tn']}")
    for k in REPORT_KEYS:
        print(f"  {k:18s}: {_fmt(m.get(k))}")


def print_per_category_table(per_cat, sort_key='recall'):
    """Print a per-category metrics table (one row per anomaly type)."""
    if not per_cat:
        return
    cols = ['recall', 'specificity', 'precision', 'f1',
            'roc_auc', 'pr_auc', 'accuracy']
    header = f"{'category':28s} {'n(+/-)':>10s} " + \
        " ".join(f"{c[:6]:>7s}" for c in cols)
    print("\n" + header)
    print("-" * len(header))
    rows = sorted(per_cat.items(),
                  key=lambda kv: (kv[1].get(sort_key) if kv[1].get(sort_key)
                                  is not None and not np.isnan(
                                      kv[1].get(sort_key, np.nan))
                                  else -1),
                  reverse=True)
    for cat, m in rows:
        npm = f"{m['n_pos']}/{m['n_neg']}"
        cells = " ".join(f"{_fmt(m.get(c)):>7s}" for c in cols)
        print(f"{cat:28s} {npm:>10s} {cells}")
