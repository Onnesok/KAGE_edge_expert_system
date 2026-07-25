"""
Sequence feature extraction for temporal anomaly detection.

Each sliding window is encoded as a *sequence* of per-bin feature vectors
with shape (seq_len, feature_dim). A recurrent model then reads this
sequence, allowing it to learn duration- and order-based behaviour
(motion freeze, prolonged bed occupancy, task abandonment) that a single
aggregated vector cannot represent.

Input video data (produced by process_videos.py) is expected as:
    {
        'detections': [ {'boxes': [{'bbox':[x1,y1,x2,y2], 'class':'person',
                                    'confidence':float, 'track_id':int}, ...]},
                        ... one dict per frame ... ],
        'tracks':     [ {'track_id':int, 'frame':int, 'bbox':[...],
                         'velocity':float}, ... ],
        'poses':      [ {'frame':int, 'track_id':int,
                         'keypoints': (17,3) list}, ... ],
        'metadata':   {'video_id':str, 'fps':float, 'frame_width':int,
                       'frame_height':int, 'timestamp':float, 'camera_id':int},
    }
"""

import numpy as np
from typing import Dict, List


class FeatureExtractor:
    """Extract per-bin sequence features from processed video data."""

    def __init__(self, config):
        f = config['features']
        self.fps = f['fps']
        self.window_size = f['window_size']
        self.stride = f['stride']
        self.seq_len = f['seq_len']

        self.extract_temporal = f.get('temporal', True)
        self.extract_spatial = f.get('spatial', True)
        self.extract_kinematic = f.get('kinematic', True)
        self.extract_interaction = f.get('interaction', True)
        self.extract_context = f.get('context', True)
        self.extract_flow = f.get('optical_flow', False)
        self.flow_downscale_width = f.get('flow_downscale_width', 320)

        self.zones = f.get('zones', {'living_zone': [[0, 0, 1920, 1080]]})
        self.engagement_threshold = f.get('engagement_threshold', 100)

        self.window_frames = int(self.window_size * self.fps)
        self.stride_frames = max(1, int(self.stride * self.fps))
        # Frames per temporal bin (>=1)
        self.bin_frames = max(1, self.window_frames // self.seq_len)

        # Stable, sorted feature name list (computed lazily)
        self._feature_names = None

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def extract_windows(self, video_data: Dict) -> List[Dict]:
        """Slide a window over the video and build a sequence per window."""
        detections = video_data['detections']
        metadata = video_data['metadata']
        total_frames = len(detections)

        # Index tracks/poses by frame for O(1) lookups.
        tracks_by_frame = self._index_by_frame(video_data.get('tracks', []))
        poses_by_frame = self._index_by_frame(video_data.get('poses', []))
        flow_by_frame = self._index_by_frame(video_data.get('flow', []))

        windows = []
        if total_frames < self.window_frames:
            return windows

        for start in range(0, total_frames - self.window_frames + 1,
                            self.stride_frames):
            end = start + self.window_frames
            sequence = self._build_sequence(
                start, end, detections, tracks_by_frame,
                poses_by_frame, flow_by_frame, metadata
            )
            # Skip windows where no person is ever detected.
            if sequence is None:
                continue
            windows.append({
                'video_id': metadata.get('video_id', 'unknown'),
                'start_frame': start,
                'end_frame': end,
                'start_time': start / self.fps,
                'end_time': end / self.fps,
                'sequence': sequence,  # (seq_len, feature_dim)
            })
        return windows

    def get_feature_dim(self) -> int:
        """Number of features per timestep."""
        return len(self._names())

    def get_feature_names(self) -> List[str]:
        return list(self._names())

    # ------------------------------------------------------------------ #
    # Sequence / bin construction
    # ------------------------------------------------------------------ #
    def _build_sequence(self, start, end, detections, tracks_by_frame,
                        poses_by_frame, flow_by_frame, metadata):
        names = self._names()
        seq = np.zeros((self.seq_len, len(names)), dtype=np.float32)
        any_person = False

        for b in range(self.seq_len):
            bin_start = start + b * self.bin_frames
            bin_end = min(bin_start + self.bin_frames, end)
            if bin_start >= end:
                bin_start = end - 1
                bin_end = end

            feat = self._bin_features(
                bin_start, bin_end, detections, tracks_by_frame,
                poses_by_frame, flow_by_frame, metadata
            )
            if feat.get('presence_ratio', 0.0) > 0:
                any_person = True
            seq[b] = np.array([feat.get(n, 0.0) for n in names],
                              dtype=np.float32)

        return seq if any_person else None

    def _bin_features(self, bin_start, bin_end, detections, tracks_by_frame,
                     poses_by_frame, flow_by_frame, metadata):
        feat = {}
        frame_idxs = list(range(bin_start, bin_end))
        n_frames = max(1, len(frame_idxs))

        # Collect bin-local structures
        bin_tracks = []
        bin_poses = []
        bin_flow = []
        person_frame_count = 0
        for fi in frame_idxs:
            bin_tracks.extend(tracks_by_frame.get(fi, []))
            bin_poses.extend(poses_by_frame.get(fi, []))
            bin_flow.extend(flow_by_frame.get(fi, []))
            det = detections[fi] if fi < len(detections) else {'boxes': []}
            if any(b.get('class') == 'person' for b in det.get('boxes', [])):
                person_frame_count += 1

        if self.extract_temporal:
            vels = [t.get('velocity', 0.0) for t in bin_tracks]
            ids = {t['track_id'] for t in bin_tracks}
            feat['num_persons'] = float(len(ids))
            feat['activity_level'] = float(np.mean(vels)) if vels else 0.0
            feat['activity_std'] = float(np.std(vels)) if len(vels) > 1 else 0.0
            feat['presence_ratio'] = person_frame_count / n_frames

        if self.extract_spatial:
            self._spatial(feat, bin_tracks)

        if self.extract_kinematic:
            vels = [t.get('velocity', 0.0) for t in bin_tracks]
            feat['velocity_mean'] = float(np.mean(vels)) if vels else 0.0
            feat['velocity_std'] = float(np.std(vels)) if len(vels) > 1 else 0.0
            feat['velocity_max'] = float(np.max(vels)) if vels else 0.0
            feat['pose_motion'] = self._pose_motion(bin_poses)

        if self.extract_interaction:
            self._interaction(feat, detections, frame_idxs, n_frames)

        if self.extract_context:
            self._context(feat, metadata, bin_start)

        if self.extract_flow:
            self._flow(feat, bin_flow)

        return feat

    # ------------------------------------------------------------------ #
    # Feature groups
    # ------------------------------------------------------------------ #
    def _spatial(self, feat, bin_tracks):
        zone_counts = {z: 0 for z in self.zones}
        xs, ys = [], []
        for t in bin_tracks:
            bbox = t.get('bbox')
            if not bbox:
                continue
            cx = (bbox[0] + bbox[2]) / 2.0
            cy = (bbox[1] + bbox[3]) / 2.0
            xs.append(cx)
            ys.append(cy)
            for zname, bounds in self.zones.items():
                if self._point_in_zone(cx, cy, bounds):
                    zone_counts[zname] += 1
                    break
        total = max(1, len(bin_tracks))
        for zname in self.zones:
            feat[f'zone_{zname}'] = zone_counts[zname] / total
        feat['position_mean_x'] = float(np.mean(xs)) if xs else 0.0
        feat['position_std_x'] = float(np.std(xs)) if len(xs) > 1 else 0.0
        feat['position_mean_y'] = float(np.mean(ys)) if ys else 0.0
        feat['position_std_y'] = float(np.std(ys)) if len(ys) > 1 else 0.0

    def _pose_motion(self, bin_poses):
        """Mean frame-to-frame keypoint displacement within the bin."""
        if len(bin_poses) < 2:
            return 0.0
        # Group keypoints by frame, average across persons per frame.
        by_frame = {}
        for p in bin_poses:
            kp = np.asarray(p.get('keypoints'), dtype=np.float32)
            if kp.size == 0:
                continue
            by_frame.setdefault(p['frame'], []).append(kp[:, :2])
        frames = sorted(by_frame)
        if len(frames) < 2:
            return 0.0
        means = [np.mean(np.stack(by_frame[f]), axis=0) for f in frames]
        diffs = [np.linalg.norm(means[i] - means[i - 1])
                 for i in range(1, len(means))]
        return float(np.mean(diffs)) if diffs else 0.0

    def _interaction(self, feat, detections, frame_idxs, n_frames):
        distances = []
        engaged = 0
        object_frames = 0
        unattended_frames = 0
        obj_counts = []
        for fi in frame_idxs:
            det = detections[fi] if fi < len(detections) else {'boxes': []}
            boxes = det.get('boxes', [])
            persons = [b for b in boxes if b.get('class') == 'person']
            objects = [b for b in boxes if b.get('class') != 'person']
            obj_counts.append(len(objects))
            if objects:
                object_frames += 1
            frame_min = None
            for pb in persons:
                pc = self._center(pb['bbox'])
                for ob in objects:
                    oc = self._center(ob['bbox'])
                    d = float(np.hypot(pc[0] - oc[0], pc[1] - oc[1]))
                    distances.append(d)
                    frame_min = d if frame_min is None else min(frame_min, d)
            attended = (frame_min is not None
                        and frame_min < self.engagement_threshold)
            if attended:
                engaged += 1
            # Abandonment cue: an object is visible but nobody is engaged
            # with it (person far away, or no person in frame at all).
            elif objects:
                unattended_frames += 1
        feat['hand_object_distance_min'] = (
            float(np.min(distances)) if distances else 999.0)
        feat['object_engagement_ratio'] = engaged / n_frames
        feat['num_objects'] = float(np.mean(obj_counts)) if obj_counts else 0.0
        feat['object_present_ratio'] = object_frames / n_frames
        feat['unattended_object_ratio'] = unattended_frames / n_frames

    def _context(self, feat, metadata, bin_start):
        base_ts = metadata.get('timestamp', 0) or 0
        ts = base_ts + bin_start / self.fps
        hour = (ts // 3600) % 24
        feat['hour_sin'] = float(np.sin(2 * np.pi * hour / 24))
        feat['hour_cos'] = float(np.cos(2 * np.pi * hour / 24))

    def _flow(self, feat, bin_flow):
        """Aggregate dense optical-flow magnitude over the bin's frames."""
        if bin_flow:
            means = [r.get('flow_mean', 0.0) for r in bin_flow]
            maxes = [r.get('flow_max', 0.0) for r in bin_flow]
            stds = [r.get('flow_std', 0.0) for r in bin_flow]
            feat['flow_mean'] = float(np.mean(means))
            feat['flow_max'] = float(np.max(maxes))
            feat['flow_std'] = float(np.mean(stds))
        else:
            feat['flow_mean'] = 0.0
            feat['flow_max'] = 0.0
            feat['flow_std'] = 0.0

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _center(bbox):
        return ((bbox[0] + bbox[2]) / 2.0, (bbox[1] + bbox[3]) / 2.0)

    @staticmethod
    def _index_by_frame(items):
        out = {}
        for it in items:
            out.setdefault(it['frame'], []).append(it)
        return out

    @staticmethod
    def _point_in_zone(x, y, bounds):
        if len(bounds) >= 1 and len(bounds[0]) == 4:
            x1, y1, x2, y2 = bounds[0]
            return x1 <= x <= x2 and y1 <= y <= y2
        return False

    def _names(self):
        """Deterministic, sorted feature-name list for one timestep."""
        if self._feature_names is not None:
            return self._feature_names
        names = []
        if self.extract_temporal:
            names += ['num_persons', 'activity_level', 'activity_std',
                      'presence_ratio']
        if self.extract_spatial:
            names += [f'zone_{z}' for z in self.zones]
            names += ['position_mean_x', 'position_std_x',
                      'position_mean_y', 'position_std_y']
        if self.extract_kinematic:
            names += ['velocity_mean', 'velocity_std', 'velocity_max',
                      'pose_motion']
        if self.extract_interaction:
            names += ['hand_object_distance_min', 'object_engagement_ratio',
                      'num_objects', 'object_present_ratio',
                      'unattended_object_ratio']
        if self.extract_context:
            names += ['hour_sin', 'hour_cos']
        if self.extract_flow:
            names += ['flow_mean', 'flow_max', 'flow_std']
        self._feature_names = sorted(names)
        return self._feature_names
