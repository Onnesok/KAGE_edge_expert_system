"""
Evaluate the trained temporal anomaly detector on the held-out test split.

Reports window-level AND video-level metrics (the latter aggregates window
anomaly probabilities per video, which is what matters operationally), and
saves confusion-matrix / ROC / score-distribution plots.

Usage:
    python -m src.evaluate --config config/temporal_config.yaml
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
import yaml
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from sklearn.metrics import roc_auc_score, roc_curve, confusion_matrix

sys.path.append(str(Path(__file__).resolve().parent))
from models.temporal_model import build_model                  # noqa: E402
from utils.dataset import (load_processed_data,                # noqa: E402
                           normalize_features,
                           build_category_map,
                           _grouped_stratified_split)
from utils.metrics import (binary_metrics, print_metrics,      # noqa: E402
                           print_per_category_table)
from utils.plots import plot_full_suite                        # noqa: E402


def _per_category(categories, y_true, y_prob, threshold):
    """Rich binary metrics computed separately for each anomaly category.

    Each category subset contains that behaviour's matched Normal (label 0)
    and Anomaly (label 1) samples, so the numbers say how well the deployed
    (global-threshold) model separates THIS anomaly type from its normal.
    """
    categories = np.asarray(categories)
    y_true = np.asarray(y_true)
    y_prob = np.asarray(y_prob)
    out = {}
    for cat in sorted(set(categories.tolist())):
        m = categories == cat
        out[cat] = binary_metrics(y_true[m], y_prob[m], threshold)
    return out


def evaluate(config_path):
    with open(config_path, 'r') as fh:
        config = yaml.safe_load(fh)

    device = torch.device(
        config['device'] if torch.cuda.is_available() else 'cpu')
    ckpt_path = Path(config['checkpoint']['save_dir']) / 'best_model.pth'
    if not ckpt_path.exists():
        raise FileNotFoundError(f"No checkpoint at {ckpt_path}. Train first.")
    ckpt = torch.load(ckpt_path, map_location=device, weights_only=False)
    threshold = ckpt.get('threshold', 0.5)

    sequences, labels, video_ids = load_processed_data(
        Path(config['data']['processed_dir']),
        Path(config['data']['annotations_file']),
        max_windows_per_video=config['data'].get('max_windows_per_video', 0))

    # Reproduce the same grouped split used during training.
    _, _, te = _grouped_stratified_split(
        video_ids, labels,
        config['data'].get('val_split', 0.15),
        config['data'].get('test_split', 0.15),
        config['seed'])
    if len(te) == 0:
        raise ValueError("Empty test split; add more videos per class.")

    mean = np.asarray(ckpt['norm_params']['mean'], dtype=np.float32)
    std = np.asarray(ckpt['norm_params']['std'], dtype=np.float32)
    x_te, _, _ = normalize_features(sequences[te], mean, std)
    y_te = labels[te]
    vids_te = np.array(video_ids)[te]

    cat_map = build_category_map(Path(config['data']['annotations_file']))
    cats_te = np.array([cat_map.get(Path(str(v)).stem, 'unknown')
                        for v in vids_te])

    config['model']['input_dim'] = sequences.shape[-1]
    model = build_model(config).to(device)
    model.load_state_dict(ckpt['model_state_dict'])
    model.eval()

    probs = []
    with torch.no_grad():
        x = torch.as_tensor(x_te, dtype=torch.float32)
        for i in range(0, len(x), 256):
            batch = x[i:i + 256].to(device)
            probs.extend(model.compute_anomaly_score(batch).cpu().numpy())
    probs = np.asarray(probs)
    preds = (probs >= threshold).astype(int)

    # ----- window-level -----
    win = binary_metrics(y_te, probs, threshold)
    win_per_cat = _per_category(cats_te, y_te, probs, threshold)

    # ----- video-level (mean window probability per video) -----
    vid_true, vid_prob, vid_cat = [], [], []
    for v in np.unique(vids_te):
        m = vids_te == v
        vid_true.append(int(np.round(y_te[m].mean())))
        vid_prob.append(float(probs[m].mean()))
        vid_cat.append(cats_te[m][0])
    vid_true = np.array(vid_true)
    vid_prob = np.array(vid_prob)
    vid_cat = np.array(vid_cat)
    vid = binary_metrics(vid_true, vid_prob, threshold)
    vid_per_cat = _per_category(vid_cat, vid_true, vid_prob, threshold)

    # ----- report -----
    print(f"\nThreshold: {threshold:.3f}")
    print_metrics("Window-level metrics (overall):", win)
    print_metrics("Video-level metrics (overall):", vid)
    print("\n" + "=" * 60)
    print("Per-anomaly-type metrics (VIDEO-level)")
    print("=" * 60)
    print_per_category_table(vid_per_cat)
    print("\n" + "=" * 60)
    print("Per-anomaly-type metrics (WINDOW-level)")
    print("=" * 60)
    print_per_category_table(win_per_cat)

    plots_dir = Path(config['logging'].get(
        'plots_dir', 'experiments/plots_temporal'))
    plots_dir.mkdir(parents=True, exist_ok=True)
    _plot_all(y_te, probs, preds, threshold, plots_dir)
    _plot_per_category(vid_per_cat, plots_dir,
                       'per_category_metrics.png',
                       'Per-Anomaly-Type Metrics (Video-Level)')
    # Rich per-type plot suite (heatmaps, ROC/PR overlays, score boxes...).
    plot_full_suite(vid_true, vid_prob, vid_cat, threshold,
                    plots_dir, 'eval_video', 'Video-Level')
    plot_full_suite(y_te, probs, cats_te, threshold,
                    plots_dir, 'eval_window', 'Window-Level')

    results = {'threshold': threshold,
               'window_level': win, 'video_level': vid,
               'video_level_per_category': vid_per_cat,
               'window_level_per_category': win_per_cat}
    with open(plots_dir / 'metrics.json', 'w') as fh:
        json.dump(results, fh, indent=2)
    print(f"\nPlots + metrics.json saved to {plots_dir}")
    return results


def _plot_all(y, probs, preds, threshold, out_dir):
    # Confusion matrix
    cm = confusion_matrix(y, preds, labels=[0, 1])
    fig, ax = plt.subplots(figsize=(5, 4))
    im = ax.imshow(cm, cmap='Blues')
    ax.set_xticks([0, 1]); ax.set_yticks([0, 1])
    ax.set_xticklabels(['Normal', 'Anomaly'])
    ax.set_yticklabels(['Normal', 'Anomaly'])
    ax.set_xlabel('Predicted'); ax.set_ylabel('True')
    ax.set_title('Confusion Matrix (Window-Level)')
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(cm[i, j]), ha='center', va='center',
                    color='black', fontweight='bold')
    fig.colorbar(im); fig.tight_layout()
    fig.savefig(out_dir / 'confusion_matrix.png', dpi=150); plt.close(fig)

    # Score distribution
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.hist(probs[y == 0], bins=30, alpha=0.6, label='Normal', color='royalblue')
    ax.hist(probs[y == 1], bins=30, alpha=0.6, label='Anomaly', color='tomato')
    ax.axvline(threshold, color='k', ls='--', label=f'Threshold ({threshold:.3f})')
    ax.set_xlabel('Anomaly Score'); ax.set_ylabel('Count')
    ax.set_title('Distribution of Anomaly Scores'); ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / 'score_distribution.png', dpi=150); plt.close(fig)

    # ROC curve
    if len(np.unique(y)) > 1:
        fpr, tpr, _ = roc_curve(y, probs)
        auc = roc_auc_score(y, probs)
        fig, ax = plt.subplots(figsize=(5, 5))
        ax.plot(fpr, tpr, color='royalblue', lw=2, label=f'AUC = {auc:.3f}')
        ax.plot([0, 1], [0, 1], 'k:', label='Random')
        ax.set_xlabel('False Positive Rate'); ax.set_ylabel('True Positive Rate')
        ax.set_title('ROC Curve'); ax.legend()
        fig.tight_layout()
        fig.savefig(out_dir / 'roc_curve.png', dpi=150); plt.close(fig)


def _plot_per_category(per_cat, out_dir, fname, title):
    """Grouped bar chart of recall / precision / f1 / AUC per anomaly type."""
    cats = list(per_cat.keys())
    if not cats:
        return
    keys = ['recall', 'precision', 'f1', 'roc_auc']
    x = np.arange(len(cats))
    width = 0.8 / len(keys)
    fig, ax = plt.subplots(figsize=(max(8, 1.6 * len(cats)), 5))
    for i, k in enumerate(keys):
        vals = [per_cat[c].get(k) if per_cat[c].get(k) is not None
                and not np.isnan(per_cat[c].get(k, np.nan)) else 0.0
                for c in cats]
        ax.bar(x + i * width - 0.4 + width / 2, vals, width,
               label=k.replace('roc_auc', 'AUC'), alpha=0.85)
    ax.set_xticks(x)
    ax.set_xticklabels([c.replace('_', '\n') for c in cats], fontsize=8)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel('Score')
    ax.set_title(title)
    ax.legend(ncol=len(keys), fontsize=9, loc='lower right')
    ax.grid(axis='y', alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / fname, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=str,
                        default="config/temporal_config.yaml")
    args = parser.parse_args()
    evaluate(args.config)
