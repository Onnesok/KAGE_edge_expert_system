"""
Dataset loading and split logic for the temporal anomaly detector.

Two important fixes vs. the previous pipeline:
  * Samples are SEQUENCES of shape (seq_len, feature_dim), not single
    aggregated vectors.
  * Train/val/test splits are grouped BY VIDEO and stratified by the
    video-level label. The old code split windows randomly, leaking
    windows from the same video into both train and test, which inflates
    and distorts metrics.
"""

import pickle
from pathlib import Path
from typing import List

import numpy as np
import pandas as pd
import torch
from torch.utils.data import Dataset, DataLoader


class SequenceDataset(Dataset):
    """Holds (N, seq_len, feature_dim) sequences and (N,) labels."""

    def __init__(self, sequences, labels):
        self.sequences = torch.as_tensor(np.asarray(sequences),
                                         dtype=torch.float32)
        self.labels = torch.as_tensor(np.asarray(labels), dtype=torch.long)

    def __len__(self):
        return len(self.sequences)

    def __getitem__(self, idx):
        return self.sequences[idx], self.labels[idx]


# ---------------------------------------------------------------------- #
# Loading
# ---------------------------------------------------------------------- #
def load_processed_data(processed_dir: Path, annotation_file: Path = None,
                        max_windows_per_video: int = 0):
    """Load all processed windows into arrays.

    Args:
        max_windows_per_video: if > 0, evenly subsample at most this many
            windows from each video. This prevents long videos (e.g. 10-min
            normal clips) from dominating the window pool, which biases a
            video-level task. 0 = keep all windows.

    Returns:
        sequences: (N, seq_len, feature_dim) float32
        labels:    (N,) int64  (0 normal, 1 anomaly)
        video_ids: (N,) list[str]
    """
    processed_dir = Path(processed_dir)
    files = sorted(processed_dir.glob("*.pkl"))
    if not files:
        raise ValueError(f"No feature files found in {processed_dir}. "
                         f"Run process_videos.py first.")

    label_map = (_build_label_map(Path(annotation_file))
                 if annotation_file and Path(annotation_file).exists()
                 else {})

    sequences, labels, video_ids = [], [], []
    unmatched = set()
    capped = 0
    for fp in files:
        with open(fp, 'rb') as fh:
            data = pickle.load(fh)
        vid = data.get('video_id', fp.stem)
        vid_label = label_map.get(_norm_id(vid))
        if vid_label is None:
            # When an annotation table is provided, a video with no match is
            # ambiguous (we cannot assume it is normal). Skip it rather than
            # silently mislabelling anomalous clips as normal.
            if label_map:
                unmatched.add(vid)
                continue
            vid_label = 0  # no annotations at all -> treat everything normal

        windows = data.get('windows', [])
        if max_windows_per_video and len(windows) > max_windows_per_video:
            # Evenly spaced indices preserve temporal coverage of the clip.
            idx = np.linspace(0, len(windows) - 1, max_windows_per_video)
            idx = np.unique(idx.round().astype(int))
            windows = [windows[i] for i in idx]
            capped += 1

        for w in windows:
            sequences.append(np.asarray(w['sequence'], dtype=np.float32))
            labels.append(int(vid_label))
            video_ids.append(vid)

    if not sequences:
        raise ValueError("No windows loaded; check processing/annotations.")

    sequences = np.stack(sequences).astype(np.float32)
    labels = np.asarray(labels, dtype=np.int64)

    print(f"Loaded {len(sequences)} windows "
          f"(shape {sequences.shape[1:]}) from {len(files)} videos.")
    print(f"  Normal: {(labels == 0).sum()}  Anomaly: {(labels == 1).sum()}")
    if capped:
        print(f"  Capped windows on {capped} videos "
              f"(max_windows_per_video={max_windows_per_video}).")
    if unmatched:
        print(f"  Warning: {len(unmatched)} videos had no annotation match "
              f"and were SKIPPED. Example: {sorted(unmatched)[:3]}")
    return sequences, labels, video_ids


def _build_label_map(annotation_file: Path):
    """Map normalised video_id -> 0/1 from the annotation CSV."""
    df = pd.read_csv(annotation_file)
    label_map = {}
    for _, row in df.iterrows():
        vid = _norm_id(row['video_id'])
        atype = str(row.get('anomaly_type', '')).strip().lower()
        label_map[vid] = 0 if atype == 'normal' else 1
    return label_map


def build_category_map(annotation_file: Path):
    """Map normalised video_id -> anomaly category (str) from the CSV.

    Each category folder holds matched Normal + Anomaly clips, so both the
    normal and anomalous clips of one behaviour share the same ``category``.
    This lets evaluation report metrics per anomaly type (the model is still
    binary; we just slice its predictions by category).
    """
    annotation_file = Path(annotation_file)
    if not annotation_file.exists():
        return {}
    df = pd.read_csv(annotation_file)
    cat_map = {}
    for _, row in df.iterrows():
        vid = _norm_id(row['video_id'])
        cat = str(row.get('category', '')).strip()
        if not cat or cat.lower() == 'nan':
            cat = str(row.get('anomaly_type', 'unknown')).strip()
        cat_map[vid] = cat or 'unknown'
    return cat_map


def _norm_id(video_id):
    return Path(str(video_id)).stem


# ---------------------------------------------------------------------- #
# Normalisation
# ---------------------------------------------------------------------- #
def normalize_features(seq, mean=None, std=None):
    """Z-score per feature using stats over (samples * time)."""
    if mean is None or std is None:
        flat = seq.reshape(-1, seq.shape[-1])
        mean = flat.mean(axis=0)
        std = flat.std(axis=0)
        std[std < 1e-6] = 1.0
    return (seq - mean) / std, mean, std


# ---------------------------------------------------------------------- #
# Splitting (grouped by video, stratified by video label)
# ---------------------------------------------------------------------- #
CLIP_DELIM = "__clip"


def _group_of(video_id: str) -> str:
    """Source-video group for a (possibly split) clip.

    Clips produced by the normal-video splitter are named
    ``<source_stem>__clipNN``. They must stay in the SAME cross-validation
    fold to avoid leaking near-duplicate segments of one recording across
    train/test. For unsplit videos the group is just the video_id.
    """
    return str(video_id).split(CLIP_DELIM)[0]


def _grouped_stratified_split(video_ids, labels, val_split, test_split, seed):
    """Return train/val/test index arrays, splitting whole SOURCE videos."""
    rng = np.random.RandomState(seed)

    vids = np.array(video_ids)
    groups = np.array([_group_of(v) for v in vids])
    uniq = np.unique(groups)
    # One label per source group (all clips of a source share its label).
    grp_label = {g: int(np.round(labels[groups == g].mean())) for g in uniq}

    train_v, val_v, test_v = [], [], []
    for cls in (0, 1):
        members = [g for g in uniq if grp_label[g] == cls]
        rng.shuffle(members)
        n = len(members)
        n_test = max(1, int(round(n * test_split))) if n > 1 else 0
        n_val = max(1, int(round(n * val_split))) if n > 2 else 0
        test_v += members[:n_test]
        val_v += members[n_test:n_test + n_val]
        train_v += members[n_test + n_val:]

    def idx_for(glist):
        mask = np.isin(groups, list(glist))
        return np.where(mask)[0]

    return idx_for(train_v), idx_for(val_v), idx_for(test_v)


def create_dataloaders(sequences, labels, video_ids, config):
    """Build train/val/test loaders with grouped split + normalisation."""
    seed = config['seed']
    val_split = config['data'].get('val_split', 0.15)
    test_split = config['data'].get('test_split', 0.15)

    tr, va, te = _grouped_stratified_split(
        video_ids, labels, val_split, test_split, seed)

    return build_loaders_from_indices(sequences, labels, tr, va, te, config)


def grouped_kfold(video_ids, labels, k, seed, val_split=0.15):
    """Yield (train_idx, val_idx, test_idx, test_video_ids) for k folds.

    Videos (not windows) are partitioned into k stratified folds. Each fold
    is the held-out test set once; a small stratified slice of the remaining
    training videos forms the validation set for early stopping. This uses
    ALL videos for evaluation across folds, giving a stable estimate instead
    of one noisy 36-video test split.
    """
    rng = np.random.RandomState(seed)
    vids = np.array(video_ids)
    groups = np.array([_group_of(v) for v in vids])
    uniq = np.unique(groups)
    vid_label = {g: int(np.round(labels[groups == g].mean())) for g in uniq}

    # Build k stratified folds of SOURCE groups (clips of one source stay
    # together to avoid cross-fold leakage).
    folds = [[] for _ in range(k)]
    for cls in (0, 1):
        members = [g for g in uniq if vid_label[g] == cls]
        rng.shuffle(members)
        for i, v in enumerate(members):
            folds[i % k].append(v)

    def idx_for(vlist):
        return np.where(np.isin(groups, list(vlist)))[0]

    for f in range(k):
        test_v = folds[f]
        train_pool = [v for i in range(k) if i != f for v in folds[i]]

        # Carve a stratified val set out of the training pool.
        val_v = []
        pool_by_cls = {0: [v for v in train_pool if vid_label[v] == 0],
                       1: [v for v in train_pool if vid_label[v] == 1]}
        for cls in (0, 1):
            members = pool_by_cls[cls]
            rng.shuffle(members)
            n_val = max(1, int(round(len(members) * val_split)))
            val_v += members[:n_val]
        train_v = [v for v in train_pool if v not in set(val_v)]

        yield (idx_for(train_v), idx_for(val_v), idx_for(test_v),
               list(test_v))


def build_loaders_from_indices(sequences, labels, tr, va, te, config):
    """Build loaders + normalisation + class weights from index arrays."""
    x_tr, mean, std = normalize_features(sequences[tr])
    x_va, _, _ = normalize_features(sequences[va], mean, std)
    x_te, _, _ = normalize_features(sequences[te], mean, std)

    y_tr, y_va, y_te = labels[tr], labels[va], labels[te]

    print("\nSplit (by video, no leakage):")
    for name, y in (("train", y_tr), ("val", y_va), ("test", y_te)):
        print(f"  {name:5s}: {len(y):5d} windows "
              f"(normal {int((y == 0).sum())}, anomaly {int((y == 1).sum())})")

    # Class weights from training distribution.
    class_weights = None
    if config['training'].get('class_weights') == 'auto':
        classes, counts = np.unique(y_tr, return_counts=True)
        total = len(y_tr)
        w = {int(c): total / (len(classes) * cnt)
             for c, cnt in zip(classes, counts)}
        class_weights = torch.tensor(
            [w.get(0, 1.0), w.get(1, 1.0)], dtype=torch.float32)
        print(f"  Class weights: {class_weights.tolist()}")

    bs = config['training']['batch_size']
    nw = int(config['training'].get('num_workers', 0))
    pin = bool(config['training'].get('pin_memory', True))

    def loader(x, y, shuffle):
        return DataLoader(SequenceDataset(x, y), batch_size=bs,
                          shuffle=shuffle, num_workers=nw, pin_memory=pin)

    train_loader = loader(x_tr, y_tr, True)
    val_loader = loader(x_va, y_va, False)
    test_loader = loader(x_te, y_te, False)

    norm_params = {'mean': mean.tolist(), 'std': std.tolist()}
    return train_loader, val_loader, test_loader, norm_params, class_weights

