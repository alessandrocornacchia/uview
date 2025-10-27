"""
Generalized Anomaly Detection Script

This script supports multiple unsupervised anomaly detection methods for comparing
their performance on time-series or tabular data.

Supported Detectors:
    - VAE: Variational Autoencoder (deep learning-based)
    - kNN: k-Nearest Neighbors (distance-based)
    - PCA: Principal Component Analysis (dimensionality reduction-based)
    - LOF: Local Outlier Factor (density-based)
    - OCSVM: One-Class SVM (kernel-based)
    - GMM: Gaussian Mixture Model (probabilistic)
    - FDSketch: Frequent Directions Sketch (subspace-based, streaming)

Usage:
    python AD.py --id EXPERIMENT_ID --service SERVICE_NAME --detector DETECTOR_NAME [--contamination 0.05] [--k 10]

Examples:
    # Train VAE detector
    python AD.py --id nsdi26 --service frontend --detector vae --k 10 --contamination 0.05

    # Train kNN detector with custom contamination rate
    python AD.py --id nsdi26 --service frontend --detector knn --k 5 --contamination 0.1

Directory Structure:
    results/<detector>/<service>/k{k}_c{contamination}/
        - classification_val.csv: validation set predictions
        - classification.csv: test set predictions
        - results_val.csv: validation metrics summary
        - results.csv: test metrics summary
        - reconstruction_error_timeseries_val.png: (optional, with --plot)
        - reconstruction_error_timeseries_test.png: (optional, with --plot)
        - reconstruction_errors_val.png: (optional, with --plot)
        - reconstruction_errors_test.png: (optional, with --plot)
"""

import math
import os
import random
import sys
import time

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.metrics import classification_report, f1_score, precision_score, recall_score, accuracy_score, confusion_matrix
from sklearn.preprocessing import StandardScaler
from torch.utils.data import DataLoader, TensorDataset
from sklearn.neighbors import LocalOutlierFactor, NearestNeighbors
from sklearn.decomposition import PCA as SklearnPCA
from sklearn.svm import OneClassSVM
from sklearn.mixture import GaussianMixture
from fdsketch.frequentDirections import FrequentDirections, FastFrequentDirections
from classifiers import AnomalyClassifier  # Import existing FDSketch implementation
from utils import plot_score_distribution
import shutil


# ========= Data Loading and Preprocessing =========
def load_and_preprocess_data(service_name, metrics_dir, normalize=True):
    """
    Load and preprocess the data for a given service.
    Args:
        service_name (str): The name of the service to load data for.
        metrics_dir (str): Base directory containing metrics data.
    Returns:
        Tuple containing:
            - X_train, X_val, X_test: feature matrices
            - y_val, y_test: labels (or None if not available)
            - train_ts, val_ts, test_ts: timestamps
            - scaler: fitted StandardScaler
    """
    # Load training data
    print(f"Loading training data from {metrics_dir}{service_name}/data_train.csv...")
    df_train = pd.read_csv(f"{metrics_dir}/{service_name}/data_train.csv")
    train_ts = df_train["timestamp"]
    df_train = df_train.drop(columns=["timestamp"])
    X_train = df_train.drop(columns=["label"], errors="ignore")
    
    # Load validation data
    print(f"Loading validation data from {metrics_dir}{service_name}/data_validation_labeled.csv...")
    try:
        df_val = pd.read_csv(f"{metrics_dir}/{service_name}/data_validation_labeled.csv")
        val_ts = df_val["timestamp"]
        df_val = df_val.drop(columns=["timestamp"])
        y_val = df_val["label"].values if "label" in df_val.columns else None
        X_val = df_val.drop(columns=["label"], errors="ignore")
    except FileNotFoundError:
        print(f"Warning: Validation data not found for {service_name}.")
        X_val, y_val, val_ts = None, None, None

    # Load test data
    print(f"Loading test data from {metrics_dir}/{service_name}/data_test_labeled.csv...")
    df_test = pd.read_csv(f"{metrics_dir}/{service_name}/data_test_labeled.csv")
    test_ts = df_test["timestamp"]
    df_test = df_test.drop(columns=["timestamp"])
    y_test = df_test["label"].values if "label" in df_test.columns else None
    X_test = df_test.drop(columns=["label"], errors="ignore")

    # Standardize the data on all sets
    if normalize:
        scaler = StandardScaler()
        # fit on train data
        scaler.fit(X_train.values)
        # use the fitted scaler to transform all sets
        X_train = scaler.transform(X_train.values)
        X_test = scaler.transform(X_test.values)
        if X_val is not None:
            X_val = scaler.transform(X_val.values)
    else:
        X_train = X_train.values
        X_test = X_test.values
        if X_val is not None:
            X_val = X_val.values

    return X_train, X_val, X_test, y_val, y_test, train_ts, val_ts, test_ts


def save_predictions(df_original, y_pred, output_path, scores=None):
    """
    Add predictions to the dataframe and save it.
    Args:
        df_original (pd.DataFrame): Original dataframe with timestamp and label
        y_pred (np.ndarray): The predicted labels
        output_path (str): Full path to save the predictions
        scores (np.ndarray): Optional anomaly scores
    """
    df = df_original.copy()
    df["predicted"] = y_pred
    if scores is not None:
        df["score"] = scores
    
    # Create directory if it doesn't exist
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    # only save predictions here (no need of timeseries we already have them in original file)
    df[["timestamp", "label", "predicted", "score"]].to_csv(output_path, index=False)
    print(f"Predictions saved to {output_path}")


def save_metrics_summary(service_name, k, contamination, y_true, y_pred, output_path, 
                        threshold=None, l=None, eta=None):
    """
    Compute and save metrics summary to results.csv or results_val.csv
    Args:
        service_name: Name of the service
        k: k parameter (components/neighbors)
        contamination: contamination parameter
        y_true: Ground truth labels
        y_pred: Predicted labels
        output_path: Path to save the results CSV
        threshold: Optional threshold parameter (for FDSketch)
        l: Optional l parameter (for FDSketch)
        eta: Optional eta parameter (for FDSketch)
    """
    # Compute metrics
    precision = precision_score(y_true, y_pred, zero_division=0)
    recall = recall_score(y_true, y_pred, zero_division=0)
    f1 = f1_score(y_true, y_pred, zero_division=0)
    accuracy = accuracy_score(y_true, y_pred)
    
    # Compute FPR
    cm = confusion_matrix(y_true, y_pred)
    if cm.shape == (2, 2):
        tn, fp, fn, tp = cm.ravel()
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0
    else:
        fpr = 0
    
    # Create results dictionary
    results = {
        'service': service_name,
        'k': k,
        'f1': f1,
        'precision': precision,
        'recall': recall,
        'accuracy': accuracy,
        'fpr': fpr
    }
    
    # Add optional parameters
    if l is not None:
        results['l'] = l
    if threshold is not None:
        results['threshold'] = threshold
    if eta is not None:
        results['eta'] = eta
    if contamination is not None:
        results['contamination'] = contamination
    
    # Create DataFrame and save
    results_df = pd.DataFrame([results])
    
    # Reorder columns for consistency
    if l is not None:  # FDSketch
        column_order = ['k', 'l', 'threshold', 'eta', 'service', 'f1', 'precision', 'recall', 'accuracy', 'fpr']
    else:  # Other detectors
        column_order = ['k', 'contamination', 'service', 'f1', 'precision', 'recall', 'accuracy', 'fpr']
    
    results_df = results_df[[col for col in column_order if col in results_df.columns]]
    results_df.to_csv(output_path, index=False)
    print(f"Metrics summary saved to {output_path}")


def plot_reconstruction_errors(errors, title="Reconstruction Errors", output_path=None):
    """ 
    Plot distribution of anomaly score 
    """
    train_errors = errors.get('train', [])
    
    fig, ax = plt.subplots(figsize=(9, 4))
    
    if len(train_errors) > 0:
        ax.hist(train_errors, bins=50, density=True, alpha=0.65, color='C0', 
                edgecolor='white', label='train scores')
    
    ax.set_title(title)
    ax.set_xlabel("anomaly score")
    ax.set_ylabel("density")
    ax.legend()
    plt.tight_layout()
    
    if output_path:
        plt.savefig(output_path, dpi=150)
        print(f"Reconstruction error distribution saved to {output_path}")
    plt.close()


def plot_timeseries_errors(timestamps, scores, threshold, title, output_path):
    """Plot reconstruction errors over time"""
    fig, ax = plt.subplots(figsize=(12, 4))
    timestamps_dt = pd.to_datetime(timestamps)
    transient = len(timestamps_dt) - len(scores)
    ax.plot(timestamps_dt[transient:], scores, label="Anomaly Score", linewidth=1)
    ax.axhline(y=threshold, color='r', linestyle='--', 
               label=f'Threshold ({threshold:.4f})', linewidth=1)
    ax.set_xlabel("Timestamp")
    ax.set_ylabel("Anomaly Score")
    ax.set_title(title)
    ax.legend()
    ax.grid(True, alpha=0.3)
    plt.xticks(rotation=45)
    # plt.ylim(0,threshold*2)
    plt.tight_layout()
    plt.savefig(output_path, dpi=150)
    print(f"Timeseries plot saved to {output_path}")
    plt.close()


# ========= VAE Model definition =========
class VAEModule(nn.Module):
    def __init__(self, input_dim, latent_dim):
        super(VAEModule, self).__init__()
        self.encoder = nn.Sequential(
            nn.Linear(input_dim, 64),
            nn.ReLU(),
            nn.Linear(64, 32),
            nn.ReLU(),
        )
        self.mu = nn.Linear(32, latent_dim)
        self.logvar = nn.Linear(32, latent_dim)

        self.decoder = nn.Sequential(
            nn.Linear(latent_dim, 32),
            nn.ReLU(),
            nn.Linear(32, 64),
            nn.ReLU(),
            nn.Linear(64, input_dim),
        )

    def encode(self, x):
        h = self.encoder(x)
        return self.mu(h), self.logvar(h)

    def reparameterize(self, mu, logvar):
        std = torch.exp(0.5 * logvar)
        eps = torch.randn_like(std)
        return mu + eps * std

    def decode(self, z):
        return self.decoder(z)

    def forward(self, x):
        mu, logvar = self.encode(x)
        z = self.reparameterize(mu, logvar)
        x_recon = self.decode(z)
        return x_recon, mu, logvar


def loss_function(x, x_recon, mu, logvar):
    recon_loss = F.mse_loss(x_recon, x, reduction="sum")
    kl_div = -0.5 * torch.sum(1 + logvar - mu.pow(2) - logvar.exp())
    return recon_loss + kl_div


# ========= VAE Wrapper =========
class VAE:
    def __init__(
        self, input_dim, latent_dim=10, batch_size=32, epochs=100, contamination=0.01, verbose=True
    ):
        self.batch_size = batch_size
        self.epochs = epochs
        self.verbose = verbose
        self.latent_dim = latent_dim
        self.input_dim = input_dim
        self.contamination = contamination
        self.anomaly_scores = {}
        self.error_scaler = None

        self.model = VAEModule(self.input_dim, self.latent_dim)
        self.optimizer = torch.optim.Adam(self.model.parameters(), lr=1e-3)
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model.to(self.device)

    def normalize_errors_and_score(self, reconstruction_errors, fit=False, smooth=False, window_size=5):
        """
        Normalize reconstruction error vectors and compute anomaly scores.
        
        Args:
            reconstruction_errors: (n_samples, n_features) reconstruction error vectors
            fit: If True, fit the scaler on these errors
            smooth: If True, apply moving average smoothing to final scores
            window_size: Window size for moving average
        
        Returns:
            Anomaly scores (1D array) computed as L2 norm of normalized errors
        """
        if fit:
            self.error_scaler = StandardScaler()
            normalized_errors = self.error_scaler.fit_transform(reconstruction_errors)
        else:
            if self.error_scaler is None:
                raise ValueError("Error scaler not fitted. Call with fit=True first.")
            normalized_errors = self.error_scaler.transform(reconstruction_errors)
        
        # Compute anomaly scores as L2 norm of normalized error vectors
        anomaly_scores = np.linalg.norm(normalized_errors, axis=1)
        
        # Apply smoothing if requested
        if smooth and len(anomaly_scores) >= window_size:
            weights = np.ones(window_size) / window_size
            anomaly_scores = np.convolve(anomaly_scores, weights, mode='same')
        
        return anomaly_scores

    def fit(self, X_train, batch_size=32):
        X_train_tensor = torch.tensor(X_train, dtype=torch.float32).to(self.device)
        train_loader = DataLoader(
            TensorDataset(X_train_tensor), batch_size=64, shuffle=True
        )

        self.model.train()
        for epoch in range(self.epochs):
            total_loss = 0
            for batch in train_loader:
                x_batch = batch[0]
                self.optimizer.zero_grad()
                x_recon, mu, logvar = self.model(x_batch)
                loss = loss_function(x_batch, x_recon, mu, logvar)
                loss.backward()
                self.optimizer.step()
                total_loss += loss.item()
            if self.verbose:
                if epoch % 10 == 0:
                    print(f"Epoch {epoch}, Loss: {total_loss:.2f}")
        
        # Compute reconstruction errors on training data
        self.model.eval()
        with torch.no_grad():
            x_train_recon, _, _ = self.model(X_train_tensor)
            # Reconstruction error vectors (per-component)
            recon_errors = (X_train_tensor - x_train_recon).cpu().numpy()
        
        # Normalize errors and compute anomaly scores
        anomaly_scores = self.normalize_errors_and_score(recon_errors, fit=True, smooth=False)
        self.anomaly_scores['train'] = anomaly_scores
        
        # Compute threshold based on contamination
        self.threshold = np.percentile(anomaly_scores, (1 - self.contamination) * 100)

    def predict(self, X_test, y_test=None, store_key='test'):
        self.model.eval()
        X_test_tensor = torch.tensor(X_test, dtype=torch.float32).to(self.device)
        with torch.no_grad():
            x_test_recon, _, _ = self.model(X_test_tensor)
            # Reconstruction error vectors
            recon_errors = (X_test_tensor - x_test_recon).cpu().numpy()
        
        # Normalize errors and compute anomaly scores
        anomaly_scores = self.normalize_errors_and_score(recon_errors, fit=True, smooth=False)
        self.anomaly_scores[store_key] = anomaly_scores
        
        y_pred = (anomaly_scores > self.threshold).astype(int)
        return y_pred

    def report(self, y_true, y_pred):
        print("Classification Report:")
        print(
            classification_report(
                y_true, y_pred, target_names=["Normal", "Anomaly"], zero_division=0
            )
        )

    def save(self, path):
        torch.save(self.model.state_dict(), path)

    def load(self, path):
        self.model.load_state_dict(torch.load(path, weights_only=True))

    def get_detector_size(self):
        """ Hyperparameter for VAE """
        return self.latent_dim


# ========= Sklearn-based Anomaly Detectors =========
class BaseDetector:
    """Base class for anomaly detectors with common interface."""
    
    def __init__(self, contamination=0.05, verbose=True):
        self.contamination = contamination
        self.verbose = verbose
        self.model = None
        self.anomaly_scores = {}
        self.feature_anomaly_scores = {}
        self.error_scaler = None
        self.threshold = None
    
    def normalize_errors_and_score(self, reconstruction_errors, fit=True, smooth=False, window_size=5):
        """
        Normalize reconstruction error vectors and compute anomaly scores.
        
        Based on QuoVadisTAD approach:
        https://github.com/ssarfraz/QuoVadisTAD/blob/main/quovadis_tad/dataset_utils/data_utils.py
        
        Args:
            reconstruction_errors: (n_samples, n_features) reconstruction error vectors
            fit: If True, fit the scaler on these errors
            smooth: If True, apply moving average smoothing to final scores
            window_size: Window size for moving average
        
        Returns:
            Anomaly scores (1D array) computed as L2 norm of normalized errors
        """
        if fit:
            self.error_scaler = StandardScaler()
            normalized_errors = self.error_scaler.fit_transform(reconstruction_errors)
        else:
            if self.error_scaler is None:
                raise ValueError("Error scaler not fitted. Call with fit=True first.")
            normalized_errors = self.error_scaler.transform(reconstruction_errors)
        
        # Compute anomaly scores as L2 norm of normalized error vectors
        anomaly_scores = np.linalg.norm(normalized_errors, axis=1)
        
        # Apply smoothing if requested
        if smooth and len(anomaly_scores) >= window_size:
            weights = np.ones(window_size) / window_size
            anomaly_scores = np.convolve(anomaly_scores, weights, mode='same')
        
        return anomaly_scores
    
    def fit(self, X_train):
        """Train the detector on the training data."""
        raise NotImplementedError
    
    def predict(self, X_test, y_test=None, store_key='test'):
        """Predict anomalies on the test data. Returns binary labels (0=normal, 1=anomaly)."""
        raise NotImplementedError
    
    def report(self, y_true, y_pred):
        """Print classification report."""
        print("Classification Report:")
        print(
            classification_report(
                y_true, y_pred, target_names=["Normal", "Anomaly"], zero_division=0
            )
        )
    
    def save(self, path):
        """Save the trained model."""
        import pickle
        with open(path, 'wb') as f:
            pickle.dump(self.model, f)
    
    def load(self, path):
        """Load a trained model."""
        import pickle
        with open(path, 'rb') as f:
            self.model = pickle.load(f)


class KNNDetector(BaseDetector):
    """k-Nearest Neighbors based anomaly detector."""
    
    def __init__(self, n_neighbors=5, contamination=0.05, verbose=True):
        super().__init__(contamination, verbose)
        self.n_neighbors = n_neighbors

    def fit(self, X_train):
        if self.verbose:
            print(f"Training kNN detector with n_neighbors={self.n_neighbors}...")
        self.model = NearestNeighbors(n_neighbors=self.n_neighbors)
        self.model.fit(X_train)
        
        # Compute distances (per-neighbor reconstruction errors)
        distances, _ = self.model.kneighbors(X_train)
        
        # Normalize and compute anomaly scores
        anomaly_scores = self.normalize_errors_and_score(distances, fit=True, smooth=False)
        
        self.anomaly_scores['train'] = anomaly_scores
        self.threshold = np.percentile(anomaly_scores, (1 - self.contamination) * 100)
    
    def predict(self, X_test, y_test=None, store_key='test'):
        distances, _ = self.model.kneighbors(X_test)
        
        # Normalize and compute anomaly scores
        anomaly_scores = self.normalize_errors_and_score(distances, fit=True, smooth=False)
        
        self.anomaly_scores[store_key] = anomaly_scores
        y_pred = (anomaly_scores > self.threshold).astype(int)
        return y_pred

    def get_detector_size(self):
        """ Hyperparameter for PCA """
        return self.n_neighbors

class PCADetector(BaseDetector):
    """PCA-based anomaly detector using reconstruction error."""
    
    def __init__(self, n_components=10, contamination=0.05, verbose=True):
        super().__init__(contamination, verbose)
        self.n_components = n_components
    
    def fit(self, X_train):
        if self.verbose:
            print(f"Training PCA detector with n_components={self.n_components}...")
        self.model = SklearnPCA(n_components=self.n_components)
        self.model.fit(X_train)
        
        # Compute reconstruction error vectors
        X_train_reduced = self.model.transform(X_train)
        X_train_reconstructed = self.model.inverse_transform(X_train_reduced)
        reconstruction_errors = X_train - X_train_reconstructed
        
        # Normalize errors and compute anomaly scores
        anomaly_scores = self.normalize_errors_and_score(reconstruction_errors, fit=True, smooth=False)
        # TODO
        # anomaly_scores = np.linalg.norm(reconstruction_errors, axis=1)
        
        self.anomaly_scores['train'] = anomaly_scores
        self.threshold = np.percentile(anomaly_scores, (1 - self.contamination) * 100)
    
    def predict(self, X_test, y_test=None, store_key='test'):
        X_test_reduced = self.model.transform(X_test)
        X_test_reconstructed = self.model.inverse_transform(X_test_reduced)
        reconstruction_errors = X_test - X_test_reconstructed
        
        # Normalize errors and compute anomaly scores
        anomaly_scores = self.normalize_errors_and_score(reconstruction_errors, fit=True, smooth=False)
        # TODO
        # anomaly_scores = np.linalg.norm(reconstruction_errors, axis=1)

        self.anomaly_scores[store_key] = anomaly_scores
        y_pred = (anomaly_scores > self.threshold).astype(int)
        return y_pred
    
    def get_detector_size(self):
        """ Hyperparameter for PCA """
        return self.n_components


class LOFDetector(BaseDetector):
    """Local Outlier Factor detector."""
    
    def __init__(self, n_neighbors=20, contamination=0.05, verbose=True):
        super().__init__(contamination, verbose)
        self.n_neighbors = n_neighbors
        self.model = LocalOutlierFactor(
            n_neighbors=self.n_neighbors,
            contamination=self.contamination,
            novelty=True
        )
    
    def fit(self, X_train):
        if self.verbose:
            print(f"Training LOF detector with n_neighbors={self.n_neighbors}...")
        self.model.fit(X_train)
        
        # LOF doesn't produce reconstruction errors per feature, so we use decision scores directly
        # Store as 2D for consistency with normalization interface
        decision_scores = -self.model.score_samples(X_train).reshape(-1, 1)
        
        # Normalize (already 1D, but wrapped as 2D for consistency)
        self.error_scaler = StandardScaler()
        normalized_scores_2d = self.error_scaler.fit_transform(decision_scores)
        anomaly_scores = normalized_scores_2d.flatten()
        
        self.anomaly_scores['train'] = anomaly_scores
        self.threshold = np.percentile(anomaly_scores, (1 - self.contamination) * 100)
    
    def predict(self, X_test, y_test=None, store_key='test'):
        decision_scores = -self.model.score_samples(X_test).reshape(-1, 1)
        normalized_scores_2d = self.error_scaler.transform(decision_scores)
        anomaly_scores = normalized_scores_2d.flatten()
        
        self.anomaly_scores[store_key] = anomaly_scores
        y_pred = (anomaly_scores > self.threshold).astype(int)
        return y_pred


class OneClassSVMDetector(BaseDetector):
    """One-Class SVM detector."""
    
    def __init__(self, kernel='rbf', nu=0.05, verbose=True):
        super().__init__(contamination=nu, verbose=verbose)
        self.kernel = kernel
        self.nu = nu
        self.model = OneClassSVM(kernel=self.kernel, nu=self.nu, gamma='auto')
    
    def fit(self, X_train):
        if self.verbose:
            print(f"Training One-Class SVM with kernel={self.kernel}, nu={self.nu}...")
        self.model.fit(X_train)
        
        # Get decision scores (not per-feature, so treat as 1D)
        decision_scores = -self.model.score_samples(X_train).reshape(-1, 1)
        
        self.error_scaler = StandardScaler()
        normalized_scores_2d = self.error_scaler.fit_transform(decision_scores)
        anomaly_scores = normalized_scores_2d.flatten()
        
        self.anomaly_scores['train'] = anomaly_scores
        self.threshold = np.percentile(anomaly_scores, (1 - self.contamination) * 100)
    
    def predict(self, X_test, y_test=None, store_key='test'):
        decision_scores = -self.model.score_samples(X_test).reshape(-1, 1)
        normalized_scores_2d = self.error_scaler.transform(decision_scores)
        anomaly_scores = normalized_scores_2d.flatten()
        
        self.anomaly_scores[store_key] = anomaly_scores
        y_pred = (anomaly_scores > self.threshold).astype(int)
        return y_pred


class GMMDetector(BaseDetector):
    """Gaussian Mixture Model detector."""
    
    def __init__(self, n_components=2, contamination=0.05, verbose=True):
        super().__init__(contamination, verbose)
        self.n_components = n_components
        self.model = GaussianMixture(n_components=self.n_components, random_state=42)
    
    def fit(self, X_train):
        if self.verbose:
            print(f"Training GMM detector with n_components={self.n_components}...")
        self.model.fit(X_train)
        
        # Negative log-likelihood as anomaly indicator
        log_likelihood = self.model.score_samples(X_train)
        decision_scores = -log_likelihood.reshape(-1, 1)
        
        self.error_scaler = StandardScaler()
        normalized_scores_2d = self.error_scaler.fit_transform(decision_scores)
        anomaly_scores = normalized_scores_2d.flatten()
        
        self.anomaly_scores['train'] = anomaly_scores
        self.threshold = np.percentile(anomaly_scores, (1 - self.contamination) * 100)
    
    def predict(self, X_test, y_test=None, store_key='test'):
        log_likelihood = self.model.score_samples(X_test)
        decision_scores = -log_likelihood.reshape(-1, 1)
        
        normalized_scores_2d = self.error_scaler.transform(decision_scores)
        anomaly_scores = normalized_scores_2d.flatten()
        
        self.anomaly_scores[store_key] = anomaly_scores
        y_pred = (anomaly_scores > self.threshold).astype(int)
        return y_pred


class FDSketchDetector(BaseDetector):
    """Frequent Directions Sketch-based anomaly detector using subspace analysis."""
    
    def __init__(self, k=None, ell=None, input_dim=None, contamination=0.05, 
                 sketch_type='frequent_directions', eta=0.0, verbose=True,
                 normalization='welford', alpha=0.001):
        super().__init__(contamination, verbose)
        
        if input_dim is None:
            raise ValueError("input_dim must be provided for FDSketch detector")
        
        self.input_dim = input_dim
        self.ell = ell if ell is not None else int(np.sqrt(input_dim))
        self.k = k if k is not None else self.ell
        self.eta = eta
        self.threshold_percentile = (1 - contamination) * 100
        
        if self.k > self.ell:
            raise ValueError(f"k={self.k} cannot be greater than ell={self.ell}")
        
        if sketch_type.lower() == 'fast_frequent_directions':
            sketch_class = FastFrequentDirections
        else:
            sketch_class = FrequentDirections
        
        self.sketch = sketch_class(d=self.input_dim, ell=self.ell)
        self.sketch_type = sketch_type
        self.Utk = None
        self.UtkT = None
        
        # Online normalization parameters
        self.normalization = normalization.lower()  # 'welford' or 'ewma' or 'none'
        self.alpha = alpha  # EWMA decay factor
        
        # Welford statistics (per feature dimension)
        self.welford_count = 0
        self.welford_mean = np.zeros(input_dim)
        self.welford_M2 = np.zeros(input_dim)
        self.welford_std = np.ones(input_dim)
        
        # EWMA statistics (per feature dimension)
        self.ewma_mean = np.zeros(input_dim)
        self.ewma_S = np.zeros(input_dim)
        self.ewma_std = np.ones(input_dim)
        self.ewma_initialized = False
        
        self.eps = 1e-8  # Small constant to avoid division by zero
    
    def _update_welford(self, x):
        """Update Welford statistics with new sample x."""
        self.welford_count += 1
        delta = x - self.welford_mean
        self.welford_mean += delta / self.welford_count
        delta2 = x - self.welford_mean
        self.welford_M2 += delta * delta2
        
        if self.welford_count > 1:
            variance = self.welford_M2 / (self.welford_count - 1)
            self.welford_std = np.sqrt(np.maximum(variance, self.eps))
    
    def _update_ewma(self, x):
        """Update EWMA statistics with new sample x."""
        if not self.ewma_initialized:
            self.ewma_mean = x.copy()
            self.ewma_S = np.zeros_like(x)
            self.ewma_std = np.ones_like(x)
            self.ewma_initialized = True
        else:
            self.ewma_mean = (1 - self.alpha) * self.ewma_mean + self.alpha * x
            self.ewma_S = (1 - self.alpha) * self.ewma_S + self.alpha * (x - self.ewma_mean) ** 2
            self.ewma_std = np.sqrt(np.maximum(self.ewma_S, self.eps))
    
    def _normalize_error_online(self, error_vec):
        """
        Normalize reconstruction error vector using online statistics.
        
        Args:
            error_vec: reconstruction error vector (input_dim,)
            
        Returns:
            normalized error vector and scalar anomaly score
        """
        if self.normalization == 'welford':
            # Update statistics with this error
            self._update_welford(error_vec)
            # Normalize using current statistics
            normalized_error = error_vec / self.welford_std
        elif self.normalization == 'ewma':
            # Update statistics with this error
            self._update_ewma(error_vec)
            # Normalize using current statistics
            normalized_error = error_vec / self.ewma_std
        elif self.normalization == 'none':
            # No normalization
            normalized_error = error_vec
        else:
            raise ValueError(f"Unknown normalization method: {self.normalization}")
        
        # Compute anomaly score as L2 norm of normalized error
        anomaly_score = np.linalg.norm(normalized_error)
        return normalized_error, anomaly_score
    
    def _update_sketch(self, yn):
        """Update sketch with normalized sample and recompute reconstruction basis."""
        self.sketch.append(yn)
        Vt = self.sketch.get_reconstruction_basis()
        # take first k rows (store both for performance)
        self.Utk = Vt[:self.k, :].T
        self.UtkT = Vt[:self.k, :]
    
    def _classify_sample(self, y, th=0, eta=0, update_stats=True):
        """
        Classify input vector y and optionally update sketch.
        
        Args:
            y: input vector
            th: classification threshold
            eta: probability of updating on anomalous samples
            update_stats: whether to update normalization statistics
            
        Returns:
            (is_anomaly, score, score_vec): classification result, anomaly score, and error vector
        """
        # normalize input vector
        norm_ = np.linalg.norm(y)
        yn = y / norm_ if norm_ else y
        
        # optimal least-squares solution
        xi = yn @ self.Utk
        
        # get reconstruction error vector (not normalized yet)
        error_vec = yn - xi @ self.UtkT
        
        # Apply online normalization to error vector
        if update_stats:
            normalized_error, score = self._normalize_error_online(error_vec)
        else:
            # Use existing statistics without updating
            if self.normalization == 'welford':
                normalized_error = error_vec / self.welford_std
            elif self.normalization == 'ewma':
                normalized_error = error_vec / self.ewma_std
            elif self.normalization == 'none':
                normalized_error = error_vec
            else:
                raise ValueError(f"Unknown normalization method: {self.normalization}")
            score = np.linalg.norm(normalized_error)
        
        # update left-singular values (use only non-anomalous data)
        if score <= th or random.random() < eta:
            self._update_sketch(yn)
        
        # binary classification
        return (score > th, score, normalized_error)
    
    def fit(self, X_train):
        if self.verbose:
            print(f"Training FDSketch detector with k={self.k}, ell={self.ell}, sketch={self.sketch_type}...")
            print(f"Using {self.normalization} normalization" + (f" (alpha={self.alpha})" if self.normalization == 'ewma' else ""))
        
        # Initialize sketch with training data
        for sample in X_train:
            norm_ = np.linalg.norm(sample)
            yn = sample / norm_ if norm_ else sample
            self._update_sketch(yn)
        
        if self.normalization == 'welford':
            # For Welford: Compute reconstruction errors offline first (without normalization)
            error_vecs = []
            for sample in X_train:
                norm_ = np.linalg.norm(sample)
                yn = sample / norm_ if norm_ else sample
                xi = yn @ self.Utk
                error_vec = yn - xi @ self.UtkT
                error_vecs.append(error_vec)
            
            error_vecs = np.array(error_vecs)
            
            # Compute offline mean and std for each feature dimension
            self.welford_mean = np.mean(error_vecs, axis=0)
            self.welford_std = np.std(error_vecs, axis=0, ddof=1)
            self.welford_std = np.maximum(self.welford_std, self.eps)
            
            # Initialize Welford state with training data statistics
            self.welford_count = len(error_vecs)
            self.welford_M2 = self.welford_std ** 2 * (self.welford_count - 1)
            
            # Compute normalized scores
            normalized_errors = error_vecs / self.welford_std
            scores = np.linalg.norm(normalized_errors, axis=1).tolist()
            
            if self.verbose:
                print(f"Welford initialized with offline statistics from {self.welford_count} training samples")
        
        elif self.normalization == 'ewma':
            # For EWMA: Use online updates during training
            scores = []
            for sample in X_train:
                _, score, _ = self._classify_sample(sample, th=0, eta=0, update_stats=True)
                scores.append(score)
        
        elif self.normalization == 'none':
            # No normalization: just compute raw reconstruction error norms
            scores = []
            for sample in X_train:
                _, score, _ = self._classify_sample(sample, th=0, eta=0, update_stats=False)
                scores.append(score)
        
        else:
            raise ValueError(f"Unknown normalization method: {self.normalization}")
        
        self.anomaly_scores['train'] = scores
        
        # Discard transient period when using EWMA (2 full EWMA time constants = 2/alpha)
        transient = int(2 / self.alpha - 1) if self.normalization == 'ewma' else 0
        if self.verbose and self.normalization == 'ewma':
            print(f"Transient period: {transient} samples (discarding initial EWMA convergence)")
        
        self.threshold = np.percentile(scores[transient:], self.threshold_percentile)
        
        if self.verbose:
            print(f"FDSketch training complete. Threshold (p{self.threshold_percentile}) set to: {self.threshold:.6f}")
    
    def predict(self, X_test, y_test=None, store_key='test'):
        if self.threshold is None:
            raise ValueError("Detector must be trained (fit) before prediction")
        
        # Collect scores and continue updating online statistics from training state
        # - For Welford: starts from offline statistics computed during fit(), then updates online
        # - For EWMA: continues from trained state (ewma_initialized=True prevents re-initialization)
        scores = []
        feature_scores = []
        y_pred = []
        for sample in X_test:
            prediction, score, feature_score = self._classify_sample(sample, th=self.threshold, eta=self.eta, update_stats=True)
            scores.append(score)
            y_pred.append(int(prediction))
            feature_scores.append(feature_score)
        
        self.anomaly_scores[store_key] = scores
        self.feature_anomaly_scores[store_key] = np.array(feature_scores)
        y_pred = np.array(y_pred)
        return y_pred
    
    def get_detector_size(self):
        """Hyperparameter for FDSketch"""
        return self.k


# ========= Detector Factory =========
def get_detector(detector_name, input_dim=None, contamination=0.05, verbose=True, detector_dim=None):
    """Factory function to create anomaly detectors."""
    detector_name = detector_name.lower()
    
    if detector_name == 'vae':
        if detector_dim is None:
            detector_dim = 10
        latent_dim = min(detector_dim, input_dim) if input_dim else detector_dim
        return VAE(input_dim=input_dim, latent_dim=latent_dim, contamination=contamination, verbose=verbose)
    elif detector_name == 'knn':
        if detector_dim is None:
            detector_dim = 1 # 1-NN makes sense for a AD task
        return KNNDetector(n_neighbors=detector_dim, contamination=contamination, verbose=verbose)
    elif detector_name == 'pca':
        if detector_dim is None:
            detector_dim = int(math.sqrt(input_dim)) if input_dim else min(detector_dim, input_dim // 2)
        return PCADetector(n_components=detector_dim, contamination=contamination, verbose=verbose)
    elif detector_name == 'lof':
        return LOFDetector(n_neighbors=detector_dim, contamination=contamination, verbose=verbose)
    elif detector_name == 'ocsvm' or detector_name == 'oneclasssvm':
        return OneClassSVMDetector(kernel='rbf', nu=contamination, verbose=verbose)
    elif detector_name == 'gmm':
        return GMMDetector(n_components=detector_dim, contamination=contamination, verbose=verbose)
    elif detector_name == 'fdsketch' or detector_name == 'fd':
        return FDSketchDetector(input_dim=input_dim, k=detector_dim, 
                               contamination=contamination, verbose=verbose)
    elif detector_name == 'fdsketch_fast' or detector_name == 'fd_fast':
        return FDSketchDetector(input_dim=input_dim, k=detector_dim,
                              contamination=contamination, sketch_type='fast_frequent_directions', 
                              verbose=verbose)
    else:
        available_detectors = ['vae', 'knn', 'pca', 'lof', 'ocsvm', 'gmm', 'fdsketch', 'fdsketch_fast']
        raise ValueError(f"Unknown detector: {detector_name}. Available detectors: {available_detectors}")


if __name__ == "__main__":
    import argparse

    argparser = argparse.ArgumentParser(description='Train and test anomaly detection models.')
    argparser.add_argument('--id', type=str, help='Experiment ID', required=True)
    argparser.add_argument('--service', "-s", type=str, help='Service name', required=True)
    argparser.add_argument('--detector', '-d', type=str, 
                          help='Anomaly detector to use', 
                          default='vae')
    argparser.add_argument('--contamination', '-c', type=float, 
                          help='Expected proportion of anomalies (default: 0.05)', 
                          default=0.05)
    argparser.add_argument('--k', type=int, 
                           help='Detector dimensionality parameter', 
                           default=None)
    argparser.add_argument('--skip-normalize', action='store_true', 
                           help='Skip input data normalization', 
                           default=False)
    argparser.add_argument('--plot', action='store_true', 
                           help='Enable plot generation', 
                           default=False)

    args = argparser.parse_args()
    EXPERIMENT = args.id
    service = args.service
    detector_name = args.detector.lower()
    contamination = args.contamination
    k_param = args.k
    
    # ===== initialize random seed =======
    random.seed(time.time())

    # ========= Path Initialization =========
    BASE_DIR = os.getenv('DATASET_DIR')
    if BASE_DIR is None:
        raise ValueError("DATASET_DIR environment variable is not set.")
    
    METRICS_DIR = f"{BASE_DIR}/{EXPERIMENT}/metrics/"
    if not os.path.exists(METRICS_DIR):
        print(f"Directory {METRICS_DIR} does not exist.")
        exit(1)
    
    # Create unified directory structure: results/<detector>/<service>/k{k}_c{contamination}/
    contamination_str = f"{contamination:.3f}".replace('.', '_')
    config_dir = f"k{k_param}_c{contamination_str}" if k_param is not None else f"c{contamination_str}"
    
    # create result directory
    SVC_DIR = f"{BASE_DIR}/{EXPERIMENT}/results/{detector_name}/{service}"
    RESULTS_DIR = f"{SVC_DIR}/{config_dir}/"
    os.makedirs(RESULTS_DIR, exist_ok=True)

    TRAINED_MODEL_DIR = f"{BASE_DIR}/{EXPERIMENT}/trained_models/"
    os.makedirs(TRAINED_MODEL_DIR, exist_ok=True)

    # Load data
    X_train, X_val, X_test, y_val, y_test, train_ts, val_ts, test_ts = load_and_preprocess_data(service, METRICS_DIR, normalize=(not args.skip_normalize))
    input_dim = X_train.shape[1]

    # Determine file extension
    model_ext = '.pth' if detector_name == 'vae' else '.pkl'
    model_path = os.path.join(TRAINED_MODEL_DIR, f"{service}_{detector_name}_{config_dir}{model_ext}")

    # Training phase
    detector = get_detector(detector_name, input_dim=input_dim, contamination=contamination, 
                           verbose=True, detector_dim=k_param)

    # after we create the detector, we can get the actual k parameter used when k is None and the detector decides it
    k_param = detector.get_detector_size()

    print("=" * 70)
    print(f"Service: {service} | Detector: {detector_name.upper()} | k={k_param} | contamination={contamination}")
    print("=" * 70)

    print(f"Input dimension: {input_dim}")
    print(f"Train shape: {X_train.shape}")
    if X_val is not None:
        print(f"Validation shape: {X_val.shape}")
    print(f"Test shape: {X_test.shape}")
    print(f"\nTraining {detector_name.upper()} detector...")

    detector.fit(X_train)
    detector.save(model_path)
    print(f"Model saved to {model_path}")

    # plot reconstruction error time series for training set
    plot_timeseries_errors(train_ts, detector.anomaly_scores['train'], detector.threshold,
                         f"{detector_name.upper()} Training Anomaly Scores - {service}",
                         f"{RESULTS_DIR}/reconstruction_error_timeseries_train.png")

    # Validation phase (if validation data exists)
    if X_val is not None and y_val is not None:
        print(f"\nEvaluating on validation set...")
        y_pred_val = detector.predict(X_val, y_val, store_key='val')
        
        # Load original validation dataframe and add predictions
        df_val_orig = pd.read_csv(f"{METRICS_DIR}/{service}/data_validation_labeled.csv")
        val_scores = detector.anomaly_scores.get('val', None)
        save_predictions(df_val_orig, y_pred_val, 
                        f"{RESULTS_DIR}/classification_val.csv", 
                        scores=val_scores)
        
        # Save validation metrics summary (results_val.csv)
        save_metrics_summary(service, k_param, contamination, y_val, y_pred_val,
                           f"{RESULTS_DIR}/results_val.csv")
        
        if args.plot and val_scores is not None:
            # Plot validation timeseries
            plot_timeseries_errors(val_ts, val_scores, detector.threshold,
                                 f"{detector_name.upper()} Validation Anomaly Scores - {service}",
                                 f"{RESULTS_DIR}/reconstruction_error_timeseries_val.png")

    # Test phase
    if y_test is not None:
        print(f"\nEvaluating on test set...")
        y_pred_test = detector.predict(X_test, y_test, store_key='test')
        
        # Load original test dataframe and add predictions
        df_test_orig = pd.read_csv(f"{METRICS_DIR}/{service}/data_test_labeled.csv")
        test_scores = detector.anomaly_scores.get('test', None)
        save_predictions(df_test_orig, y_pred_test, 
                        f"{RESULTS_DIR}/classification.csv",
                        scores=test_scores)
        
        # Save test metrics summary (results.csv)
        save_metrics_summary(service, k_param, contamination, y_test, y_pred_test,
                           f"{RESULTS_DIR}/results.csv")

        if args.plot:
            # Plot test timeseries
            if test_scores is not None:
                plot_timeseries_errors(test_ts, test_scores, detector.threshold,
                                     f"{detector_name.upper()} Test Anomaly Scores - {service}",
                                     f"{RESULTS_DIR}/reconstruction_error_timeseries_test.png")


            test_scores_feature = detector.feature_anomaly_scores.get('test', None)
            # find top-3 features with highest median anomaly scores
            top3_features = pd.DataFrame(test_scores_feature).max().sort_values(ascending=False).head(3).index.tolist()
            print("Top-3 anomalous features (by max score):", top3_features)

            if test_scores_feature is not None:
                # Plot for a specific feature (e.g., CPU usage)
                for feature_index in top3_features:
                    plot_timeseries_errors(test_ts, test_scores_feature[:, feature_index], detector.threshold,
                                        f"{detector_name.upper()} Test Feature[{feature_index}] - {service}",
                                        f"{RESULTS_DIR}/feature_{feature_index}_timeseries_test.png")
                    
            # Plot score distributions
            plot_reconstruction_errors(detector.anomaly_scores,
                                      title=f"{detector_name.upper()} Anomaly Score Distribution - {service}",
                                      output_path=f"{RESULTS_DIR}/reconstruction_errors.png")

    print("\n" + "=" * 70)
    print(f"✅ Completed! Results saved to: {RESULTS_DIR}")
    print("=" * 70)
    print()
