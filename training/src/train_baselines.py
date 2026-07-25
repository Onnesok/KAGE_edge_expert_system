"""Train thesis baselines (AE, VAE, MLP) for fair comparison.

Usage examples:
  python -m src.train_baselines --model ae  --config config/temporal_config.yaml --cv 5
  python -m src.train_baselines --model vae --config config/temporal_config.yaml --cv 5
  python -m src.train_baselines --model mlp --config config/temporal_config.yaml --cv 5

  # Train one deployable baseline model (single grouped split)
  python -m src.train_baselines --model mlp --config config/temporal_config.yaml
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
from torch.utils.data import DataLoader, TensorDataset

sys.path.append(str(Path(__file__).resolve().parent))
from models.baseline_models import (  # noqa: E402
    Autoencoder,
    VariationalAutoencoder,
    MLPBinaryClassifier,
)
from utils.dataset import (  # noqa: E402
    load_processed_data,
    grouped_kfold,
    _grouped_stratified_split,
    build_category_map,
)
from utils.metrics import binary_metrics  # noqa: E402


def _flatten_sequences(sequences):
    x = np.asarray(sequences, dtype=np.float32)
    return x.reshape(x.shape[0], -1)


def _zscore(train_x, *others):
    mean = train_x.mean(axis=0)
    std = train_x.std(axis=0)
    std[std < 1e-6] = 1.0
    out = [(arr - mean) / std for arr in (train_x,) + others]
    return out, mean, std


def _make_loader(x, y=None, batch_size=128, shuffle=False):
    x_t = torch.as_tensor(np.asarray(x), dtype=torch.float32)
    if y is None:
        ds = TensorDataset(x_t)
    else:
        y_t = torch.as_tensor(np.asarray(y), dtype=torch.float32)
        ds = TensorDataset(x_t, y_t)
    return DataLoader(ds, batch_size=batch_size, shuffle=shuffle)


def _best_threshold(y_true, scores, metric='balanced_accuracy'):
    y = np.asarray(y_true).astype(int)
    s = np.asarray(scores, dtype=float)
    if len(np.unique(y)) < 2:
        return 0.5
    cands = np.unique(np.concatenate([[0.0, 1.0], s]))
    best_t, best_val = 0.5, -1.0
    for t in cands:
        pred = (s >= t).astype(int)
        if metric == 'balanced_accuracy':
            tpr = ((pred == 1) & (y == 1)).sum() / max((y == 1).sum(), 1)
            tnr = ((pred == 0) & (y == 0)).sum() / max((y == 0).sum(), 1)
            val = 0.5 * (tpr + tnr)
        else:
            tp = ((pred == 1) & (y == 1)).sum()
            fp = ((pred == 1) & (y == 0)).sum()
            fn = ((pred == 0) & (y == 1)).sum()
            prec = tp / max(tp + fp, 1)
            rec = tp / max(tp + fn, 1)
            val = 2 * prec * rec / max(prec + rec, 1e-9)
        if val > best_val:
            best_val, best_t = float(val), float(t)
    return best_t


def _scores_by_video(video_ids, y_true, scores):
    vids = np.asarray(video_ids)
    y = np.asarray(y_true).astype(int)
    s = np.asarray(scores, dtype=float)
    uniq = np.unique(vids)
    out_y, out_s = [], []
    for v in uniq:
        m = vids == v
        out_y.append(int(np.round(y[m].mean())))
        out_s.append(float(s[m].mean()))
    return uniq.tolist(), np.asarray(out_y), np.asarray(out_s)


class BaselineTrainer:
    def __init__(self, model_name, config):
        self.model_name = model_name
        self.config = config
        self.device = torch.device(
            config.get('device', 'cuda') if torch.cuda.is_available()
            else 'cpu')

        bcfg = config.get('baselines', {})
        self.epochs = int(bcfg.get('epochs', 60))
        self.batch_size = int(bcfg.get('batch_size', 128))
        self.lr = float(bcfg.get('learning_rate', 1e-3))
        self.weight_decay = float(bcfg.get('weight_decay', 1e-4))
        self.patience = int(bcfg.get('early_stopping_patience', 10))
        self.metric = config.get('validation', {}).get(
            'threshold_metric', 'balanced_accuracy')
        self.vae_beta = float(bcfg.get('vae_beta', 1e-3))

    def _train_unsupervised(self, model, x_tr, x_va, y_va):
        optimizer = optim.AdamW(model.parameters(), lr=self.lr,
                                weight_decay=self.weight_decay)
        mse = nn.MSELoss(reduction='mean')

        # Fit only on normal windows for anomaly-detection baselines.
        y_tr = self._cached_y_tr
        x_normal = x_tr[y_tr == 0]
        if len(x_normal) == 0:
            x_normal = x_tr

        tr_loader = _make_loader(x_normal, batch_size=self.batch_size,
                                 shuffle=True)

        best_state = None
        best_thr = 0.5
        best_val = -1.0
        wait = 0

        for epoch in range(1, self.epochs + 1):
            model.train()
            total = 0.0
            nb = 0
            for (xb,) in tr_loader:
                xb = xb.to(self.device)
                optimizer.zero_grad()
                if self.model_name == 'vae':
                    recon, mu, logvar = model(xb)
                    recon_loss = mse(recon, xb)
                    kl = -0.5 * torch.mean(
                        1 + logvar - mu.pow(2) - logvar.exp())
                    loss = recon_loss + self.vae_beta * kl
                else:
                    recon = model(xb)
                    loss = mse(recon, xb)
                loss.backward()
                optimizer.step()
                total += float(loss.item())
                nb += 1

            va_scores = self._unsup_scores(model, x_va)
            thr = _best_threshold(y_va, va_scores, self.metric)
            val_m = binary_metrics(y_va, va_scores, thr)
            key = ('balanced_accuracy' if self.metric == 'balanced_accuracy'
                   else 'f1')
            val_score = float(val_m.get(key, -1.0))

            print(f"Epoch {epoch:3d} | loss {total / max(nb, 1):.4f} "
                  f"| val {key} {val_score:.3f} | thr {thr:.3f}")

            if val_score > best_val:
                best_val = val_score
                best_thr = thr
                wait = 0
                best_state = {k: v.detach().cpu().clone()
                              for k, v in model.state_dict().items()}
            else:
                wait += 1
                if wait >= self.patience:
                    break

        model.load_state_dict(best_state)
        return model, best_thr

    def _unsup_scores(self, model, x):
        loader = _make_loader(x, batch_size=self.batch_size, shuffle=False)
        model.eval()
        scores = []
        with torch.no_grad():
            for (xb,) in loader:
                xb = xb.to(self.device)
                if self.model_name == 'vae':
                    recon, _mu, _logvar = model(xb)
                else:
                    recon = model(xb)
                err = torch.mean((recon - xb) ** 2, dim=1)
                scores.extend(err.cpu().numpy().tolist())
        s = np.asarray(scores, dtype=np.float32)
        if s.max() > s.min():
            s = (s - s.min()) / (s.max() - s.min())
        return s

    def _train_supervised(self, model, x_tr, y_tr, x_va, y_va):
        loader = _make_loader(x_tr, y_tr, batch_size=self.batch_size,
                              shuffle=True)
        optimizer = optim.AdamW(model.parameters(), lr=self.lr,
                                weight_decay=self.weight_decay)

        n_pos = max(int((y_tr == 1).sum()), 1)
        n_neg = max(int((y_tr == 0).sum()), 1)
        pos_weight = torch.tensor([n_neg / n_pos], device=self.device)
        bce = nn.BCEWithLogitsLoss(pos_weight=pos_weight)

        best_state = None
        best_thr = 0.5
        best_val = -1.0
        wait = 0

        for epoch in range(1, self.epochs + 1):
            model.train()
            total = 0.0
            nb = 0
            for xb, yb in loader:
                xb = xb.to(self.device)
                yb = yb.to(self.device)
                optimizer.zero_grad()
                logits = model(xb)
                loss = bce(logits, yb)
                loss.backward()
                optimizer.step()
                total += float(loss.item())
                nb += 1

            va_scores = self._sup_scores(model, x_va)
            thr = _best_threshold(y_va, va_scores, self.metric)
            val_m = binary_metrics(y_va, va_scores, thr)
            key = ('balanced_accuracy' if self.metric == 'balanced_accuracy'
                   else 'f1')
            val_score = float(val_m.get(key, -1.0))

            print(f"Epoch {epoch:3d} | loss {total / max(nb, 1):.4f} "
                  f"| val {key} {val_score:.3f} | thr {thr:.3f}")

            if val_score > best_val:
                best_val = val_score
                best_thr = thr
                wait = 0
                best_state = {k: v.detach().cpu().clone()
                              for k, v in model.state_dict().items()}
            else:
                wait += 1
                if wait >= self.patience:
                    break

        model.load_state_dict(best_state)
        return model, best_thr

    def _sup_scores(self, model, x):
        loader = _make_loader(x, batch_size=self.batch_size, shuffle=False)
        model.eval()
        scores = []
        with torch.no_grad():
            for (xb,) in loader:
                logits = model(xb.to(self.device))
                prob = torch.sigmoid(logits)
                scores.extend(prob.cpu().numpy().tolist())
        return np.asarray(scores, dtype=np.float32)

    def fit_predict(self, x_tr, y_tr, x_va, y_va, x_te):
        self._cached_y_tr = np.asarray(y_tr).astype(int)
        input_dim = x_tr.shape[1]

        if self.model_name == 'ae':
            model = Autoencoder(input_dim=input_dim).to(self.device)
            model, thr = self._train_unsupervised(model, x_tr, x_va, y_va)
            scores_te = self._unsup_scores(model, x_te)
        elif self.model_name == 'vae':
            model = VariationalAutoencoder(input_dim=input_dim).to(self.device)
            model, thr = self._train_unsupervised(model, x_tr, x_va, y_va)
            scores_te = self._unsup_scores(model, x_te)
        else:
            model = MLPBinaryClassifier(input_dim=input_dim).to(self.device)
            model, thr = self._train_supervised(model, x_tr, y_tr, x_va, y_va)
            scores_te = self._sup_scores(model, x_te)
        return model, float(thr), np.asarray(scores_te, dtype=np.float32)


def _evaluate_fold(video_ids_te, y_te, scores_te, threshold):
    window = binary_metrics(y_te, scores_te, threshold)
    vid_ids, vid_true, vid_scores = _scores_by_video(video_ids_te, y_te,
                                                     scores_te)
    video = binary_metrics(vid_true, vid_scores, threshold)
    return window, video, vid_ids, vid_true, vid_scores


def run_cv(model_name, config, sequences, labels, video_ids):
    k = int(config.get('baselines', {}).get('cv_folds', 5))
    seed = int(config.get('seed', 42))
    val_split = float(config.get('data', {}).get('val_split', 0.15))

    folds_video = []
    folds_window = []
    all_vid, all_true, all_prob = [], [], []

    cat_map = build_category_map(Path(config['data']['annotations_file']))
    all_cat = []

    for fold, (tr, va, te, _test_vids) in enumerate(
            grouped_kfold(video_ids, labels, k, seed, val_split), 1):
        print(f"\n{'=' * 50}\nFold {fold}/{k} ({model_name.upper()})\n{'=' * 50}")

        x = _flatten_sequences(sequences)
        (x_tr, x_va, x_te), _mean, _std = _zscore(x[tr], x[va], x[te])
        y_tr, y_va, y_te = labels[tr], labels[va], labels[te]
        vids_te = np.array(video_ids)[te]

        trainer = BaselineTrainer(model_name, config)
        _model, thr, scores_te = trainer.fit_predict(
            x_tr, y_tr, x_va, y_va, x_te)

        w_m, v_m, v_ids, v_true, v_scores = _evaluate_fold(
            vids_te, y_te, scores_te, thr)
        folds_window.append(w_m)
        folds_video.append(v_m)

        all_vid.extend(v_ids)
        all_true.extend(v_true.tolist())
        all_prob.extend(v_scores.tolist())
        all_cat.extend([cat_map.get(Path(v).stem, 'unknown') for v in v_ids])

        print(f"Fold {fold} video-level: "
              f"f1 {v_m['f1']:.3f} | auc {v_m['roc_auc']:.3f} | "
              f"acc {v_m['accuracy']:.3f} ({v_m['n']} videos)")

    def _mean_std(items):
        keys = ('accuracy', 'balanced_accuracy', 'precision', 'recall',
                'specificity', 'f1', 'mcc', 'roc_auc', 'pr_auc')
        mean = {k: float(np.nanmean([m.get(k, np.nan) for m in items]))
                for k in keys}
        std = {k: float(np.nanstd([m.get(k, np.nan) for m in items]))
               for k in keys}
        return mean, std

    v_mean, v_std = _mean_std(folds_video)
    w_mean, w_std = _mean_std(folds_window)

    out_dir = Path(config.get('logging', {}).get(
        'plots_dir', 'experiments/plots_temporal')).parent / 'plots_baselines'
    out_dir.mkdir(parents=True, exist_ok=True)

    metrics_path = out_dir / f'{model_name}_cv_metrics.json'
    preds_path = out_dir / f'{model_name}_cv_predictions.json'
    with open(metrics_path, 'w', encoding='utf-8') as fh:
        json.dump({
            'model': model_name,
            'k': k,
            'folds': folds_video,
            'window_folds': folds_window,
            'mean': v_mean,
            'std': v_std,
            'window_mean': w_mean,
            'window_std': w_std,
        }, fh, indent=2)
    with open(preds_path, 'w', encoding='utf-8') as fh:
        json.dump({
            'video_id': all_vid,
            'y_true': all_true,
            'y_prob': all_prob,
            'category': all_cat,
        }, fh, indent=2)

    print(f"\nSaved CV metrics to {metrics_path}")
    print(f"Saved CV pooled predictions to {preds_path}")
    return metrics_path, preds_path


def run_single_split(model_name, config, sequences, labels, video_ids):
    x = _flatten_sequences(sequences)
    tr, va, te = _grouped_stratified_split(
        video_ids,
        labels,
        config.get('data', {}).get('val_split', 0.15),
        config.get('data', {}).get('test_split', 0.15),
        config.get('seed', 42),
    )

    (x_tr, x_va, x_te), mean, std = _zscore(x[tr], x[va], x[te])
    y_tr, y_va, y_te = labels[tr], labels[va], labels[te]
    vids_te = np.array(video_ids)[te]

    trainer = BaselineTrainer(model_name, config)
    model, thr, scores_te = trainer.fit_predict(x_tr, y_tr, x_va, y_va, x_te)

    w_m, v_m, v_ids, v_true, v_scores = _evaluate_fold(
        vids_te, y_te, scores_te, thr)

    ckpt_dir = Path(config.get('checkpoint', {}).get(
        'save_dir', 'experiments/checkpoints_temporal')).parent / 'checkpoints_baselines'
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = ckpt_dir / f'{model_name}_best.pth'
    torch.save({
        'model': model_name,
        'state_dict': model.state_dict(),
        'threshold': thr,
        'mean': mean,
        'std': std,
        'input_dim': int(x_tr.shape[1]),
    }, ckpt_path)

    out_dir = Path(config.get('logging', {}).get(
        'plots_dir', 'experiments/plots_temporal')).parent / 'plots_baselines'
    out_dir.mkdir(parents=True, exist_ok=True)
    metrics_path = out_dir / f'{model_name}_single_split_metrics.json'
    with open(metrics_path, 'w', encoding='utf-8') as fh:
        json.dump({
            'model': model_name,
            'threshold': thr,
            'window_level': w_m,
            'video_level': v_m,
            'video_id': v_ids,
            'video_y_true': v_true.tolist(),
            'video_y_prob': v_scores.tolist(),
        }, fh, indent=2)

    print(f"Saved checkpoint to {ckpt_path}")
    print(f"Saved metrics to {metrics_path}")
    return ckpt_path, metrics_path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', type=str, required=True,
                        choices=['ae', 'vae', 'mlp'])
    parser.add_argument('--config', type=str,
                        default='config/temporal_config.yaml')
    parser.add_argument('--cv', type=int, default=0,
                        help='If >1, run k-fold grouped CV.')
    args = parser.parse_args()

    with open(args.config, 'r', encoding='utf-8') as fh:
        config = yaml.safe_load(fh)

    np.random.seed(config.get('seed', 42))
    torch.manual_seed(config.get('seed', 42))

    sequences, labels, video_ids = load_processed_data(
        Path(config['data']['processed_dir']),
        Path(config['data']['annotations_file']),
        max_windows_per_video=config['data'].get('max_windows_per_video', 0),
    )

    if args.cv and args.cv > 1:
        config.setdefault('baselines', {})['cv_folds'] = int(args.cv)
        run_cv(args.model, config, sequences, labels, video_ids)
    else:
        run_single_split(args.model, config, sequences, labels, video_ids)


if __name__ == '__main__':
    main()