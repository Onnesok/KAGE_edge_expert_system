"""
Autoencoder and VAE models for anomaly detection.
"""

import torch
import torch.nn as nn
import torch.nn.functional as F


class Autoencoder(nn.Module):
    """Standard Autoencoder for anomaly detection."""
    
    def __init__(self, input_dim, hidden_dims, latent_dim, dropout=0.2, activation='relu'):
        super(Autoencoder, self).__init__()
        
        self.input_dim = input_dim
        self.latent_dim = latent_dim
        
        # Activation function
        if activation == 'relu':
            self.activation = nn.ReLU()
        elif activation == 'leaky_relu':
            self.activation = nn.LeakyReLU(0.2)
        elif activation == 'elu':
            self.activation = nn.ELU()
        else:
            raise ValueError(f"Unknown activation: {activation}")
        
        # Encoder
        encoder_layers = []
        prev_dim = input_dim
        for hidden_dim in hidden_dims:
            encoder_layers.extend([
                nn.Linear(prev_dim, hidden_dim),
                nn.BatchNorm1d(hidden_dim),
                self.activation,
                nn.Dropout(dropout)
            ])
            prev_dim = hidden_dim
        
        # Latent layer
        encoder_layers.append(nn.Linear(prev_dim, latent_dim))
        self.encoder = nn.Sequential(*encoder_layers)
        
        # Decoder (mirror of encoder)
        decoder_layers = []
        prev_dim = latent_dim
        for hidden_dim in reversed(hidden_dims):
            decoder_layers.extend([
                nn.Linear(prev_dim, hidden_dim),
                nn.BatchNorm1d(hidden_dim),
                self.activation,
                nn.Dropout(dropout)
            ])
            prev_dim = hidden_dim
        
        # Output layer
        decoder_layers.append(nn.Linear(prev_dim, input_dim))
        self.decoder = nn.Sequential(*decoder_layers)
    
    def forward(self, x):
        """Forward pass."""
        latent = self.encoder(x)
        reconstruction = self.decoder(latent)
        return reconstruction
    
    def encode(self, x):
        """Encode to latent space."""
        return self.encoder(x)
    
    def decode(self, z):
        """Decode from latent space."""
        return self.decoder(z)
    
    def compute_loss(self, x, loss_fn='mse'):
        """Compute reconstruction loss."""
        reconstruction = self.forward(x)
        
        if loss_fn == 'mse':
            loss = F.mse_loss(reconstruction, x, reduction='mean')
        elif loss_fn == 'mae':
            loss = F.l1_loss(reconstruction, x, reduction='mean')
        else:
            raise ValueError(f"Unknown loss function: {loss_fn}")
        
        return loss, reconstruction
    
    def compute_anomaly_score(self, x, loss_fn='mse'):
        """Compute per-sample anomaly score (reconstruction error)."""
        reconstruction = self.forward(x)
        
        if loss_fn == 'mse':
            # MSE per sample
            errors = ((reconstruction - x) ** 2).mean(dim=1)
        elif loss_fn == 'mae':
            # MAE per sample
            errors = torch.abs(reconstruction - x).mean(dim=1)
        else:
            raise ValueError(f"Unknown loss function: {loss_fn}")
        
        return errors


class VAE(nn.Module):
    """Variational Autoencoder for anomaly detection."""
    
    def __init__(self, input_dim, hidden_dims, latent_dim, dropout=0.2, activation='relu'):
        super(VAE, self).__init__()
        
        self.input_dim = input_dim
        self.latent_dim = latent_dim
        
        # Activation function
        if activation == 'relu':
            self.activation = nn.ReLU()
        elif activation == 'leaky_relu':
            self.activation = nn.LeakyReLU(0.2)
        elif activation == 'elu':
            self.activation = nn.ELU()
        else:
            raise ValueError(f"Unknown activation: {activation}")
        
        # Encoder (to mu and logvar)
        encoder_layers = []
        prev_dim = input_dim
        for hidden_dim in hidden_dims:
            encoder_layers.extend([
                nn.Linear(prev_dim, hidden_dim),
                nn.BatchNorm1d(hidden_dim),
                self.activation,
                nn.Dropout(dropout)
            ])
            prev_dim = hidden_dim
        
        self.encoder = nn.Sequential(*encoder_layers)
        
        # Latent parameters
        self.fc_mu = nn.Linear(prev_dim, latent_dim)
        self.fc_logvar = nn.Linear(prev_dim, latent_dim)
        
        # Decoder
        decoder_layers = []
        prev_dim = latent_dim
        for hidden_dim in reversed(hidden_dims):
            decoder_layers.extend([
                nn.Linear(prev_dim, hidden_dim),
                nn.BatchNorm1d(hidden_dim),
                self.activation,
                nn.Dropout(dropout)
            ])
            prev_dim = hidden_dim
        
        # Output layer
        decoder_layers.append(nn.Linear(prev_dim, input_dim))
        self.decoder = nn.Sequential(*decoder_layers)
    
    def encode(self, x):
        """Encode to latent parameters."""
        h = self.encoder(x)
        mu = self.fc_mu(h)
        logvar = self.fc_logvar(h)
        return mu, logvar
    
    def reparameterize(self, mu, logvar):
        """Reparameterization trick."""
        std = torch.exp(0.5 * logvar)
        eps = torch.randn_like(std)
        return mu + eps * std
    
    def decode(self, z):
        """Decode from latent space."""
        return self.decoder(z)
    
    def forward(self, x):
        """Forward pass."""
        mu, logvar = self.encode(x)
        z = self.reparameterize(mu, logvar)
        reconstruction = self.decode(z)
        return reconstruction, mu, logvar
    
    def compute_loss(self, x, loss_fn='mse', beta=1.0):
        """Compute VAE loss (reconstruction + KL divergence)."""
        reconstruction, mu, logvar = self.forward(x)
        
        # Reconstruction loss
        if loss_fn == 'mse':
            recon_loss = F.mse_loss(reconstruction, x, reduction='sum')
        elif loss_fn == 'mae':
            recon_loss = F.l1_loss(reconstruction, x, reduction='sum')
        else:
            raise ValueError(f"Unknown loss function: {loss_fn}")
        
        # KL divergence loss
        kl_loss = -0.5 * torch.sum(1 + logvar - mu.pow(2) - logvar.exp())
        
        # Total loss
        total_loss = recon_loss + beta * kl_loss
        
        # Average over batch
        batch_size = x.size(0)
        total_loss = total_loss / batch_size
        recon_loss = recon_loss / batch_size
        kl_loss = kl_loss / batch_size
        
        return total_loss, reconstruction, recon_loss, kl_loss
    
    def compute_anomaly_score(self, x, loss_fn='mse'):
        """Compute per-sample anomaly score (reconstruction error only)."""
        reconstruction, _, _ = self.forward(x)
        
        if loss_fn == 'mse':
            # MSE per sample
            errors = ((reconstruction - x) ** 2).mean(dim=1)
        elif loss_fn == 'mae':
            # MAE per sample
            errors = torch.abs(reconstruction - x).mean(dim=1)
        else:
            raise ValueError(f"Unknown loss function: {loss_fn}")
        
        return errors


def build_model(config):
    """Build model from config."""
    model_type = config['model']['type']
    input_dim = config['model']['input_dim']
    hidden_dims = config['model']['hidden_dims']
    latent_dim = config['model']['latent_dim']
    dropout = config['model']['dropout']
    activation = config['model']['activation']
    
    if model_type == 'autoencoder':
        model = Autoencoder(
            input_dim=input_dim,
            hidden_dims=hidden_dims,
            latent_dim=latent_dim,
            dropout=dropout,
            activation=activation
        )
    elif model_type == 'vae':
        model = VAE(
            input_dim=input_dim,
            hidden_dims=hidden_dims,
            latent_dim=latent_dim,
            dropout=dropout,
            activation=activation
        )
    else:
        raise ValueError(f"Unknown model type: {model_type}")
    
    return model
