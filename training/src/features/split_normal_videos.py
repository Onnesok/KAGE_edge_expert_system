"""
Split long Normal videos into short, independent sub-clips.

Why: the dataset has only 19 distinct Normal source videos (each ~5-12 min)
vs 180 Anomaly clips (~1 min). At the video level the model sees very little
Normal *variety*, so it over-predicts anomaly. Cutting each long Normal
recording into many ~60s clips yields ~190 Normal videos that match the
anomaly count and duration, giving the model far more independent Normal
examples -- without recording anything new.

Each sub-clip is named ``<source_stem>__clipNN.mp4`` so the training code can
group clips from the same recording into the SAME cross-validation fold
(see src/utils/dataset.py:_group_of), preventing leakage.

Originals are MOVED (not deleted) to a backup dir outside the dataset tree so
they are not processed twice. Stale per-source .pkl caches are removed.

Usage:
    python -m src.features.split_normal_videos \
        --dataset Thesis_dataset --clip-seconds 60 --min-seconds 25
"""

import argparse
import shutil
from pathlib import Path

import cv2


def _iter_normal_videos(dataset_dir: Path):
    for video in dataset_dir.rglob("*.mp4"):
        if video.parent.name.strip().lower() == "normal" \
                and "__clip" not in video.stem:
            yield video


def _duration_seconds(video_path: Path) -> float:
    """Return video duration in seconds (0.0 if unreadable)."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return 0.0
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    cap.release()
    return float(frames) / float(fps) if fps else 0.0


def split_video(video_path: Path, clip_seconds: int, min_seconds: int):
    """Write non-overlapping sub-clips next to the source. Returns count."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        print(f"  ! could not open {video_path}")
        return 0
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    frames_per_clip = int(round(fps * clip_seconds))
    min_frames = int(round(fps * min_seconds))
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")

    clip_idx, frame_in_clip, written = 0, 0, 0
    writer = None

    def open_writer(idx):
        out = video_path.with_name(f"{video_path.stem}__clip{idx:02d}.mp4")
        return cv2.VideoWriter(str(out), fourcc, fps, (width, height)), out

    pending_path = None
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if writer is None:
            writer, pending_path = open_writer(clip_idx)
            frame_in_clip = 0
        writer.write(frame)
        frame_in_clip += 1
        if frame_in_clip >= frames_per_clip:
            writer.release()
            writer = None
            written += 1
            clip_idx += 1

    # Handle the trailing partial clip.
    if writer is not None:
        writer.release()
        if frame_in_clip >= min_frames:
            written += 1
        elif pending_path is not None:
            # Too short to be useful -> discard.
            Path(pending_path).unlink(missing_ok=True)
    cap.release()
    return written


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="Thesis_dataset")
    parser.add_argument("--clip-seconds", type=int, default=60)
    parser.add_argument("--min-seconds", type=int, default=25,
                        help="Drop a trailing clip shorter than this.")
    parser.add_argument("--keep-below-seconds", type=float, default=90.0,
                        help="Videos at or below this duration are already "
                             "short enough and are left untouched (not split, "
                             "not moved). Default 90s keeps ~1-min clips as-is "
                             "while splitting the 5-12 min recordings.")
    parser.add_argument("--processed-dir", default="data/processed",
                        help="Remove stale per-source .pkl caches here.")
    parser.add_argument("--backup-dir", default="_normal_originals",
                        help="Where originals are moved after splitting.")
    args = parser.parse_args()

    dataset_dir = Path(args.dataset)
    processed_dir = Path(args.processed_dir)
    backup_dir = Path(args.backup_dir)

    sources = list(_iter_normal_videos(dataset_dir))
    if not sources:
        print("No un-split Normal videos found. Nothing to do.")
        return

    # Only split recordings that are actually long. Videos already around a
    # minute are independent examples and must be left exactly as they are.
    long_sources, short_kept = [], []
    for src in sources:
        if _duration_seconds(src) <= args.keep_below_seconds:
            short_kept.append(src)
        else:
            long_sources.append(src)

    print(f"{len(sources)} Normal videos found: "
          f"{len(long_sources)} long (> {args.keep_below_seconds:.0f}s, will "
          f"split into ~{args.clip_seconds}s clips), "
          f"{len(short_kept)} already short (left untouched).\n")
    if not long_sources:
        print("Nothing to split. All Normal videos are already short.")
        return

    total_clips = 0
    for src in long_sources:
        n = split_video(src, args.clip_seconds, args.min_seconds)
        total_clips += n
        print(f"  {src.relative_to(dataset_dir)} -> {n} clips")

        # Remove the stale .pkl cache for the source (its clips get new ones).
        stale = processed_dir / f"{src.stem}.pkl"
        if stale.exists():
            stale.unlink()

        # Move the original out of the dataset tree so it is not reprocessed.
        rel = src.relative_to(dataset_dir)
        dest = backup_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dest))

    print(f"\nDone. Created {total_clips} Normal clips from "
          f"{len(long_sources)} long sources. Originals moved to {backup_dir}.")
    if short_kept:
        print(f"Left {len(short_kept)} already-short Normal videos untouched.")
    print("Next:")
    print("  1) python -m src.data.organize_dataset")
    print("  2) python -m src.features.process_videos "
          "--config config/temporal_config.yaml   (no --overwrite: only "
          "new clips are processed)")
    print("  3) python -m src.train --config config/temporal_config.yaml "
          "--cv 5  &&  python -m src.plot_cv --config "
          "config/temporal_config.yaml")


if __name__ == "__main__":
    main()
