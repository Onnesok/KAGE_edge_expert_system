"""
Batch Anomaly Detection Tool
Automatically test anomaly detection on all videos in the training dataset.
"""
from pathlib import Path
import sys

# Add training/src to path
ROOT = Path(__file__).resolve().parents[1]
TRAINING_ROOT = ROOT / "training"
sys.path.insert(0, str(TRAINING_ROOT / "src"))

from inference.realtime_detect import AnomalyDetector


def batch_detect_videos(
    dataset_path: Path = None,
    threshold_scale: float = 1.0,
    config_path: Path = None,
    checkpoint_path: Path = None,
    visual: bool = True
):
    """
    Run anomaly detection on all videos in the training dataset.
    
    Args:
        dataset_path: Path to Thesis_dataset folder (default: training/Thesis_dataset)
        threshold_scale: Threshold multiplier (default: 1.0). For classifiers this is typically unused.
        config_path: Path to config (default: training/config/supervised_config.yaml)
        checkpoint_path: Path to model checkpoint (default: models/anomaly_detector.pth)
        visual: Whether to show detection window (default: True)
    """
    if dataset_path is None:
        dataset_path = TRAINING_ROOT / "Thesis_dataset"
    if config_path is None:
        config_path = TRAINING_ROOT / "config" / "supervised_config.yaml"
    if checkpoint_path is None:
        checkpoint_path = ROOT / "models" / "anomaly_detector.pth"
    
    print("="*60)
    print("BATCH ANOMALY DETECTION")
    print("="*60)
    print(f"Dataset: {dataset_path}")
    print(f"Threshold Scale: {threshold_scale}x")
    print(f"Checkpoint: {checkpoint_path}")
    print(f"Visual Mode: {'ON' if visual else 'OFF'}")
    print("="*60)
    
    results = []
    
    # Iterate through all anomaly types
    for anomaly_type_dir in sorted(dataset_path.iterdir()):
        if not anomaly_type_dir.is_dir():
            continue
        
        print(f"\n{'='*60}")
        print(f"Testing: {anomaly_type_dir.name}")
        print('='*60)
        
        # Process Normal videos
        normal_dir = anomaly_type_dir / "Normal"
        if not normal_dir.exists():
            normal_dir = anomaly_type_dir / "normal"
        
        if normal_dir.exists():
            print(f"\n--- Normal Videos ---")
            for video_file in sorted(normal_dir.glob("*.mp4")):
                result = _test_single_video(
                    video_file, 
                    config_path, 
                    checkpoint_path, 
                    threshold_scale,
                    expected="NORMAL",
                    visual=visual
                )
                results.append(result)
                status_icon = "✓" if result['correct'] else "✗"
                print(f"  {status_icon} {video_file.name}: {result['detection']} (Expected: NORMAL)")
        
        # Process Anomaly videos
        anomaly_dir = anomaly_type_dir / "Anomaly"
        if not anomaly_dir.exists():
            anomaly_dir = anomaly_type_dir / "anomaly"
        
        if anomaly_dir.exists():
            print(f"\n--- Anomaly Videos ---")
            for video_file in sorted(anomaly_dir.glob("*.mp4")):
                result = _test_single_video(
                    video_file, 
                    config_path, 
                    checkpoint_path, 
                    threshold_scale,
                    expected="ANOMALY",
                    visual=visual
                )
                results.append(result)
                status_icon = "✓" if result['correct'] else "✗"
                print(f"  {status_icon} {video_file.name}: {result['detection']} (Expected: ANOMALY)")
    
    # Print summary
    print(f"\n{'='*60}")
    print("SUMMARY")
    print('='*60)
    
    total = len(results)
    correct = sum(1 for r in results if r['correct'])
    accuracy = (correct / total * 100) if total > 0 else 0
    
    print(f"Total Videos: {total}")
    print(f"Correct: {correct}")
    print(f"Accuracy: {accuracy:.1f}%")
    
    # Breakdown by expected class
    normal_results = [r for r in results if r['expected'] == 'NORMAL']
    anomaly_results = [r for r in results if r['expected'] == 'ANOMALY']
    
    normal_correct = sum(1 for r in normal_results if r['correct'])
    anomaly_correct = sum(1 for r in anomaly_results if r['correct'])
    
    print(f"\nNormal Videos: {normal_correct}/{len(normal_results)} correct")
    print(f"Anomaly Videos: {anomaly_correct}/{len(anomaly_results)} correct")
    
    print('='*60)
    
    return results


def _test_single_video(video_path, config_path, checkpoint_path, threshold_scale, expected, visual=True):
    """Test a single video and return detection result."""
    try:
        detector = AnomalyDetector(
            str(config_path),
            str(checkpoint_path),
            str(video_path),
            threshold_scale,
            stop_event=None
        )
        
        # Run detection (visual or headless)
        if visual:
            print(f"    Running visual detection on {video_path.name}...")
            anomaly_detected = detector.run()
        else:
            anomaly_detected = detector.run_headless()
        
        detection = "ANOMALY" if anomaly_detected else "NORMAL"
        correct = (detection == expected)
        
        return {
            'video': video_path.name,
            'detection': detection,
            'expected': expected,
            'correct': correct
        }
    except Exception as e:
        print(f"    ERROR: {e}")
        return {
            'video': video_path.name,
            'detection': "ERROR",
            'expected': expected,
            'correct': False
        }


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--threshold_scale', type=float, default=5.0)
    args = parser.parse_args()
    
    batch_detect_videos(threshold_scale=args.threshold_scale)
