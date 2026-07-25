"""
Temporal sequence model for elderly-monitoring anomaly detection.

A bidirectional LSTM reads the per-bin feature sequence of each window and
produces a binary (normal / anomaly) prediction. Unlike the previous MLP on
window-aggregated statistics, this model sees how features evolve *within*
the window, which is what duration- and order-based anomalies require
(motion freeze, prolonged bed occupancy, task abandonment).
"""

import torch
import torch.nn as nn
import torch.nn.functional as F


class AttentionPool(nn.Module):
    """Additive attention pooling over the time dimension."""

    def __init__(self, dim):
        super().__init__()
        self.score = nn.Linear(dim, 1)

    def forward(self, x):  # x: (B, T, D)
        weights = torch.softmax(self.score(x).squeeze(-1), dim=1)  # (B, T)
        return torch.bmm(weights.unsqueeze(1), x).squeeze(1)       # (B, D)


class TemporalClassifier(nn.Module):
    """BiLSTM + pooling + MLP head for sequence classification."""

    def __init__(self, input_dim, hidden_dim=128, num_layers=2,
                 bidirectional=True, dropout=0.3, num_classes=2,
                 pooling="attention"):
        super().__init__()
        self.input_dim = input_dim
        self.pooling = pooling

        self.input_norm = nn.LayerNorm(input_dim)
        self.lstm = nn.LSTM(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
            bidirectional=bidirectional,
        )
        out_dim = hidden_dim * (2 if bidirectional else 1)

        if pooling == "attention":
            self.pool = AttentionPool(out_dim)
        else:
            self.pool = None

        self.head = nn.Sequential(
            nn.Linear(out_dim, out_dim // 2),
            nn.BatchNorm1d(out_dim // 2),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(out_dim // 2, num_classes),
        )

    def forward(self, x):  # x: (B, T, F)
        x = self.input_norm(x)
        seq_out, (h_n, _) = self.lstm(x)

        if self.pooling == "attention":
            pooled = self.pool(seq_out)
        elif self.pooling == "mean":
            pooled = seq_out.mean(dim=1)
        else:  # "last": concat final forward/backward hidden states
            if self.lstm.bidirectional:
                pooled = torch.cat([h_n[-2], h_n[-1]], dim=1)
            else:
                pooled = h_n[-1]

        return self.head(pooled)

    def predict_proba(self, x):
        return F.softmax(self.forward(x), dim=1)

    def compute_anomaly_score(self, x):
        """Probability of the anomaly class (index 1)."""
        probs = self.predict_proba(x)
        return probs[:, 1] if probs.size(1) > 1 else probs[:, 0]


def build_model(config):
    """Instantiate the model from a config dict."""
    m = config['model']
    if m.get('type', 'lstm') != 'lstm':
        raise ValueError(f"Unsupported model type: {m.get('type')}")
    return TemporalClassifier(
        input_dim=m['input_dim'],
        hidden_dim=m.get('hidden_dim', 128),
        num_layers=m.get('num_layers', 2),
        bidirectional=m.get('bidirectional', True),
        dropout=m.get('dropout', 0.3),
        num_classes=m.get('num_classes', 2),
        pooling=m.get('pooling', 'attention'),
    )
