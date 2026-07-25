# Training & Validation Guide

How to add a new anomaly type, prepare its videos, and train / validate the
temporal anomaly detector. Run **every command from this `training/` folder.**

The dataset lives in `Thesis_dataset/` with this layout:

```
Thesis_dataset/
  <participant>/
    <category>/            e.g. book abandonment, motion freeze
      Anomaly/             *.mp4  (the abnormal behaviour)
      Normal/              *.mp4  (matching normal behaviour)
```

A new type = a new `<category>` folder with `Anomaly/` and `Normal/`
sub-folders. Category folder names can have spaces; they are normalised
automatically (`book abandonment` -> `book_abandonment`).

---

## TL;DR — adding one new type

```powershell
# 0) Put the videos in Thesis_dataset/onon/<new type>/{Anomaly,Normal}/

# 1) Split ONLY long Normal videos into ~1-min clips (skips clips already ~1 min)
python -m src.features.split_normal_videos --keep-below-seconds 90

# 2) Rebuild the annotation table (whole dataset)
python -m src.data.organize_dataset

# 3) Extract features for the NEW videos only (existing .pkl are reused)
python -m src.features.process_videos --config config/temporal_config.yaml

# 4a) Validate THIS type on its own (binary: this anomaly vs its normal)
python -m src.data.organize_dataset --categories <new_type>
python -m src.train    --config config/temporal_config.yaml --cv 5
python -m src.plot_cv  --config config/temporal_config.yaml

# 4b) Validate ALL types added so far together
python -m src.data.organize_dataset
python -m src.train    --config config/temporal_config.yaml --cv 5
python -m src.plot_cv  --config config/temporal_config.yaml
```

> After a per-type run (4a), re-run `organize_dataset` with no `--categories`
> before the next step so the full table is restored.

---

## Step 1 — Normal video duration (split only if needed)

Anomaly clips are ~1 min. Normal clips must match: each should be an
**independent ~1-min example**. Some recordings will already be ~1 min; others
(e.g. 6 normal recordings of ~10 min) must be cut into 1-min pieces.

The splitter is **duration-aware** — it checks each Normal video and:

- **<= `--keep-below-seconds` (default 90s):** already short, left untouched.
- **> that:** cut into `--clip-seconds` (default 60s) non-overlapping clips,
  named `<source>__clipNN.mp4`; the original is moved to `_normal_originals/`
  (outside the dataset, so it is not processed twice).

```powershell
# Mixed durations are fine: ~1-min clips are kept, only long ones are cut.
python -m src.features.split_normal_videos `
    --dataset Thesis_dataset `
    --clip-seconds 60 `
    --min-seconds 25 `        # drop a trailing piece shorter than this
    --keep-below-seconds 90   # videos <= 90s are treated as already short
```

Why split: the model learns "normal" from the number of **distinct** Normal
clips, not total minutes. One 10-min clip teaches roughly as much as one 1-min
clip. Cutting long recordings into many short clips gives the model more
balanced, independent normal examples.

> Clips from one recording share the prefix before `__clip`. The trainer groups
> them into the **same** cross-validation fold (see `src/utils/dataset.py`
> `_group_of`), so segments of one recording never leak across train/test.

Check durations manually if unsure:

```powershell
python -c "import cv2,glob,os; [print(os.path.relpath(p), round(cv2.VideoCapture(p).get(cv2.CAP_PROP_FRAME_COUNT)/max(cv2.VideoCapture(p).get(cv2.CAP_PROP_FPS),1),1),'s') for p in glob.glob('Thesis_dataset/**/Normal/*.mp4',recursive=True)]"
```

---

## Step 2 — Build annotations

```powershell
python -m src.data.organize_dataset                       # all categories
python -m src.data.organize_dataset --categories motion_freeze book_abandonment
```

Writes `data/annotations/annotations_full.csv`. Each Normal clip is labelled
`normal`; each Anomaly clip is labelled with its category. The trainer only
loads videos that appear in this CSV, so the `--categories` filter is what lets
you train/validate a single type (or any subset) without reprocessing.

---

## Step 3 — Extract features (heavy, GPU)

```powershell
python -m src.features.process_videos --config config/temporal_config.yaml
```

- Runs YOLO11-pose + tracking + optical flow, writes one `.pkl` per video to
  `data/processed/`.
- **Without `--overwrite`** only videos that have no `.pkl` yet are processed —
  so after adding a new type, only the new clips are computed.
- Add `--overwrite` only if you changed feature settings and must recompute
  everything (slow: minutes per video).

### Object detection (all objects in the room)

The pose model only sees **persons**. A second detector (**YOLOE**) runs on
each frame to find the objects in the scene. It has two modes, configured
under `features.object_detection` in `config/temporal_config.yaml`:

```yaml
features:
  object_detection:
    enabled: true
    prompt_free: true                        # detect EVERY object in the room
    model_prompt_free: "yoloe-11s-seg-pf.pt" # built-in ~4.5k-class vocabulary
    model: "yoloe-11s-seg.pt"                # used only if prompt_free: false
    confidence: 0.10                         # low = recall-friendly
    classes:                                 # only used if prompt_free: false
      - book
      - notebook
      - mop
      - broom
      - bucket
      - towel
      - rag
      - bag
      - pillow
```

- **`prompt_free: true` (default)** — uses the prompt-free YOLOE weights and
  detects anything in its built-in **~4,585-class** vocabulary. No list to
  maintain; everything visible in the room is detected. No `CLIP` needed.
- **`prompt_free: false`** — restricts detection to the named `classes`
  (open-vocab text prompts). This path needs the `CLIP` package (`git`
  required) the first time.

Either way this adds five interaction features per timestep, the important
ones being `object_present_ratio` and `unattended_object_ratio` ("an object
is visible but nobody is engaged with it") — the direct signal for
*abandonment*.

> **What it improves (be realistic):** object detection mainly cuts **false
> alarms / improves precision** by telling a true abandonment apart from an
> anomaly clip's normal lead-in. It is **not** expected to dramatically raise
> AUC, which is bounded by normal-behaviour diversity (single subject). Its
> other purpose is enabling the **multi-class** model to tell *which* object
> was abandoned (book vs cleaning tool) — impossible without object input.

> **First run downloads** the YOLOE weights (~27 MB). To disable object
> detection entirely, set `enabled: false`. Note: enabling/disabling or
> switching modes changes the feature set, so you must reprocess with
> `--overwrite`.

> **Speed knob — `detect_every_n_frames`.** The prompt-free detector is the
> heaviest step (it scores ~4,585 classes per frame). Objects barely move
> between adjacent frames, so the detector only runs every Nth frame and the
> boxes are reused in between. `5` is a good balance; raise it (e.g. `10`) for
> faster processing, lower it (`1`) for maximum temporal precision. This only
> affects the object boxes — pose, tracking and optical flow still run on
> **every** frame.

---

## How the 12 subtypes are detected (in detail)

The full taxonomy is **12 subtypes** grouped into **5 categories**. In this
project *subtype = type* — each is one `<category>` folder with `Anomaly/` and
`Normal/` clips.

| # | Category | Subtype | Anomaly in one line |
| --- | --- | --- | --- |
| 1 | Fall Detection | Fall (walking / chair / bed) | High-velocity collapse ending flat on the floor |
| 2 | Task Abandonment | Desk Desertion | Leaves laptop open and walks out of view |
| 3 | Task Abandonment | Book Abandonment | Drops an open book face-down and wanders off |
| 4 | Task Abandonment | Object Slipping | Object falls straight out of the hand to the floor |
| 5 | Task Abandonment | Cleaning Tool Drop Exit | Drops broom/mop mid-task and leaves |
| 6 | Task Abandonment | Bag Abandonment | Leaves a bag on the bed and exits |
| 7 | Motion Freeze | Pathological Freeze | Halts mid-walk, zero velocity for 30 s+ |
| 8 | Environmental Misuse | Furniture-Grasp Walking | Drags hands along furniture edges for support |
| 9 | Environmental Misuse | Furniture Climbing | Stands on table / chair / bed |
| 10 | Environmental Misuse | Unsafe Floor Sitting | Sits flat on the floor for an unusual duration |
| 11 | Environmental Misuse | Violent Movement | Throws / knocks objects around chaotically |
| 12 | Prolonged Bed Occupancy | Bed Stagnation | Lies motionless on the bed for long periods |

### The detection pipeline (what actually fires)

Every clip is turned into a **sequence of per-bin feature vectors**
(`seq_len` steps × 23 features) and read by a **BiLSTM + attention**. The
recurrent model is what makes subtypes separable: it sees *duration* and
*order* (e.g. "engaged → not engaged → person absent" for abandonment, or
"moving → frozen for many bins" for freeze) that a single averaged vector
would wash out.

The 23 per-timestep features come from four signal sources:

- **Pose + tracking (YOLO11-pose):** `velocity_mean/std/max`, `pose_motion`
  (joint micro-movement), `num_persons`, `presence_ratio`, and body position
  `position_mean_x/y`, `position_std_x/y`, `zone_*`.
- **Optical flow (Farneback):** `flow_mean/max/std` — pixel motion energy in
  the person region (catches impacts and thrashing the skeleton misses).
- **Object detection (prompt-free YOLOE):** `num_objects`,
  `object_present_ratio`, `unattended_object_ratio` ("object visible but
  nobody engaged"), `hand_object_distance_min`, `object_engagement_ratio`.
- **Context:** `hour_sin`, `hour_cos`.

### Which features separate each subtype from its normal

| # | Subtype | Discriminating signal vs. its Normal video |
| --- | --- | --- |
| 1 | Fall | `velocity_max` + `flow_max` spike, then `velocity≈0`; body `position_mean_y` ends **low (on floor)**. Normal sit/stand ends with a stable pose in a chair/bed zone, no flat-floor impact. |
| 2 | Desk Desertion | `presence_ratio`/`num_persons` drop to **0** while `object_present_ratio` (laptop) stays high → `unattended_object_ratio` rises. Normal = person stays engaged with the laptop the whole window. |
| 3 | Book Abandonment | Book stays detected but `hand_object_distance_min` grows and `unattended_object_ratio` rises as the person walks away. Normal reading keeps `object_engagement_ratio` high. |
| 4 | Object Slipping | Short `flow_max`/`velocity` burst at hand height, then the object sits on the floor → `unattended_object_ratio` up. Normal carrying keeps the object engaged and moving *with* the person. |
| 5 | Cleaning Tool Drop | Tool detected, then `unattended_object_ratio` rises while the person leaves (`presence_ratio`↓). Normal cleaning keeps tool + person engaged. |
| 6 | Bag Abandonment | Bag present + `unattended_object_ratio` high + person exits. Normal keeps the person near the bag. |
| 7 | Motion Freeze | `velocity_*`, `pose_motion` **and** `flow_mean` all collapse to ≈0 and **stay** there for many bins. Normal pauses keep tiny `pose_motion`/`flow` (phone-checking, head scratch) — the BiLSTM learns "absolute stillness over time" is abnormal. |
| 8 | Furniture-Grasp Walking | Sustained low-but-nonzero `velocity` while `hand_object_distance_min` to furniture stays small across the whole window. Normal walking moves freely, not glued to furniture edges. |
| 9 | Furniture Climbing | Body `position_mean_y` rises **above** normal standing height (person elevated on furniture); abnormal vertical position held over time. Normal stays at ground level / seated. |
| 10 | Unsafe Floor Sitting | Low `velocity`, `position_mean_y` **low (floor)**, held for a long duration, outside chair/bed `zone_*`. Normal resting is in a furniture zone. |
| 11 | Violent Movement | Very high `velocity_max`, `flow_max`, `activity_std`; `num_objects` and object positions change as items get thrown. Normal organising is calm (low flow, stable objects). |
| 12 | Bed Stagnation | In the bed zone with `velocity`, `pose_motion`, `flow_mean` ≈0 sustained. Normal "dynamic rest" keeps a steady stream of small `pose_motion`/`flow` (turning, propping up). |

> Several subtypes (2–6) share one mechanism — **`unattended_object_ratio`** —
> which is exactly the feature the new object detector unlocked. Subtypes 7 and
> 12 share the **stillness-over-time** mechanism but differ by `zone_*`
> (standing area vs. bed). This is why a recurrent model over the whole
> sequence is essential: the *temporal pattern*, not a single frame, is the
> label.

### Two stages: binary now, 12-way later

The pipeline is the same; only the classifier head changes.

1. **Stage A — binary (current).** Label = `anomaly_type != "normal"`
   (`src/utils/dataset.py`). Answers *"is this normal or anomalous?"* and is
   what the AUC / confusion-matrix plots report today. This is the honest
   headline number while subtypes are still being recorded.
2. **Stage B — 12-way multi-class (later).** Once all subtypes are recorded,
   switch the head to predict *which* subtype:
   - set `model.num_classes` to 13 (12 subtypes + `normal`),
   - map each clip's `anomaly_type`/`category` to a class id instead of 0/1,
   - add a per-subtype confusion matrix.
   This is what lets the system say "book abandonment" vs "cleaning-tool
   abandonment" — impossible from pose alone, which is the reason object
   detection was added.

### Labelling later (and why it's cheap)

You never hand-label individual frames. **The folder layout *is* the label:**

```
Thesis_dataset/<participant>/<subtype>/Anomaly/*.mp4   -> anomaly_type = <subtype>
Thesis_dataset/<participant>/<subtype>/Normal/*.mp4    -> anomaly_type = normal
```

`organize_dataset` reads that layout and writes the annotation CSV with columns
`video_id, video_path, participant_id, anomaly_type, category, ...`. The
trainer derives the label from `anomaly_type`.

Because **features (`.pkl`) and labels (CSV) are separate**, you can:

- **Process videos now, decide/finalise labels later.** Run
  `process_videos` to extract features as soon as clips exist; you don't need
  the final subtype assignment yet.
- **Relabel without reprocessing.** Moving a clip to the correct subtype folder
  (or fixing the CSV) then re-running `organize_dataset` + `train` is enough —
  the heavy `process_videos` step does **not** need to run again, because the
  pose/flow/object features don't depend on the label. Only changing the
  *feature set itself* (e.g. toggling object detection) needs `--overwrite`.

---

## Step 4 — Train & validate

### Cross-validation (use this for trustworthy numbers)

```powershell
python -m src.train   --config config/temporal_config.yaml --cv 5
python -m src.plot_cv --config config/temporal_config.yaml
```

5-fold video-grouped CV. Reports **window-level** and **video-level** metrics
(mean +/- std) and writes:

- `experiments/plots_temporal/cv_metrics.json` — all fold metrics.
- `experiments/plots_temporal/cv_predictions.json` — pooled out-of-fold scores.
- Plots in `experiments/plots_temporal/`:
  - `cv_metrics_bars.png`, `cv_window_metrics_bars.png` — per-fold bars.
  - `cv_confusion_matrix.png`, `cv_window_confusion_matrix.png`.
  - `cv_roc_curve.png`, `cv_window_roc_curve.png`.
  - `cv_score_distribution.png`, `cv_window_score_distribution.png`.

> Read **AUC** as the primary score — it is independent of class balance and
> threshold. F1/accuracy shift when the normal:anomaly ratio changes, so only
> compare them across runs with a similar balance.

### Single deployable model

CV overwrites the checkpoint each fold, so for a model you can ship, train once
without `--cv`:

```powershell
python -m src.train    --config config/temporal_config.yaml
python -m src.evaluate --config config/temporal_config.yaml
```

The trained model is saved to:

```
experiments/checkpoints_temporal/best_model.pth
```

It bundles the weights, the tuned decision `threshold`, and the feature
normalisation stats, so `evaluate` / inference are self-contained.

---

## Thesis baselines (AE, VAE, supervised MLP)

To compare against the BiLSTM temporal model with the same grouped splits and
the same processed features/annotations, run:

```powershell
# 5-fold grouped CV baseline runs
python -m src.train_baselines --model ae  --config config/temporal_config.yaml --cv 5
python -m src.train_baselines --model vae --config config/temporal_config.yaml --cv 5
python -m src.train_baselines --model mlp --config config/temporal_config.yaml --cv 5

# Generate baseline plots (metrics bars, confusion, ROC, score distributions)
python -m src.plot_baselines --config config/temporal_config.yaml
```

Notes:

- `ae` and `vae` are trained on **normal windows only** (unsupervised anomaly
  detection), threshold tuned on validation data, then scored on held-out test.
- `mlp` is a supervised binary baseline trained on normal+anomaly labels.
- All three use grouped video splits to prevent leakage from the same source
  video across train/test.

Outputs are saved to:

- `experiments/plots_baselines/<model>_cv_metrics.json`
- `experiments/plots_baselines/<model>_cv_predictions.json`

For a single deployable baseline checkpoint (instead of CV):

```powershell
python -m src.train_baselines --model mlp --config config/temporal_config.yaml
```

This writes:

- `experiments/checkpoints_baselines/<model>_best.pth`
- `experiments/plots_baselines/<model>_single_split_metrics.json`

---

## Thesis-ready methodology and results (end-to-end)

This section is written to be directly reusable in a thesis Methods + Results
chapter.

### A. System objective

Goal: binary anomaly detection (`normal` vs `anomaly`) for elderly-monitoring
video clips, while preserving temporal behavior patterns (freeze duration,
abandonment progression, prolonged inactivity).

### B. Full pipeline (7 steps)

1. **Data organisation**
  - Dataset tree: `Thesis_dataset/<participant>/<category>/{Normal,Anomaly}`
  - Category aliases are normalised automatically.

2. **Normal clip splitting (only when needed)**
  - Long Normal videos are split into ~60s clips.
  - Clips from the same source keep `__clipNN` naming and are grouped in the
    same fold to prevent leakage.

3. **Annotation table build**
  - `src.data.organize_dataset` writes `data/annotations/annotations_full.csv`.
  - Labels are clip-level: folder-driven, no frame-by-frame manual annotation.

4. **Feature extraction**
  - `src.features.process_videos` writes one `.pkl` per video in
    `data/processed/`.
  - Per-bin features combine pose, tracking, optical flow, object interaction,
    and context.

5. **Grouped split and normalisation**
  - Grouped by source video (`__clip` family stays together).
  - Stratified by binary class at video level.
  - Z-score computed on train only, applied to val/test.

6. **Model training and threshold tuning**
  - BiLSTM, AE, VAE, and supervised MLP baselines supported.
  - Threshold tuned on validation fold using configured criterion
    (`balanced_accuracy` in current config).

7. **Evaluation and plotting**
  - 5-fold grouped CV (`--cv 5`) for robust statistics.
  - Reports both window-level and video-level metrics.
  - Pooled out-of-fold predictions are used for confusion/ROC/distribution
    plots.

### C. How each model learns

1. **BiLSTM temporal model**
  - Input: sequence `(seq_len x feature_dim)` per window.
  - Learns temporal order/duration with bidirectional LSTM.
  - Attention pooling focuses on informative timesteps.
  - Best when anomalies depend on progression over time (e.g. object present
    then unattended, moving then frozen).

2. **AE baseline (unsupervised)**
  - Trained on normal windows only.
  - Learns manifold of normal behavior by reconstruction.
  - Anomaly score = reconstruction error.
  - Limitation: high normal variability can inflate false positives.

3. **VAE baseline (unsupervised)**
  - Same normal-only regime, with latent regularisation (KL term).
  - Better-structured latent space than AE, but can over-smooth reconstructions
    and reduce anomaly separability when classes overlap in feature space.

4. **Supervised MLP baseline**
  - Flattens sequence into one vector and learns discriminative boundary.
  - Uses anomaly labels directly (cross-entropy style objective via BCE logits).
  - Strong tabular discriminator when features are already informative.
  - Limitation: no explicit temporal recurrence/attention inductive bias.

### D. Architecture summary

| Model | Input | Core blocks | Training target | Output score |
| --- | --- | --- | --- | --- |
| BiLSTM | `seq_len x feature_dim` | BiLSTM + attention + MLP head | Binary class | `P(anomaly)` |
| AE | Flattened window | FC encoder/decoder | Reconstruct normal | MSE recon error |
| VAE | Flattened window | FC encoder + latent KL + decoder | Reconstruct normal + KL | MSE recon error |
| MLP | Flattened window | FC layers + BN + dropout | Binary class | `P(anomaly)` |

### E. Quantitative comparison (proof-backed)

The following values are from the latest saved CV files:

- BiLSTM: `experiments/plots_temporal/cv_metrics.json`
- AE: `experiments/plots_baselines/ae_cv_metrics.json`
- VAE: `experiments/plots_baselines/vae_cv_metrics.json`
- MLP: `experiments/plots_baselines/mlp_cv_metrics.json`

#### Video-level (mean +/- std across 5 folds)

| Model | Accuracy | F1 | ROC-AUC |
| --- | --- | --- | --- |
| BiLSTM | 0.9429 +/- 0.0135 | 0.9415 +/- 0.0147 | **0.9882 +/- 0.0042** |
| AE | 0.6335 +/- 0.0207 | 0.4886 +/- 0.1147 | 0.6952 +/- 0.0232 |
| VAE | 0.6611 +/- 0.0172 | 0.5676 +/- 0.0274 | 0.6898 +/- 0.0202 |
| MLP | **0.9434 +/- 0.0095** | **0.9432 +/- 0.0079** | 0.9848 +/- 0.0049 |

#### Window-level (mean across 5 folds)

| Model | Accuracy | F1 | ROC-AUC |
| --- | --- | --- | --- |
| BiLSTM | **0.9115** | **0.9109** | **0.9669** |
| AE | 0.6218 | 0.4693 | 0.6411 |
| VAE | 0.6307 | 0.5110 | 0.6364 |
| MLP | 0.9039 | 0.9036 | 0.9633 |

### F. Which model is better (current evidence)

For the current dataset and current feature set:

1. **Best overall comparison is close between BiLSTM and MLP**
  - **MLP** has the best video-level accuracy and F1.
  - **BiLSTM** has the best video-level ROC-AUC and also the best window-level
    accuracy, F1, and ROC-AUC.
  - This means MLP is the strongest pure discriminative baseline on the current
    feature set, while BiLSTM remains the stronger temporal model and the best
    threshold-independent ranker.

2. **Best unsupervised baseline: VAE (by F1), AE/VAE both clearly below BiLSTM**
  - VAE now outperforms AE on video-level F1 in the updated runs.
  - Both unsupervised baselines remain far below the supervised temporal model.

3. **Interpretation**
  - If the thesis prioritises **final classification accuracy/F1 at video level**,
    MLP can be presented as the best empirical baseline/result.
  - If the thesis prioritises **temporal modeling and threshold-independent
    separability**, BiLSTM is the stronger headline model.

### G. Recommended thesis positioning

1. Report **BiLSTM and MLP together as the two strongest supervised models**.
2. State clearly that **MLP leads on video-level accuracy/F1**, while **BiLSTM
  leads on ROC-AUC and all reported window-level headline metrics**.
3. Present **VAE and AE as unsupervised reference baselines**, with VAE slightly
  stronger than AE in the updated runs.

### H. Cautions / threats to validity (must include in thesis)

1. **Subject/domain bias**
  - If the dataset is limited in participants/environments, high CV scores may
    not fully transfer to unseen homes/cameras.

2. **Clip-family similarity**
  - Grouped splitting prevents direct leakage, but clips from same recording
    family still make the task easier than fully independent acquisition days.

3. **Class prior sensitivity**
  - Accuracy/F1 depend on anomaly prevalence and threshold.
  - Use ROC-AUC/PR-AUC as threshold-agnostic support metrics.

4. **Annotation assumptions**
  - Whole-clip labels (`start=0, end=-1`) can include normal lead-in/out,
    introducing label noise for window-level targets.

5. **Feature dependency**
  - Baseline conclusions are conditional on current feature extractor quality
    (pose+flow+object interaction). Changing feature definitions can shift
    model ranking.

6. **Empty-window artifacts**
  - Very short or low-detection clips can create empty-window `.pkl` outputs.
  - These should be audited before final reporting.

### I. Reproducibility checklist

1. Fix seed (`seed: 42` in config).
2. Keep grouped CV (`--cv 5`) for all models.
3. Use identical annotation and processed feature snapshots.
4. Do not change threshold metric mid-comparison.
5. Archive these proof files with thesis appendix:
  - `experiments/plots_temporal/cv_metrics.json`
  - `experiments/plots_temporal/cv_predictions.json`
  - `experiments/plots_baselines/ae_cv_metrics.json`
  - `experiments/plots_baselines/vae_cv_metrics.json`
  - `experiments/plots_baselines/mlp_cv_metrics.json`
  - `experiments/plots_baselines/*_cv_predictions.json`

### J. Suggested thesis table/figure mapping

1. **Table: Model comparison**
  - Use video-level mean +/- std (accuracy, F1, ROC-AUC).

2. **Figure: ROC curves (pooled OOF)**
  - Include BiLSTM, MLP, AE, VAE.

3. **Figure: Per-category metrics**
  - Show failure modes by anomaly type (especially classes with low recall).

4. **Appendix: Window-level metrics**
  - Report as secondary evidence, because deployment decision is typically at
    video/event level.

---

## Validating each type as you add them

You are adding all 12 types one at a time. Recommended routine per new type:

1. **Per-type check (4a)** — `--categories <new_type>` then CV. Tells you how
   detectable that single behaviour is on its own. Good for the thesis
   per-type results table.
2. **Cumulative check (4b)** — all categories then CV. Tells you whether the
   combined model still holds up as the type mix grows.

Record the window-level **AUC / F1 / recall / precision (mean +/- std)** from
each run in your results table. Keep the same `--cv 5` so runs are comparable.

---

## Key config knobs (`config/temporal_config.yaml`)

| Key | Meaning |
| --- | --- |
| `data.max_windows_per_video` | Cap windows per clip. `0` = keep all. Use a cap only if some videos are far longer than others. With ~1-min clips, keep `0`. |
| `validation.threshold_metric` | `f1` (recall-leaning, catches more anomalies) or `balanced_accuracy` (fewer false alarms on normal). |
| `training.class_weights` | `auto` balances the loss by class frequency. |
| `device` | `cuda` (GPU) or `cpu`. |

---

## Troubleshooting

- **"videos had no annotation match and were SKIPPED"** — a `.pkl` exists with
  no row in the CSV. Re-run `organize_dataset` (full, no `--categories`).
- **Counts look doubled / odd `video_id` collisions** — two clips share a stem.
  The organiser warns about duplicates; rename one source video.
- **A long Normal video was not split** — its duration is below
  `--keep-below-seconds`; lower that value or check the file's real length.
- **Want everything recomputed** — `process_videos ... --overwrite` (slow).
