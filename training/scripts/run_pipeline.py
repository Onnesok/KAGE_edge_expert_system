"""
End-to-end pipeline runner for the temporal anomaly detector.

Steps:
    1. process : extract sequence features from raw videos -> data/processed
    2. train   : train the BiLSTM classifier
    3. evaluate: score the held-out test split and save plots/metrics

Examples:
    python scripts/run_pipeline.py --all
    python scripts/run_pipeline.py --process --overwrite
    python scripts/run_pipeline.py --train --evaluate
"""

import argparse
import sys
from pathlib import Path

TRAIN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TRAIN_DIR))

from src.features.process_videos import process_videos   # noqa: E402
from src.train import main as train_main                 # noqa: E402
from src.evaluate import evaluate                         # noqa: E402

CONFIG = str(TRAIN_DIR / "config" / "temporal_config.yaml")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=CONFIG)
    parser.add_argument("--process", action="store_true")
    parser.add_argument("--train", action="store_true")
    parser.add_argument("--evaluate", action="store_true")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--overwrite", action="store_true",
                        help="Reprocess videos even if features exist")
    args = parser.parse_args()

    do_process = args.process or args.all
    do_train = args.train or args.all
    do_eval = args.evaluate or args.all
    if not (do_process or do_train or do_eval):
        parser.error("Choose at least one of --process/--train/--evaluate/--all")

    # Run relative to the training directory so config paths resolve.
    import os
    os.chdir(TRAIN_DIR)

    if do_process:
        print("\n=== STEP 1: Feature extraction ===")
        process_videos(args.config, overwrite=args.overwrite)
    if do_train:
        print("\n=== STEP 2: Training ===")
        sys.argv = ["train", "--config", args.config]
        train_main()
    if do_eval:
        print("\n=== STEP 3: Evaluation ===")
        evaluate(args.config)


if __name__ == "__main__":
    main()
