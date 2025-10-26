#!/usr/bin/env python3
"""
Dynamic Sampling Utilities

This module provides core utilities for dynamic sampling of time series data
based on anomaly detection predictions.

Key Functions:
-------------
apply_sampling_strategy() : Determine which points to sample (creates sampling columns)
reconstruct_signal()      : Reconstruct signal from sampled points using interpolation  
apply_dynamic_sampling()  : Convenience function combining both steps above
compute_correlation_metrics() : Compute correlation between original and reconstructed signals
uniform_sampling()        : Compute baseline metrics for uniform sampling only

The sampling and reconstruction are decoupled to allow flexible workflows.
"""

import pandas as pd
import numpy as np
from scipy import signal


def apply_sampling_strategy(df_test, uniform_sampling_interval='30s', sifter_sampler=None):
    """
    Apply sampling strategy to determine which points to sample.
    
    This function marks rows for sampling based on three strategies:
    - bias_sampling: Sample when anomaly is predicted
    - uniform_sampling: Sample at regular time intervals
    - sifter_sampling: Sample based on adaptive probabilities from SifterSampler
    
    Args:
        df_test: DataFrame with 'predicted' column
        uniform_sampling_interval: Time interval for baseline sampling (default: 30s)
        sifter_sampler: Optional SifterSampler object for adaptive sampling
    
    Returns:
        DataFrame with sampling columns added (bias_sampling, uniform_sampling, sifter_sampling, sampled)
    """
    df = df_test.copy()
    print("==> Num anomalies flagged:", df['predicted'].sum())
    
    if sifter_sampler:
        # if Sifter is provided, it already gives a way to implement a budgeted sampling + bias
        
        df['sifter_sampling'] = 0.0
        df['sampled'] = False
        
        if 'score' not in df.columns:
            raise ValueError("DataFrame must contain 'score' column for sifter sampling")
        
        for idx in df.index:
            score = df.loc[idx, 'score']
            rho_t = sifter_sampler.sample(score)
            # save rho_t
            df.loc[idx, 'sifter_sampling'] = rho_t
            # Sample with probability rho_t
            if np.random.random() < rho_t:
                df.loc[idx, 'sampled'] = True

    else:
        # otherwise, we do it manually and sample when anomaly is predicted
        
        df['bias_sampling'] = False
        df['uniform_sampling'] = False
        
        # Baseline sampling: every N seconds
        df['_interval'] = df.index.floor(uniform_sampling_interval)
        df.loc[~df.duplicated(subset=['_interval']), 'uniform_sampling'] = True
        df.drop(columns=['_interval'], inplace=True)
        
        # Sample when anomaly is predicted
        df.loc[df['predicted'] == 1, 'bias_sampling'] = True

        df['sampled'] = (df['bias_sampling'] | df['uniform_sampling'])
    
    print("==> Num points sampled", df['sampled'].sum())

    return df


def reconstruct_signal(df_sampled, interpolation_method='linear'):
    """
    Reconstruct full signal from sampled points using interpolation.
    
    This function takes a DataFrame with sampling indicators and reconstructs
    the full time series by interpolating between sampled points.
    
    Args:
        df_sampled: DataFrame with 'sampled' column and value columns
        interpolation_method: Method for filling missing values
            - 'ffill': Forward fill (last value carried forward)
            - 'linear': Linear interpolation between samples
            - 'cubic': Cubic spline interpolation
            - 'time': Time-weighted linear interpolation
            - 'nearest': Nearest neighbor
    
    Returns:
        tuple: (DataFrame with reconstructed signals, list of value column names)
    """
    # Identify value columns
    value_cols = [x for x in df_sampled.columns if 'value' in x]
    
    df = df_sampled.copy()
    
    # Discard non-sampled values by setting to nan
    mask = ~df['sampled']
    df.loc[mask, value_cols] = np.nan
    
    # Apply interpolation method
    if interpolation_method == 'ffill':
        df[value_cols] = df[value_cols].ffill()
    elif interpolation_method == 'linear':
        df[value_cols] = df[value_cols].interpolate(method='linear', limit_direction='forward')
    elif interpolation_method == 'cubic':
        df[value_cols] = df[value_cols].interpolate(method='cubic', limit_direction='forward')
    elif interpolation_method == 'time':
        # Time-aware interpolation (uses timestamp index)
        df[value_cols] = df[value_cols].interpolate(method='time', limit_direction='forward')
    elif interpolation_method == 'nearest':
        df[value_cols] = df[value_cols].interpolate(method='nearest', limit_direction='forward')
    else:
        raise ValueError(f"Unknown interpolation method: {interpolation_method}")
    
    # Handle any remaining NaNs at the beginning (backfill)
    df[value_cols] = df[value_cols].bfill()
    
    return df, value_cols


def apply_dynamic_sampling(df_test, uniform_sampling_interval='30s', interpolation_method='linear', sifter_sampler=None):
    """
    Apply dynamic sampling logic and reconstruct signal (combined workflow).
    
    This is a convenience function that combines apply_sampling_strategy() and
    reconstruct_signal() for backward compatibility.
    
    Args:
        df_test: DataFrame with 'predicted' column and value columns
        uniform_sampling_interval: Time interval for baseline sampling (default: 30s)
        interpolation_method: Method for filling missing values
        sifter_sampler: Optional SifterSampler object for adaptive sampling
    
    Returns:
        tuple: (DataFrame with sampled signals, list of value column names)
    """
    # Apply sampling strategy
    df_sampled = apply_sampling_strategy(df_test, uniform_sampling_interval, sifter_sampler)
    
    # Reconstruct signal
    df_reconstructed, value_cols = reconstruct_signal(df_sampled, interpolation_method)
    
    return df_reconstructed, value_cols


def compute_correlation_metrics(df_sampled, df_original, value_cols, time_slice=None):
    """
    Compute normalized cross-correlation, MAE, and RMSE for each metric.
    
    Args:
        df_sampled: DataFrame with sampled signals
        df_original: DataFrame with original signals
        value_cols: List of value column names
        time_slice: Optional time slice to analyze (e.g., '2023-12-04 10:56:00')
    
    Returns:
        DataFrame with correlation, MAE, and RMSE results per metric
    """
    ratios = []
    maes = []
    rmses = []
    cols = []
    pearsons = []

    for v in value_cols:
        if time_slice:
            sig_sampled = df_sampled.loc[:time_slice, v].to_numpy()
            sig_original = df_original.loc[:time_slice, v].to_numpy()
            num_samples = df_sampled.loc[:time_slice, 'sampled'].sum()
        else:
            sig_sampled = df_sampled[v].to_numpy()
            sig_original = df_original[v].to_numpy()
            num_samples = df_sampled['sampled'].sum()
        
        # check if any nan in sig_sampled
        if np.isnan(sig_sampled).any():
            print(f"Warning: NaN values found in sampled signal for metric {v}. Skipping.")
            continue
        
        # Compute normalized cross-correlation
        corr = signal.correlate(sig_sampled, sig_original)
        autocorr = signal.correlate(sig_original, sig_original)
        lags = signal.correlation_lags(len(sig_original), len(sig_sampled))
        lag0 = np.where(lags == 0)[0]
        
        if autocorr[lag0] != 0:
            ratio = corr[lag0] / autocorr[lag0]
            ratios.append(ratio[0])
            cols.append(v)
            
            # Compute MAE and RMSE
            mae = np.mean(np.abs(sig_original - sig_sampled))
            rmse = np.sqrt(np.mean((sig_original - sig_sampled)**2))
            pearson_corr = np.corrcoef(sig_original, sig_sampled)[0, 1]
            maes.append(mae)
            rmses.append(rmse)
            pearsons.append(pearson_corr)
    
    ret = pd.DataFrame({
        'correlation': ratios,
        'mae': maes,
        'rmse': rmses,
        'pearson': pearsons,
        'metric': cols,
    })

    ret['num_samples'] = num_samples

    return ret


def uniform_sampling(df_test, baseline_interval='30s', value_cols=None):
    """
    Compute correlation metrics for uniform sampling baseline (no detector).
    
    Args:
        df_test: Original test DataFrame
        baseline_interval: Sampling interval for uniform sampling
        value_cols: List of columns to compute correlation for. If None, uses all numeric columns.
    
    Returns:
        DataFrame with correlation metrics for uniform sampling
    """
    # Create a copy with no anomaly predictions (all False)
    df_no_detector = df_test.copy()
    df_no_detector['predicted'] = False
    
    # Apply uniform sampling only
    df_sampled, cols = apply_dynamic_sampling(df_no_detector, uniform_sampling_interval=baseline_interval)
    
    # Use provided columns or detected columns
    if value_cols is None:
        value_cols = cols
    
    # Compute correlation metrics
    corr_df = compute_correlation_metrics(df_sampled, df_test, value_cols)
    
    return corr_df
