# Detailed Report

This document is written to follow the requested thesis structure:

- 4 Proposed Methodology
- 5 Result Analysis
- 6 Conclusion

The text below is limited to what is currently implemented in the repository
and to the experiment outputs that are present in the workspace. No additional
pipeline stages, model components, or evaluation claims are introduced beyond
what is supported by the code and saved results.

---

## 4 Proposed Methodology

### 4.1 Design Process or Methodology Overview

The implemented system follows a video-to-sequence anomaly-detection workflow.
Raw clips are organised in `Thesis_dataset/<participant>/<category>/{Normal,Anomaly}`.
The workflow is intentionally simple and reproducible:

1. Long normal clips are split into shorter clips when required.
2. An annotation CSV is generated from the folder structure.
3. Videos are processed into per-frame detections, tracks, poses, and flow.
4. Sliding windows are converted into per-bin feature sequences.
5. The sequence windows are loaded into train, validation, and test splits.
6. Models are trained and evaluated with grouped video-based cross-validation.

The current temporal setting uses a 10-second window, a 2-second stride, and
20 temporal bins per window. Each window is therefore represented as a sequence
of 20 per-bin feature vectors rather than a single pooled descriptor.

This choice matters because the target behaviours are temporal in nature.
Freeze, abandonment, and prolonged inactivity are not defined only by what is
present in one frame; they are defined by how the visual state changes across
several seconds.

### 4.2 Preliminary Design or Design (Model) Specification

The implemented design compares one temporal supervised model with three
baselines. All four models use the same processed feature snapshot, so the
comparison is between modelling choices rather than between different input
data sources.

| Model | Input representation | Training objective | Score used for anomaly decision |
| --- | --- | --- | --- |
| BiLSTM temporal model | Sequence of shape `seq_len x feature_dim` | Binary classification | Probability of anomaly |
| AE baseline | Flattened window vector | Reconstruction of normal windows | Reconstruction error |
| VAE baseline | Flattened window vector | Reconstruction with KL regularisation | Reconstruction error |
| MLP baseline | Flattened window vector | Binary classification | Probability of anomaly |

The BiLSTM uses attention pooling over the sequence output of the recurrent
layer. The AE, VAE, and MLP operate on flattened windows created from the same
per-bin feature sequences.

The comparison is therefore structured as follows:

- BiLSTM tests whether sequential modelling helps.
- MLP tests whether the engineered feature vector alone is already highly
  discriminative.
- AE and VAE test whether a reconstruction-based unsupervised approach is
  sufficient on the same input representation.

### 4.3 Data Collection (If Applicable)

The dataset is a collection of video clips organised by participant and
category. Each category contains exactly two label folders: `Normal` and
`Anomaly`.

The current implementation does not rely on manual frame-by-frame annotation.
Instead, the label comes from the folder structure:

- `Normal` folder clips are labelled as normal.
- `Anomaly` folder clips are labelled as anomalous.

The annotation table is written to `data/annotations/annotations_full.csv`.
This table is the only source of labels used by the training and evaluation
code.

#### 4.3.1 Data Cleaning

The following cleaning steps are implemented in the pipeline:

- Category folder names are normalised to a canonical form.
- Long normal recordings can be split into shorter clips so that normal and
  anomaly examples remain more balanced.
- Non-`Normal`/`Anomaly` subdirectories are skipped.
- Duplicate video ID stems are warned about during annotation generation,
  because the processed `.pkl` cache is keyed by the video stem.

The cleaning stage does not alter the semantic label of a clip. It only makes
the dataset layout consistent enough for processing and caching.

This keeps the processed data consistent before feature extraction starts.

#### 4.3.2 Data Transformation

Each raw video is transformed into processed data in two stages.

1. `process_videos.py` reads each frame, runs pose tracking, and records
  person boxes, track IDs, keypoints, and per-frame velocity. Velocity is
  computed from the change in bounding-box centre and normalised by the frame
  diagonal, so it remains resolution independent.
2. `feature_extractor.py` turns the processed video information into a sliding
   set of windows. Each window becomes a sequence of 20 bins, and each bin is
   represented by a feature vector.

The extracted feature groups are:

- Temporal features: number of persons, activity level, activity variation,
  presence ratio.
- Spatial features: zone occupancy and body position statistics.
- Kinematic features: velocity statistics and pose motion.
- Interaction features: object counts, person-object distance, object present
  ratio, object engagement ratio, unattended object ratio.
- Context features: hour sine and cosine.
- Optical flow features: mean, max, and standard deviation of motion.

In the current configuration, the per-timestep feature vector contains 23
features.

#### 4.3.3 Data Integration

The implemented feature extractor integrates multiple signals into a single
timed sequence representation:

- pose and tracking from YOLO11-pose,
- dense optical flow from the video frame region,
- open-vocabulary object detection for room objects,
- time/context encoding,
- and interaction signals that reflect whether an object is present but not
  attended.

This integration is important because the model can observe both movement and
object state in the same window. For example, abandonment-related behaviours
become easier to characterise when object presence, proximity, and person
activity are observed together rather than separately.

#### 4.3.4 Data Reduction

Data reduction happens in several ways:

- Sliding windows reduce long videos into fixed-size training examples.
- Binning reduces each 10-second window into 20 temporal steps.
- Standardisation is applied with train-set mean and standard deviation only.
- Grouped splitting keeps clips from the same source video together to reduce
  leakage between train and test.

The unsupervised AE and VAE baselines are trained only on normal windows, while
the supervised MLP and BiLSTM use the binary labels directly.

This is a reduction in representation size rather than a reduction in class
information: the binary label is still retained in the annotation CSV and in the
loaded training targets.

#### 4.3.5 Summary of Preprocessed Data

The currently loaded processed dataset contains 2,044 videos and 21,298 windows.
The window labels are nearly balanced in the processed pool:

- Normal windows: 10,617
- Anomaly windows: 10,681

This summary is derived from the processed `.pkl` files that are currently in
the workspace.

It should be treated as the current experiment snapshot, not as a permanent
property of the project, because adding clips or regenerating processed files
changes the counts.

### 4.4 Implementation of Selected Design

The implementation is split across the following modules:

- `src/features/process_videos.py` performs frame-level processing and writes
  one processed `.pkl` file per video.
- `src/features/feature_extractor.py` converts processed video structures into
  windowed feature sequences.
- `src/utils/dataset.py` loads processed windows, applies grouped splitting,
  and normalises the input.
- `src/models/temporal_model.py` defines the BiLSTM with attention pooling.
- `src/train.py` trains and validates the BiLSTM model.
- `src/models/baseline_models.py` defines the AE, VAE, and MLP baselines.
- `src/train_baselines.py` trains and evaluates the baseline models.

The current BiLSTM configuration uses:

- bidirectional LSTM,
- attention pooling,
- MLP classification head,
- class-weighted training,
- validation threshold tuning,
- and 5-fold grouped cross-validation.

The baseline scripts use the same grouped splitting logic and the same feature
snapshot so that the comparison remains consistent.

This is the exact implementation path used for the reported results; no other
training path is assumed in this report.

---

## 5 Result Analysis

### 5.1 Performance Evaluation

The current results are based on the latest saved cross-validation files.
The BiLSTM results come from `experiments/plots_temporal/cv_metrics.json`.
The baseline results come from the files in `experiments/plots_baselines/`.

The values reported here are fold means with standard deviations for the five
grouped folds. They summarise the current saved experiments only.

#### Figure placement for 5.1

Place the following images immediately after the first performance paragraph:

| Figure | File | Use |
| --- | --- | --- |
| Figure 5.1 | `experiments/plots_temporal/cv_metrics_bars.png` | BiLSTM video-level CV bars |
| Figure 5.2 | `experiments/plots_temporal/cv_window_metrics_bars.png` | BiLSTM window-level CV bars |
| Figure 5.3 | `experiments/plots_baselines/mlp_cv_metrics_bars.png` | MLP video-level CV bars |
| Figure 5.4 | `experiments/plots_baselines/vae_cv_metrics_bars.png` | VAE video-level CV bars |
| Figure 5.5 | `experiments/plots_baselines/ae_cv_metrics_bars.png` | AE video-level CV bars |

You may also insert the figure images directly using markdown:

![](experiments/plots_temporal/cv_metrics_bars.png)

![](experiments/plots_temporal/cv_window_metrics_bars.png)

![](experiments/plots_baselines/mlp_cv_metrics_bars.png)

![](experiments/plots_baselines/vae_cv_metrics_bars.png)

![](experiments/plots_baselines/ae_cv_metrics_bars.png)

#### Video-level comparison

| Model | Accuracy | F1 | ROC-AUC |
| --- | --- | --- | --- |
| BiLSTM | 0.9429 +/- 0.0135 | 0.9415 +/- 0.0147 | 0.9882 +/- 0.0042 |
| MLP | 0.9434 +/- 0.0095 | 0.9432 +/- 0.0079 | 0.9848 +/- 0.0049 |
| VAE | 0.6611 +/- 0.0172 | 0.5676 +/- 0.0274 | 0.6898 +/- 0.0202 |
| AE | 0.6335 +/- 0.0207 | 0.4886 +/- 0.1147 | 0.6952 +/- 0.0232 |

#### Window-level comparison

| Model | Accuracy | F1 | ROC-AUC |
| --- | --- | --- | --- |
| BiLSTM | 0.9115 | 0.9109 | 0.9669 |
| MLP | 0.9039 | 0.9036 | 0.9633 |
| VAE | 0.6307 | 0.5110 | 0.6364 |
| AE | 0.6218 | 0.4693 | 0.6411 |

The BiLSTM and MLP are the two strongest supervised models. MLP is slightly
stronger on video-level accuracy and F1, while BiLSTM is stronger on ROC-AUC
and on the reported window-level headline metrics. Both supervised models are
much stronger than the unsupervised AE and VAE baselines.

At the video level, the difference between BiLSTM and MLP is small. The more
important distinction is that BiLSTM is consistently stronger on threshold-
independent ranking (ROC-AUC) and on the window-level view, which is the more
direct representation of the temporal task.

### 5.2 Analysis of Design Solutions

This section explains how the chosen design behaves in practice.

The plots in this subsection should be used to show how the models separate
normal and anomaly windows, how sharply they rank the samples, and where the
score distributions overlap.

#### Figure placement for 5.2

Place the following images after the first comparison paragraph in this
subsection:

| Figure | File | Use |
| --- | --- | --- |
| Figure 5.6 | `experiments/plots_temporal/cv_confusion_matrix.png` | BiLSTM confusion matrix |
| Figure 5.7 | `experiments/plots_temporal/cv_roc_curve.png` | BiLSTM ROC curve |
| Figure 5.8 | `experiments/plots_temporal/cv_score_distribution.png` | BiLSTM score distribution |
| Figure 5.9 | `experiments/plots_baselines/mlp_cv_confusion_matrix.png` | MLP confusion matrix |
| Figure 5.10 | `experiments/plots_baselines/mlp_cv_roc_curve.png` | MLP ROC curve |
| Figure 5.11 | `experiments/plots_baselines/mlp_cv_score_distribution.png` | MLP score distribution |

For the unsupervised baselines, use the corresponding AE and VAE plots:

- `experiments/plots_baselines/ae_cv_confusion_matrix.png`
- `experiments/plots_baselines/ae_cv_roc_curve.png`
- `experiments/plots_baselines/ae_cv_score_distribution.png`
- `experiments/plots_baselines/vae_cv_confusion_matrix.png`
- `experiments/plots_baselines/vae_cv_roc_curve.png`
- `experiments/plots_baselines/vae_cv_score_distribution.png`

The BiLSTM benefits from temporal ordering because the sequence contains
progressive changes within the same 10-second window. This is particularly
useful for behaviours such as motion freeze, abandonment, and bed stagnation,
where the order of activity matters.

The MLP is strong because the current feature set is already highly informative.
Once the sequence is flattened, the classifier can separate the classes very
well using the engineered features alone.

The AE and VAE do not reach the same level because they are trained as
reconstruction models on normal data, so they rely on reconstruction error
rather than a direct binary decision boundary.

The baseline figures are especially useful because they show that the input
features already carry substantial information even before temporal modelling
is applied.

### 5.3 Final Design Adjustments

The final configuration that produced the reported results includes:

- prompt-free object detection enabled,
- optical flow enabled,
- 10-second windows,
- 2-second stride,
- 20 temporal bins per window,
- grouped cross-validation by source video,
- validation threshold tuning,
- and class-weighted supervised training where applicable.

No additional unimplemented design changes are assumed here. This subsection
describes the final working configuration only.

#### Figure placement for 5.3

Use the per-category figures after the design-adjustment text:

| Figure | File | Use |
| --- | --- | --- |
| Figure 5.12 | `experiments/plots_temporal/cv_per_category_metrics.png` | Per-anomaly-type metrics |
| Figure 5.13 | `experiments/plots_temporal/cv_video_per_category_heatmap.png` | Video-level category heatmap |
| Figure 5.14 | `experiments/plots_temporal/cv_video_per_category_counts.png` | Category counts |
| Figure 5.15 | `experiments/plots_temporal/cv_video_per_category_roc.png` | Category ROC curves |
| Figure 5.16 | `experiments/plots_temporal/cv_video_per_category_pr.png` | Category precision-recall curves |
| Figure 5.17 | `experiments/plots_temporal/cv_video_per_category_score_box.png` | Category score distributions |

The same type of per-category figures are also available at window level:

- `experiments/plots_temporal/cv_window_per_category_heatmap.png`
- `experiments/plots_temporal/cv_window_per_category_counts.png`
- `experiments/plots_temporal/cv_window_per_category_roc.png`
- `experiments/plots_temporal/cv_window_per_category_pr.png`
- `experiments/plots_temporal/cv_window_per_category_score_box.png`

These plots are useful if the thesis needs to show where the model performs
well and where it is weaker across specific categories.

They are also useful for explaining that model behaviour is not uniform across
all categories, which is important when discussing strengths and limitations.

### 5.4 Statistical Analysis

The reported cross-validation numbers are mean and standard deviation across
five grouped folds.

The purpose of the statistical summary is not to claim external generalisation,
but to describe the stability of the current within-dataset experiment.

#### BiLSTM statistical summary

- Video-level accuracy: 0.9429 +/- 0.0135
- Video-level F1: 0.9415 +/- 0.0147
- Video-level ROC-AUC: 0.9882 +/- 0.0042
- Window-level accuracy: 0.9115 +/- 0.0073
- Window-level F1: 0.9109 +/- 0.0046
- Window-level ROC-AUC: 0.9669 +/- 0.0064

#### Baseline statistical summary

- MLP is the strongest supervised baseline on video-level accuracy and F1.
- BiLSTM is the strongest model on video-level ROC-AUC and all key
  window-level metrics.
- VAE is stronger than AE among the unsupervised methods.

The most useful visual summaries for this subsection are the metric bars for
BiLSTM and the baseline models:

- `experiments/plots_temporal/cv_metrics_bars.png`
- `experiments/plots_temporal/cv_window_metrics_bars.png`
- `experiments/plots_baselines/mlp_cv_metrics_bars.png`
- `experiments/plots_baselines/vae_cv_metrics_bars.png`
- `experiments/plots_baselines/ae_cv_metrics_bars.png`

These figures should be placed close to the metric table so the reader can see
both the aggregate values and the fold-to-fold spread.

### 5.5 Comparisons and Relationships

The models behave differently because they solve the same task with different
assumptions.

1. **BiLSTM vs MLP**
   - The MLP is slightly better on video-level accuracy and F1.
   - The BiLSTM is better on ROC-AUC and on all reported window-level headline
     metrics.
   - This suggests that the sequence structure is useful, even when the direct
     video-level class decision is already easy for the MLP.

   - In thesis wording, this can be presented as a close comparison between two
     strong supervised baselines, with each model excelling on a different
     summary criterion.

2. **Supervised vs unsupervised**
   - Both supervised models clearly outperform AE and VAE.
   - This means the current engineered features are already informative enough
     that direct supervision gives a large gain over reconstruction-based
     scoring.

   - The unsupervised models remain useful as reference baselines, but they do
     not match the discriminative power of the supervised models on this task.

3. **AE vs VAE**
   - VAE is the stronger unsupervised baseline in the current run.
   - AE shows the lowest F1 and the widest variation in some folds.

   - This indicates that the latent regularisation in the VAE is beneficial,
     even though both models are still well below the supervised baselines.

#### Figure placement for 5.5

Use the following figures to support the comparison narrative:

| Figure | File | Use |
| --- | --- | --- |
| Figure 5.18 | `experiments/plots_baselines/ae_cv_per_category_metrics.png` | AE per-category comparison |
| Figure 5.19 | `experiments/plots_baselines/vae_cv_per_category_metrics.png` | VAE per-category comparison |
| Figure 5.20 | `experiments/plots_baselines/mlp_cv_per_category_metrics.png` | MLP per-category comparison |

These are useful for showing the relationship between the categories and the
models' score patterns.

### 5.6 Discussions

The results show that the current engineered feature set is strong enough to
support high performance across both temporal and non-temporal models.

However, the evaluation should be interpreted carefully.

- The current cross-validation groups clips by source video, which reduces
  leakage between clips from the same recording.
- The current split is not fully participant-held-out, so performance should be
  treated as within-dataset generalisation rather than full cross-subject
  generalisation.
- The dataset also contains duplicate or near-duplicate recordings in some
  cases, so the final thesis write-up should clearly state the evaluation
  protocol used.

An audit of the loaded features found at least one exact duplicate fall pair
across different source groups. That means the reported numbers should be read
as the current experiment snapshot, not as a leakage-free upper bound on all
possible future data.

This means the scores are useful and meaningful, but they should not be
presented as a universal deployment estimate without additional participant-
held-out testing.

---

## 6 Conclusion

### 6.1 Summary of Findings

The implemented pipeline successfully transforms raw video clips into windowed
sequence features and supports both temporal and non-temporal baselines.

The main findings from the current saved runs are:

1. The BiLSTM model achieves very strong performance on the current dataset.
2. The MLP baseline is also very strong and slightly better on video-level
   accuracy and F1.
3. The BiLSTM has the best video-level ROC-AUC and the best window-level
   headline metrics.
4. The AE and VAE baselines are clearly weaker than the supervised models.
5. VAE performs better than AE among the unsupervised baselines.

Taken together, these results show that the project is effective as an
engineered-feature video anomaly detector, but they also show that the
evaluation remains bounded by the current data split design.

### 6.2 Contributions to the Field

This work contributes a practical video-anomaly pipeline that combines:

- pose-based tracking,
- optical-flow motion cues,
- object interaction signals,
- context features,
- grouped evaluation,
- and direct comparison of temporal and non-temporal baselines.

The main value of the work is therefore methodological and experimental rather
than a new deep-learning primitive. It shows that a carefully engineered
multimodal temporal pipeline can achieve strong performance on the current
dataset.

The thesis can present the supervised and unsupervised results side by side,
which makes the comparison clear and defensible.

### 6.3 Recommendations for Future Work

The following next steps are recommended:

1. Add participant-held-out evaluation so generalisation can be measured more
   strictly.
2. Remove or merge duplicate source recordings before the final thesis run.
3. Keep the same processed feature snapshot when comparing models.
4. Extend the system to multi-class classification if the thesis later needs to
   predict the exact subtype rather than only normal versus anomaly.
5. Preserve the saved figures and JSON metrics as appendix evidence.

6. If a final thesis claim depends on ranking BiLSTM against MLP, rerun both
  models on exactly the same cleaned dataset snapshot after removing any known
  duplicate source recordings.

#### Final figure checklist for the thesis

If the thesis chapter needs figures, the most important files to include are:

- `experiments/plots_temporal/cv_metrics_bars.png`
- `experiments/plots_temporal/cv_window_metrics_bars.png`
- `experiments/plots_temporal/cv_confusion_matrix.png`
- `experiments/plots_temporal/cv_roc_curve.png`
- `experiments/plots_temporal/cv_score_distribution.png`
- `experiments/plots_temporal/cv_per_category_metrics.png`
- `experiments/plots_baselines/mlp_cv_metrics_bars.png`
- `experiments/plots_baselines/vae_cv_metrics_bars.png`
- `experiments/plots_baselines/ae_cv_metrics_bars.png`
- `experiments/plots_baselines/mlp_cv_confusion_matrix.png`
- `experiments/plots_baselines/vae_cv_confusion_matrix.png`
- `experiments/plots_baselines/ae_cv_confusion_matrix.png`

---

## Appendix: Figure Placement Map

This appendix gives a simple insertion guide.

| Section | Insert here | Suggested figure file(s) |
| --- | --- | --- |
| 5.1 Performance Evaluation | After opening paragraph | `experiments/plots_temporal/cv_metrics_bars.png`, `experiments/plots_temporal/cv_window_metrics_bars.png` |
| 5.2 Analysis of Design Solutions | After the model-behaviour explanation | `experiments/plots_temporal/cv_confusion_matrix.png`, `experiments/plots_temporal/cv_roc_curve.png`, `experiments/plots_temporal/cv_score_distribution.png` |
| 5.3 Final Design Adjustments | After the configuration paragraph | `experiments/plots_temporal/cv_per_category_metrics.png`, `experiments/plots_temporal/cv_video_per_category_heatmap.png`, `experiments/plots_temporal/cv_window_per_category_heatmap.png` |
| 5.4 Statistical Analysis | After the summary bullets | `experiments/plots_baselines/*_cv_metrics_bars.png` |
| 5.5 Comparisons and Relationships | After the comparison narrative | `experiments/plots_baselines/*_cv_confusion_matrix.png`, `experiments/plots_baselines/*_cv_roc_curve.png` |
