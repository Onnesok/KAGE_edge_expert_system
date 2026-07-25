"""
Train the temporal (BiLSTM) anomaly detector.

Usage:
    python -m src.train --config config/temporal_config.yaml

Outputs:
    experiments/checkpoints_temporal/best_model.pth
    experiments/checkpoints_temporal/history.json
"""

import argparse
import json
import sys
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
import yaml
from sklearn.metrics import (accuracy_score, precision_recall_fscore_support,
                             precision_recall_curve, roc_auc_score)
from tqdm import tqdm

sys.path.append(str(Path(__file__).resolve().parent))
from models.temporal_model import build_model            # noqa: E402
from utils.dataset import (load_processed_data,           # noqa: E402
                           create_dataloaders,
                           grouped_kfold,
                           build_category_map,
                           build_loaders_from_indices)


class Trainer:
    def __init__(self, config):
        self.config = config
        self.device = torch.device(
            config['device'] if torch.cuda.is_available() else 'cpu')
        torch.manual_seed(config['seed'])
        np.random.seed(config['seed'])

        self.ckpt_dir = Path(config['checkpoint']['save_dir'])
        self.ckpt_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir = Path(config['logging']['log_dir'])
        self.log_dir.mkdir(parents=True, exist_ok=True)

        self.model = None
        self.optimizer = None
        self.scheduler = None
        self.criterion = None
        self.class_weights = None
        self.threshold = 0.5
        self.history = {'train_loss': [], 'val_loss': [],
                        'train_f1': [], 'val_f1': []}

    def build(self, input_dim):
        self.config['model']['input_dim'] = input_dim
        self.model = build_model(self.config).to(self.device)
        print(f"\nModel: BiLSTM classifier | input_dim={input_dim} "
              f"| params={sum(p.numel() for p in self.model.parameters()):,}")

        lr = self.config['training']['learning_rate']
        wd = self.config['training']['weight_decay']
        opt = self.config['training'].get('optimizer', 'adamw')
        self.optimizer = (optim.AdamW if opt == 'adamw' else optim.Adam)(
            self.model.parameters(), lr=lr, weight_decay=wd)
        self.scheduler = optim.lr_scheduler.ReduceLROnPlateau(
            self.optimizer, mode='max', factor=0.5, patience=6)

        w = (self.class_weights.to(self.device)
             if self.class_weights is not None else None)
        self.criterion = nn.CrossEntropyLoss(weight=w)

    # ----------------------------- loops ----------------------------- #
    def _run_epoch(self, loader, train):
        self.model.train(train)
        total_loss, preds, labels, probs = 0.0, [], [], []
        ctx = torch.enable_grad() if train else torch.no_grad()
        with ctx:
            for x, y in tqdm(loader, leave=False,
                             desc="train" if train else "eval"):
                x, y = x.to(self.device), y.to(self.device)
                logits = self.model(x)
                loss = self.criterion(logits, y)
                if train:
                    self.optimizer.zero_grad()
                    loss.backward()
                    clip = self.config['training'].get('grad_clip_norm')
                    if clip:
                        nn.utils.clip_grad_norm_(self.model.parameters(), clip)
                    self.optimizer.step()
                total_loss += loss.item()
                p = torch.softmax(logits, dim=1)[:, 1]
                preds.extend(torch.argmax(logits, 1).cpu().numpy())
                probs.extend(p.detach().cpu().numpy())
                labels.extend(y.cpu().numpy())

        avg = total_loss / max(1, len(loader))
        _, _, f1, _ = precision_recall_fscore_support(
            labels, preds, average='binary', zero_division=0)
        return avg, f1, np.array(labels), np.array(probs)

    def fit(self, train_loader, val_loader):
        patience = self.config['training']['early_stopping_patience']
        best_f1, wait = -1.0, 0
        for epoch in range(1, self.config['training']['epochs'] + 1):
            tr_loss, tr_f1, _, _ = self._run_epoch(train_loader, True)
            val_loss, val_f1, y_val, p_val = self._run_epoch(val_loader, False)
            self.scheduler.step(val_f1)

            self.history['train_loss'].append(tr_loss)
            self.history['val_loss'].append(val_loss)
            self.history['train_f1'].append(tr_f1)
            self.history['val_f1'].append(val_f1)
            print(f"Epoch {epoch:3d} | train loss {tr_loss:.4f} f1 {tr_f1:.3f}"
                  f" | val loss {val_loss:.4f} f1 {val_f1:.3f}")

            if val_f1 > best_f1:
                best_f1 = val_f1
                wait = 0
                if self.config['validation'].get('optimize_threshold', True):
                    self.threshold = self._best_threshold(
                        y_val, p_val,
                        self.config['validation'].get(
                            'threshold_metric', 'f1'))
                self._save_best(epoch, best_f1)
                print(f"  -> new best (val f1 {best_f1:.3f}, "
                      f"threshold {self.threshold:.3f})")
            else:
                wait += 1
                if wait >= patience:
                    print(f"Early stopping at epoch {epoch} "
                          f"(best val f1 {best_f1:.3f}).")
                    break

        with open(self.ckpt_dir / 'history.json', 'w') as fh:
            json.dump(self.history, fh, indent=2)

    @staticmethod
    def _best_threshold(y_true, probs, metric='f1'):
        """Pick the decision threshold that maximises the chosen metric.

        metric:
          'f1'                -> favours catching anomalies (recall-leaning).
          'balanced_accuracy' -> balances anomaly recall and normal recall,
                                 which reduces false alarms on the normal class.
        """
        if len(np.unique(y_true)) < 2:
            return 0.5
        if metric == 'balanced_accuracy':
            cands = np.unique(np.concatenate([[0.0, 1.0], probs]))
            best_t, best_s = 0.5, -1.0
            y_true = np.asarray(y_true)
            for t in cands:
                pred = (probs >= t).astype(int)
                tpr = ((pred == 1) & (y_true == 1)).sum() / max(
                    (y_true == 1).sum(), 1)
                tnr = ((pred == 0) & (y_true == 0)).sum() / max(
                    (y_true == 0).sum(), 1)
                s = 0.5 * (tpr + tnr)
                if s > best_s:
                    best_s, best_t = s, float(t)
            return best_t
        prec, rec, thr = precision_recall_curve(y_true, probs)
        f1 = 2 * prec * rec / (prec + rec + 1e-9)
        best = int(np.nanargmax(f1[:-1])) if len(thr) else 0
        return float(thr[best]) if len(thr) else 0.5

    def _save_best(self, epoch, val_f1):
        torch.save({
            'epoch': epoch,
            'model_state_dict': self.model.state_dict(),
            'config': self.config,
            'threshold': self.threshold,
            'val_f1': val_f1,
            'norm_params': self.norm_params,
        }, self.ckpt_dir / 'best_model.pth')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=str,
                        default="config/temporal_config.yaml")
    parser.add_argument("--cv", type=int, default=0,
                        help="If >1, run k-fold video-grouped "
                             "cross-validation instead of a single split.")
    args = parser.parse_args()

    with open(args.config, 'r') as fh:
        config = yaml.safe_load(fh)

    sequences, labels, video_ids = load_processed_data(
        Path(config['data']['processed_dir']),
        Path(config['data']['annotations_file']),
        max_windows_per_video=config['data'].get('max_windows_per_video', 0))

    if args.cv and args.cv > 1:
        cross_validate(config, sequences, labels, video_ids, args.cv)
        return

    (train_loader, val_loader, test_loader,
     norm_params, class_weights) = create_dataloaders(
        sequences, labels, video_ids, config)

    trainer = Trainer(config)
    trainer.class_weights = class_weights
    trainer.norm_params = norm_params
    trainer.build(input_dim=sequences.shape[-1])
    trainer.fit(train_loader, val_loader)

    print("\nTraining complete. Best model + threshold saved to "
          f"{trainer.ckpt_dir / 'best_model.pth'}")
    print("Run evaluation with:\n  python -m src.evaluate "
          f"--config {args.config}")


def _predict_window_probs(model, device, x, bs=256):
    """Return anomaly probabilities for a (N, T, F) tensor/array."""
    model.eval()
    x = torch.as_tensor(np.asarray(x), dtype=torch.float32)
    out = []
    with torch.no_grad():
        for i in range(0, len(x), bs):
            logits = model(x[i:i + bs].to(device))
            out.append(torch.softmax(logits, dim=1)[:, 1].cpu().numpy())
    return np.concatenate(out) if out else np.array([])


def _window_metrics(y_true, probs, threshold):
    """Window-level metrics (no per-video aggregation)."""
    y_true = np.asarray(y_true)
    pred = (probs >= threshold).astype(int)
    acc = accuracy_score(y_true, pred)
    pr, rc, f1, _ = precision_recall_fscore_support(
        y_true, pred, average='binary', zero_division=0)
    auc = (roc_auc_score(y_true, probs)
           if len(np.unique(y_true)) > 1 else float('nan'))
    return {'accuracy': acc, 'precision': pr, 'recall': rc,
            'f1': f1, 'roc_auc': auc, 'n_windows': int(len(y_true))}


def _video_metrics(video_ids, y_true, probs, threshold):
    """Aggregate window probs to one score per video, then score."""
    vids = np.array(video_ids)
    uniq = np.unique(vids)
    v_true, v_prob = [], []
    for v in uniq:
        m = vids == v
        v_true.append(int(np.round(y_true[m].mean())))
        v_prob.append(float(probs[m].mean()))
    v_true = np.array(v_true)
    v_prob = np.array(v_prob)
    v_pred = (v_prob >= threshold).astype(int)
    acc = accuracy_score(v_true, v_pred)
    pr, rc, f1, _ = precision_recall_fscore_support(
        v_true, v_pred, average='binary', zero_division=0)
    auc = (roc_auc_score(v_true, v_prob)
           if len(np.unique(v_true)) > 1 else float('nan'))
    return {'accuracy': acc, 'precision': pr, 'recall': rc,
            'f1': f1, 'roc_auc': auc, 'n_videos': len(uniq)}


def cross_validate(config, sequences, labels, video_ids, k):
    """Video-grouped k-fold CV; report mean +/- std video-level metrics."""
    device = torch.device(
        config['device'] if torch.cuda.is_available() else 'cpu')
    val_split = config['data'].get('val_split', 0.15)
    seed = config['seed']

    fold_metrics = []
    win_fold_metrics = []
    oof_vid, oof_true, oof_prob, oof_cat = [], [], [], []   # out-of-fold, video-level
    woof_true, woof_prob, woof_cat = [], [], []  # out-of-fold, window-level
    cat_map = build_category_map(Path(config['data']['annotations_file']))
    for fold, (tr, va, te, te_vids) in enumerate(
            grouped_kfold(video_ids, labels, k, seed, val_split), 1):
        print(f"\n{'=' * 50}\nFold {fold}/{k}\n{'=' * 50}")
        (train_loader, val_loader, _test_loader,
         norm_params, class_weights) = build_loaders_from_indices(
            sequences, labels, tr, va, te, config)

        trainer = Trainer(config)
        trainer.class_weights = class_weights
        trainer.norm_params = norm_params
        trainer.build(input_dim=sequences.shape[-1])
        trainer.fit(train_loader, val_loader)

        # Reload the best checkpoint for this fold before scoring test.
        ckpt = torch.load(trainer.ckpt_dir / 'best_model.pth',
                          map_location=device, weights_only=False)
        trainer.model.load_state_dict(ckpt['model_state_dict'])
        threshold = ckpt.get('threshold', 0.5)

        mean = np.asarray(norm_params['mean'], dtype=np.float32)
        std = np.asarray(norm_params['std'], dtype=np.float32)
        x_te = (sequences[te] - mean) / std
        probs = _predict_window_probs(trainer.model, device, x_te)
        m = _video_metrics(np.array(video_ids)[te], labels[te],
                           probs, threshold)
        print(f"Fold {fold} video-level: "
              f"F1 {m['f1']:.3f}  AUC {m['roc_auc']:.3f}  "
              f"acc {m['accuracy']:.3f}  ({m['n_videos']} videos)")
        fold_metrics.append(m)

        wm = _window_metrics(labels[te], probs, threshold)
        print(f"Fold {fold} window-level: "
              f"F1 {wm['f1']:.3f}  AUC {wm['roc_auc']:.3f}  "
              f"acc {wm['accuracy']:.3f}  ({wm['n_windows']} windows)")
        win_fold_metrics.append(wm)

        # Collect out-of-fold, video-level predictions for pooled plots.
        te_vid_arr = np.array(video_ids)[te]
        for v in np.unique(te_vid_arr):
            vm = te_vid_arr == v
            oof_vid.append(str(v))
            oof_true.append(int(np.round(labels[te][vm].mean())))
            oof_prob.append(float(probs[vm].mean()))
            oof_cat.append(cat_map.get(Path(str(v)).stem, 'unknown'))

        # Collect out-of-fold, window-level predictions.
        woof_true.extend(labels[te].astype(int).tolist())
        woof_prob.extend(probs.astype(float).tolist())
        woof_cat.extend([cat_map.get(Path(str(v)).stem, 'unknown')
                         for v in te_vid_arr])

    print(f"\n{'=' * 50}\n{k}-Fold CV summary (video-level, all "
          f"{sum(m['n_videos'] for m in fold_metrics)} videos)\n{'=' * 50}")
    for key in ('accuracy', 'precision', 'recall', 'f1', 'roc_auc'):
        vals = np.array([m[key] for m in fold_metrics], dtype=float)
        print(f"  {key:9s}: {np.nanmean(vals):.3f} +/- {np.nanstd(vals):.3f}")

    print(f"\n{'=' * 50}\n{k}-Fold CV summary (window-level, all "
          f"{sum(m['n_windows'] for m in win_fold_metrics)} windows)"
          f"\n{'=' * 50}")
    for key in ('accuracy', 'precision', 'recall', 'f1', 'roc_auc'):
        vals = np.array([m[key] for m in win_fold_metrics], dtype=float)
        print(f"  {key:9s}: {np.nanmean(vals):.3f} +/- {np.nanstd(vals):.3f}")

    out = {
        'k': k,
        'folds': fold_metrics,
        'mean': {key: float(np.nanmean([m[key] for m in fold_metrics]))
                 for key in ('accuracy', 'precision', 'recall',
                             'f1', 'roc_auc')},
        'std': {key: float(np.nanstd([m[key] for m in fold_metrics]))
                for key in ('accuracy', 'precision', 'recall',
                            'f1', 'roc_auc')},
        'window_folds': win_fold_metrics,
        'window_mean': {
            key: float(np.nanmean([m[key] for m in win_fold_metrics]))
            for key in ('accuracy', 'precision', 'recall', 'f1', 'roc_auc')},
        'window_std': {
            key: float(np.nanstd([m[key] for m in win_fold_metrics]))
            for key in ('accuracy', 'precision', 'recall', 'f1', 'roc_auc')},
    }
    plots_dir = Path(config['logging']['plots_dir'])
    plots_dir.mkdir(parents=True, exist_ok=True)
    with open(plots_dir / 'cv_metrics.json', 'w') as fh:
        json.dump(out, fh, indent=2)
    print(f"\nSaved CV metrics to {plots_dir / 'cv_metrics.json'}")

    with open(plots_dir / 'cv_predictions.json', 'w') as fh:
        json.dump({'video_id': oof_vid, 'y_true': oof_true,
                   'y_prob': oof_prob, 'category': oof_cat,
                   'window_y_true': woof_true, 'window_y_prob': woof_prob,
                   'window_category': woof_cat,
                   'threshold_metric': config['validation'].get(
                       'threshold_metric', 'f1')}, fh, indent=2)
    print(f"Saved OOF predictions to {plots_dir / 'cv_predictions.json'}")


if __name__ == "__main__":
    main()
