#!/usr/bin/env python3
"""
DEPRECATED: This file is deprecated and kept for backward compatibility only.

The code has been refactored into modular components in adaptive-sampling/:
  - sampling.py: Core sampling utilities
  - compare_sampling.py: Comparison and loading functions
  - plot/: Plotting functions organized by type

See adaptive-sampling/README_SAMPLING.md for documentation.

---

Compare Anomaly Detectors on Dynamic Sampling Task

This script evaluates how different anomaly detectors perform on adaptive
metric sampling by computing normalized cross-correlation between sampled
and original signals.

Usage:
    python compare_sampling.py --id EXPERIMENT_ID --service SERVICE_NAME \
        --detectors DETECTOR1 DETECTOR2 ... \
        --contamination C1 C2 ...
"""

import warnings
warnings.warn(
    "plot_sampling_performance.py is deprecated. Use the refactored modules: "
    "sampling.py, compare_sampling.py, and plot/. "
    "See README_SAMPLING.md in adaptive-sampling/",
    DeprecationWarning,
    stacklevel=2
)

import os
import sys
import argparse
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from scipy import signal


def load_predictions(RESULTS_DIR, service_name, detector_name, contamination, **kwargs):
    """Load prediction results for a given detector and contamination."""
    contamination_str = f"{contamination:.3f}".replace('.', '_')
    filename = f"classification.csv"
    # get all keys in kwargs
    kwards_keys = list(kwargs.keys())

    config_label = ""
    for k in kwards_keys:
        config_label += f"{k}{kwargs[k]}_"
    config_label += f"c{contamination_str}"
    
    filepath = os.path.join(RESULTS_DIR, detector_name, service_name, config_label, filename)
    print(f"Loading predictions from {filepath}...")

    if not os.path.exists(filepath):
        print(f"Warning: {filepath} not found.")
        return None
    
    df = pd.read_csv(filepath, parse_dates=['timestamp'], index_col='timestamp')
    
    return df


def apply_dynamic_sampling(df_test, uniform_sampling_interval='30s', interpolation_method='linear'):
    """
    Apply dynamic sampling logic based on predictions.
    
    Args:
        df_test: DataFrame with 'predicted' column and value columns
        baseline_interval: Time interval for baseline sampling (default: 30s)
        interpolation_method: Method for filling missing values
            - 'ffill': Forward fill (last value carried forward)
            - 'linear': Linear interpolation between samples
            - 'cubic': Cubic spline interpolation
            - 'time': Time-weighted linear interpolation
            - 'nearest': Nearest neighbor
    
    Returns:
        DataFrame with sampled signals
    """
    # Identify value columns
    value_cols = [x for x in df_test.columns if 'value' in x]
    
    df = df_test.copy()
    df['bias_sampling'] = False
    df['uniform_sampling'] = False
    
    # Baseline sampling: every N seconds
    df['_interval'] = df.index.floor(uniform_sampling_interval)
    df.loc[~df.duplicated(subset=['_interval']), 'uniform_sampling'] = True
    df.drop(columns=['_interval'], inplace=True)
    
    print("==> Num anomalies found", df['predicted'].sum())

    # Sample when anomaly is predicted
    df.loc[df['predicted'] == 1, 'bias_sampling'] = True
    
    mask = ~(df['bias_sampling'] | df['uniform_sampling'])
    # Discard non-sampled values by setting to nan
    df.loc[mask, value_cols] = np.nan
    df['sampled'] = ~mask
    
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
    
    print("==> Num sampled", df['bias_sampling'].sum() + df['uniform_sampling'].sum())

    return df, value_cols


def compute_correlation_metrics(df_sampled, df_original, value_cols, time_slice=None):
    """
    Compute normalized cross-correlation for each metric.
    
    Args:
        df_sampled: DataFrame with sampled signals
        df_original: DataFrame with original signals
        value_cols: List of value column names
        time_slice: Optional time slice to analyze (e.g., '2023-12-04 10:56:00')
    
    Returns:
        DataFrame with correlation results per metric
    """
    ratios = []
    cols = []

    for v in value_cols:
        if time_slice:
            sig_sampled = df_sampled.loc[:time_slice, v].to_numpy()
            sig_original = df_original.loc[:time_slice, v].to_numpy()
            num_samples = df_sampled.loc[:time_slice, 'sampled'].sum()
        else:
            sig_sampled = df_sampled[v].to_numpy()
            sig_original = df_original[v].to_numpy()
            num_samples = df_sampled['sampled'].sum()
        
        # check is any nan in sig_sampled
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
    
    ret = pd.DataFrame({
        'correlation': ratios,
        'metric': cols,
    })

    ret['num_samples'] = num_samples

    return ret


def compare_detectors_sampling(RESULTS_DIR, service_name, detectors, contaminations, 
                               baseline_interval='30s', time_slice=None):
    """
    Compare sampling performance across detectors and contamination levels.
    
    Returns:
        DataFrame with comparison results
    """
    results = []
    
    # Load original test data (non-normalized)
    test_file = os.path.join(RESULTS_DIR, '..', 'metrics', service_name, 'data_test.csv')
    if not os.path.exists(test_file):
        print(f"Error: {test_file} not found.")
        return None
    
    df_original = pd.read_csv(test_file, index_col='timestamp', parse_dates=['timestamp'])
    
    print(f"Comparing {len(detectors)} detectors × {len(contaminations)} contaminations = "
          f"{len(detectors) * len(contaminations)} configurations\n")
    
    for detector in detectors:
        for contamination in contaminations:
            print(f"Processing {detector} with contamination={contamination}...")
            
            # Load predictions (this is test dataset with prediction column, i.e., anomaly detected 0 or 1)
            df_pred = load_predictions(RESULTS_DIR, service_name, detector, contamination)
            if df_pred is None:
                continue
            
            # Apply dynamic sampling
            df_sampled, value_cols = apply_dynamic_sampling(df_pred, baseline_interval)
            
            # Compute correlation metrics (use original data, not normalized)
            corr_df = compute_correlation_metrics(
                df_sampled, df_original, value_cols, time_slice
            )
            
            # Add detector and contamination info
            corr_df['detector'] = detector
            corr_df['contamination'] = contamination
            
            
            # Store per-metric results
            results.append(corr_df)
    
    if not results:
        print("No results generated.")
        return None
    
    # Combine all results
    all_results = pd.concat(results, ignore_index=True)
    return all_results


def plot_per_contamination(results_df, output_dir=None):
    """
    Create separate plots for each contamination level.
    
    Args:
        results_df: DataFrame with comparison results
        output_dir: Optional directory to save plots
    """
    contaminations = sorted(results_df['contamination'].unique())
    
    for contamination in contaminations:
        contam_data = results_df[results_df['contamination'] == contamination]
        
        # Aggregate by detector
        summary = contam_data.groupby('detector').agg({
            'correlation': 'mean',
            'num_samples': 'first'
        }).reset_index()
        
        summary = summary.sort_values('correlation', ascending=False)
        
        # Create bar plot
        fig, ax = plt.subplots(figsize=(8, 5))
        bars = ax.bar(summary['detector'], summary['correlation'], color='steelblue')
        
        ax.set_xlabel('Detector', fontsize=12)
        ax.set_ylabel('Avg. Normalized Cross-Correlation', fontsize=12)
        ax.set_title(f'Sampling Quality at Contamination = {contamination}', fontsize=14)
        ax.set_ylim([0, 1.0])
        ax.grid(True, axis='y', alpha=0.3)
        
        # Rotate x-axis labels
        plt.xticks(rotation=45, ha='right')
        
        plt.tight_layout()
        
        if output_dir:
            contam_str = f"{contamination:.3f}".replace('.', '_')
            output_path = os.path.join(output_dir, f'sampling_c{contam_str}.png')
            plt.savefig(output_path, dpi=300, bbox_inches='tight')
            print(f"Saved plot: {output_path}")
        else:
            plt.show()
        
        plt.close()


def plot_boxplot_by_contamination(results_df, detector=None, output_path=None):
    """
    Create boxplot of normalized cross-correlation vs contamination threshold.
    
    Args:
        results_df: DataFrame with columns [detector, contamination, correlation, ...]
        detector: Optional specific detector to plot. If None, plots all detectors with separate boxes.
        output_path: Optional path to save the plot
    """
    # Filter by detector if specified (single detector mode)
    if detector:
        plot_data = results_df[results_df['detector'] == detector].copy()
        title = f'Sampling Quality vs Contamination - {detector.upper()}'
        
        # Get unique contamination values and sort them
        contaminations = sorted(plot_data['contamination'].unique())
        
        # Prepare data for boxplot
        boxplot_data = []
        labels = []
        
        for contam in contaminations:
            contam_correlations = plot_data[plot_data['contamination'] == contam]['correlation'].dropna()
            boxplot_data.append(contam_correlations.values)
            labels.append(f'{contam}')
        
        # Create figure
        fig, ax = plt.subplots(figsize=(8, 6))
        
        # Create boxplot without outliers
        bp = ax.boxplot(boxplot_data, 
                        labels=labels,
                        patch_artist=True,
                        widths=0.6,
                        showfliers=False,  # Hide outliers
                        medianprops=dict(color='blue', linewidth=2),
                        boxprops=dict(facecolor='white', edgecolor='black', linewidth=1.5),
                        whiskerprops=dict(color='black', linewidth=1.5),
                        capprops=dict(color='black', linewidth=1.5))
        
        ax.set_xlabel('Contamination', fontsize=14)
        
    else:
        # Multi-detector mode with grouped boxplots
        plot_data = results_df.copy()
        title = 'Sampling Quality vs Contamination - All Detectors'
        
        # Get unique values
        contaminations = sorted(plot_data['contamination'].unique())
        detectors = sorted(plot_data['detector'].unique())
        
        # Define colors for each detector
        colors = plt.cm.tab10(np.linspace(0, 1, len(detectors)))
        
        # Create figure
        fig, ax = plt.subplots(figsize=(12, 6))
        
        # Prepare positions for grouped boxplots
        num_detectors = len(detectors)
        num_contaminations = len(contaminations)
        box_width = 0.8 / num_detectors
        group_spacing = 1.0
        
        # Store box plot objects for legend
        box_objects = []
        
        for i, detector_name in enumerate(detectors):
            detector_data = plot_data[plot_data['detector'] == detector_name]
            boxplot_data = []
            
            for contam in contaminations:
                contam_correlations = detector_data[detector_data['contamination'] == contam]['correlation'].dropna()
                boxplot_data.append(contam_correlations.values)
            
            # Calculate positions for this detector
            positions = [j * group_spacing + i * box_width - (num_detectors - 1) * box_width / 2 
                        for j in range(num_contaminations)]
            
            # Create boxplot for this detector without outliers
            bp = ax.boxplot(boxplot_data,
                           positions=positions,
                           widths=box_width * 0.9,
                           patch_artist=True,
                           showfliers=False,  # Hide outliers
                           medianprops=dict(color='black', linewidth=1.5),
                           boxprops=dict(facecolor=colors[i], edgecolor='black', linewidth=1.2, alpha=0.7),
                           whiskerprops=dict(color='black', linewidth=1.2),
                           capprops=dict(color='black', linewidth=1.2))
            
            # Store first box for legend
            box_objects.append(bp['boxes'][0])
        
        # Set x-axis labels and ticks
        ax.set_xticks([j * group_spacing for j in range(num_contaminations)])
        ax.set_xticklabels([f'{c}' for c in contaminations])
        ax.set_xlabel('Contamination', fontsize=14)
        
        # Add legend
        ax.legend(box_objects, detectors, loc='best', fontsize=10, framealpha=0.9)
    
    # Common styling
    ax.set_ylabel('Normalized Correlation', fontsize=14)
    ax.set_title(title, fontsize=14)
    ax.grid(True, axis='y', alpha=0.3, linestyle='--')
    ax.set_ylim([0.0, 1.05])
    
    # Add horizontal line at y=1.0 for reference
    ax.axhline(y=1.0, color='gray', linestyle='--', linewidth=1, alpha=0.5)
    
    plt.tight_layout()
    
    if output_path:
        plt.savefig(output_path, dpi=300, bbox_inches='tight')
        print(f"Boxplot saved to {output_path}")
    else:
        plt.show()
    
    return fig, ax


def plot_cdf_by_detector(results_df, contamination=None, output_path=None, 
                         include_uniform_baseline=False, uniform_data=None,
                         plot_ccdf=False):
    """
    Create CDF or CCDF plot of normalized cross-correlation for each detector.
    Publication-ready version with clean styling.
    
    Args:
        results_df: DataFrame with columns [detector, contamination, correlation, ...]
        contamination: Optional specific contamination level to plot. If None, uses all data.
        output_path: Optional path to save the plot
        include_uniform_baseline: If True, adds uniform sampling baseline
        uniform_data: DataFrame with uniform sampling correlation data (if available)
        plot_ccdf: If True, plots complementary CDF (1 - CDF) instead of CDF
    """
    # Filter by contamination if specified
    if contamination is not None:
        plot_data = results_df[results_df['contamination'] == contamination].copy()
    else:
        plot_data = results_df.copy()
    
    # Get unique detectors
    detectors = sorted(plot_data['detector'].unique())
    
    # Define colors and line styles for detectors
    # Using distinct colors and line styles for clear differentiation
    detector_styles = {
        'fdsketch': {'color': '#1f77b4', 'linestyle': '-', 'linewidth': 2.5},
        'pca': {'color': '#ff7f0e', 'linestyle': '--', 'linewidth': 2.5},
        'iforest': {'color': '#2ca02c', 'linestyle': '-.', 'linewidth': 2.5},
        'lof': {'color': '#d62728', 'linestyle': ':', 'linewidth': 2.5},
    }
    
    # Default style for any other detector
    default_styles = ['-', '--', '-.', ':']
    default_colors = plt.cm.Set1(np.linspace(0, 1, 9))
    
    # Create figure with half-column width (3.5 inches standard for IEEE, ACM)
    fig, ax = plt.subplots(figsize=(3, 2.))
    
    # Plot uniform baseline first (if requested) - lighter and thinner
    if include_uniform_baseline and uniform_data is not None:
        uniform_corr = uniform_data['correlation'].dropna()
        
        if len(uniform_corr) > 0:
            sorted_data = np.sort(uniform_corr.values)
            cdf_values = np.arange(1, len(sorted_data) + 1) / len(sorted_data)
            
            if plot_ccdf:
                cdf_values = 1 - cdf_values
            
            ax.plot(sorted_data, cdf_values, 
                    label='Uniform', 
                    color='gray',
                    linewidth=1.5, 
                    linestyle='-',
                    alpha=0.5)
    
    # Plot CDF/CCDF for each detector
    for i, detector_name in enumerate(detectors):
        detector_data = plot_data[plot_data['detector'] == detector_name]['correlation'].dropna()
        
        if len(detector_data) == 0:
            print(f"Warning: No data for detector {detector_name}")
            continue
        
        # Sort data for CDF
        sorted_data = np.sort(detector_data.values)
        
        # Compute CDF values (y-axis)
        cdf_values = np.arange(1, len(sorted_data) + 1) / len(sorted_data)
        
        if plot_ccdf:
            cdf_values = 1 - cdf_values
        
        # Get style for this detector
        if detector_name in detector_styles:
            style = detector_styles[detector_name]
        else:
            style = {
                'color': default_colors[i % len(default_colors)],
                'linestyle': default_styles[i % len(default_styles)],
                'linewidth': 2.5
            }
        
        # Plot CDF/CCDF line
        ax.plot(sorted_data, cdf_values, 
                label=detector_name.upper(), 
                **style)
    
    # Styling - publication ready
    ax.set_xlabel('Normalized Correlation', fontsize=10)
    ax.set_ylabel('CCDF' if plot_ccdf else 'CDF', fontsize=10)
    ax.set_xlim([0.0, 1.05])
    ax.set_ylim([0.0, 1.05])
    
    # Clean grid
    ax.grid(True, alpha=0.25, linestyle='--', linewidth=0.5)
    
    # Legend with smaller font
    ax.legend(loc='best', fontsize=8, 
              frameon=False, fancybox=False)
    
    # Despine - remove top and right spines
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    
    # Make remaining spines thinner
    ax.spines['left'].set_linewidth(0.8)
    ax.spines['bottom'].set_linewidth(0.8)
    
    # Adjust tick parameters
    ax.tick_params(axis='both', which='major', labelsize=9, 
                   width=0.8, length=4)
    
    # Add reference line at x=1.0 - subtle
    ax.axvline(x=1.0, color='gray', linestyle='--', linewidth=0.8, alpha=0.4)
    
    plt.tight_layout(pad=0.3)
    
    if output_path:
        plt.savefig(output_path, dpi=300, bbox_inches='tight')
        print(f"{'CCDF' if plot_ccdf else 'CDF'} plot saved to {output_path}")
    else:
        plt.show()
    
    return fig, ax


def plot_cdf_by_contamination(results_df, detector=None, output_path=None, plot_ccdf=False):
    """
    Create CDF or CCDF plot of normalized cross-correlation for different contamination levels.
    
    Args:
        results_df: DataFrame with columns [detector, contamination, correlation, ...]
        detector: Optional specific detector to plot. If None, plots all detectors separately.
        output_path: Optional path to save the plot
        plot_ccdf: If True, plots complementary CDF (1 - CDF) instead of CDF
    """
    # Filter by detector if specified
    if detector:
        plot_data = results_df[results_df['detector'] == detector].copy()
        if plot_ccdf:
            title = f'CCDF of Normalized Correlation - {detector.upper()}'
        else:
            title = f'CDF of Normalized Correlation - {detector.upper()}'
    else:
        plot_data = results_df.copy()
        if plot_ccdf:
            title = 'CCDF of Normalized Correlation - All Detectors'
        else:
            title = 'CDF of Normalized Correlation - All Detectors'
    
    # Get unique contamination levels
    contaminations = sorted(plot_data['contamination'].unique())
    
    # Define colors for each contamination level
    colors = plt.cm.viridis(np.linspace(0, 1, len(contaminations)))
    
    # Create figure
    fig, ax = plt.subplots(figsize=(10, 6))
    
    # Plot CDF/CCDF for each contamination level
    for i, contam in enumerate(contaminations):
        contam_data = plot_data[plot_data['contamination'] == contam]['correlation'].dropna()
        
        if len(contam_data) == 0:
            print(f"Warning: No data for contamination {contam}")
            continue
        
        # Sort data for CDF
        sorted_data = np.sort(contam_data.values)
        
        # Compute CDF values (y-axis)
        cdf_values = np.arange(1, len(sorted_data) + 1) / len(sorted_data)
        
        if plot_ccdf:
            cdf_values = 1 - cdf_values
        
        # Plot CDF/CCDF line
        ax.plot(sorted_data, cdf_values, 
                label=f'c={contam}', 
                color=colors[i], 
                linewidth=2.5, 
                alpha=0.8)
    
    # Styling
    ax.set_xlabel('Normalized Correlation', fontsize=14)
    if plot_ccdf:
        ax.set_ylabel('Complementary Cumulative Probability', fontsize=14)
    else:
        ax.set_ylabel('Cumulative Probability', fontsize=14)
    ax.set_title(title, fontsize=14)
    ax.set_xlim([0.0, 1.05])
    ax.set_ylim([0.0, 1.05])
    ax.grid(True, alpha=0.3, linestyle='--')
    ax.legend(loc='best', fontsize=11, framealpha=0.9)
    
    # Add reference line at x=1.0
    ax.axvline(x=1.0, color='gray', linestyle='--', linewidth=1, alpha=0.5)
    
    plt.tight_layout()
    
    if output_path:
        plt.savefig(output_path, dpi=300, bbox_inches='tight')
        print(f"{'CCDF' if plot_ccdf else 'CDF'} plot saved to {output_path}")
    else:
        plt.show()
    
    return fig, ax


def plot_boxplot_per_detector(results_df, output_dir=None):
    """
    Create separate boxplot for each detector.
    
    Args:
        results_df: DataFrame with comparison results
        output_dir: Optional directory to save plots
    """
    detectors = sorted(results_df['detector'].unique())
    
    for detector in detectors:
        output_path = None
        if output_dir:
            output_path = os.path.join(output_dir, f'boxplot_{detector}.png')
        
        plot_boxplot_by_contamination(results_df, detector=detector, output_path=output_path)
        
        if output_path:
            print(f"Created boxplot for {detector}")
        
        if not output_dir:
            plt.show()
        else:
            plt.close()


def compute_uniform_sampling_baseline(df_test, baseline_interval='30s', value_cols=None):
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description='Compare anomaly detectors on dynamic sampling task.'
    )
    parser.add_argument('--id', type=str, required=True,
                       help='Experiment ID')
    parser.add_argument('--service', '-s', type=str, required=True,
                       help='Service name')
    parser.add_argument('--detectors', '-d', nargs='+',
                       default=['vae', 'knn', 'pca', 'lof', 'iforest', 'ocsvm', 'mcd', 'gmm'],
                       help='List of detectors to compare')
    parser.add_argument('--contamination', '-c', nargs='+', type=float,
                       default=[0.01, 0.05, 0.10],
                       help='List of contamination values to compare')
    parser.add_argument('--baseline-interval', type=str, default='30s',
                       help='Baseline sampling interval (default: 30s)')
    parser.add_argument('--time-slice', type=str, default=None,
                       help='Optional time slice to analyze (e.g., "2023-12-04 10:56:00")')
    parser.add_argument('--output', '-o', type=str, default=None,
                       help='Output directory for results and plots')
    
    args = parser.parse_args()
    
    # Get metrics directory
    BASE_DIR = os.getenv('DATASET_DIR')
    if BASE_DIR is None:
        raise ValueError("DATASET_DIR environment variable is not set.")
    
    RESULTS_DIR = f"{BASE_DIR}/{args.id}/results/"
    if not os.path.exists(RESULTS_DIR):
        print(f"Error: Directory {RESULTS_DIR} does not exist.")
        sys.exit(1)
    
    # Set output directory
    if args.output:
        output_dir = args.output
    else:
        output_dir = f"{BASE_DIR}/{args.id}/sampling_comparison"
    
    os.makedirs(output_dir, exist_ok=True)
    
    print("=" * 70)
    print("Dynamic Sampling Comparison")
    print("=" * 70)
    print(f"Experiment ID: {args.id}")
    print(f"Service:       {args.service}")
    print(f"Detectors:     {args.detectors}")
    print(f"Contamination: {args.contamination}")
    print(f"Output:        {output_dir}")
    print("=" * 70)
    print()
    
    # Run comparison
    results = compare_detectors_sampling(
        RESULTS_DIR,
        args.service,
        args.detectors,
        args.contamination,
        args.baseline_interval,
        args.time_slice
    )
    
    if results is None or len(results) == 0:
        print("No results to plot.")
        sys.exit(1)
    
    # Save detailed results
    results_file = os.path.join(output_dir, f'{args.service}_corr_metrics.csv')
    results.to_csv(results_file, index=False)
    print(f"\nDetailed results saved to {results_file}")
    
    # Create summary statistics
    summary = results.groupby(['detector', 'contamination']).agg({
        'correlation': ['mean', 'std', 'min', 'max'],
        'num_samples': 'first'
    }).reset_index()
    
    summary_file = os.path.join(output_dir, f'{args.service}_corr_summary.csv')
    summary.to_csv(summary_file, index=False)
    print(f"Summary statistics saved to {summary_file}")
    
    # Generate plots
    print("\nGenerating plots...")
    
    # Per-contamination plots
    plot_per_contamination(results, output_dir)

    # Boxplots per detector
    plot_boxplot_by_contamination(results, output_dir)
    
    # CDF plots by detector (with uniform baseline if available)
    uniform_data = None
    try:
        # Compute uniform sampling baseline metrics
        uniform_data = compute_uniform_sampling_baseline(results, args.baseline_interval)
        
        # Save uniform data for reference
        uniform_file = os.path.join(output_dir, 'uniform_baseline_metrics.csv')
        uniform_data.to_csv(uniform_file, index=False)
        print(f"Uniform sampling baseline metrics saved to {uniform_file}")
    except Exception as e:
        print(f"Warning: Could not compute uniform sampling baseline metrics: {e}")
    
    plot_cdf_by_detector(results, output_dir, include_uniform_baseline=True, uniform_data=uniform_data)
    
    print("\n" + "=" * 70)
    print("Comparison complete!")
    print("=" * 70)
