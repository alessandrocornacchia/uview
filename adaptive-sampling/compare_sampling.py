#!/usr/bin/env python3
"""
Compare Anomaly Detectors on Dynamic Sampling Task

This script evaluates how different anomaly detectors perform on adaptive
metric sampling by computing normalized cross-correlation between sampled
and original signals.

Usage:
    python compare_sampling.py --id EXPERIMENT_ID --service SERVICE_NAME \
        --detectors DETECTOR1 DETECTOR2 ... \
        --contamination C1 C2 ...
"""

import os
import sys
import argparse
import pandas as pd

from sampling import (
    apply_sampling_strategy,
    reconstruct_signal,
    apply_dynamic_sampling,
    compute_correlation_metrics,
    uniform_sampling
)
from plot import (
    plot_per_contamination,
    plot_boxplot_by_contamination,
    plot_cdf_by_detector
)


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


def compare_detectors_sampling(RESULTS_DIR, service_name, detectors, contaminations, 
                               baseline_interval='30s', time_slice=None, **kwargs):
    """
    Compare sampling performance across detectors and contamination levels.
    
    Args:
        RESULTS_DIR: Directory containing prediction results
        service_name: Name of the service to analyze
        detectors: List of detector names to compare
        contaminations: List of contamination values to test
        baseline_interval: Sampling interval for uniform baseline
        time_slice: Optional time slice to analyze
        **kwargs: Additional arguments passed to load_predictions (e.g., k=10)
    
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
            df_pred = load_predictions(RESULTS_DIR, service_name, detector, contamination, **kwargs)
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
    parser.add_argument('--cdf', action='store_true',
                       help='Plot CDF instead of CCDF (default: CCDF)')
    parser.add_argument('--metrics', '-m', nargs='+', 
                       default=['correlation', 'mae', 'rmse'],
                       help='Metrics to plot (default: correlation mae rmse)')
    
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
        # Load original test data
        test_file = os.path.join(RESULTS_DIR, '..', 'metrics', args.service, 'data_test.csv')
        df_test = pd.read_csv(test_file, index_col='timestamp', parse_dates=['timestamp'])
        
        # Compute uniform sampling baseline metrics
        uniform_data = uniform_sampling(df_test, args.baseline_interval)
        
        # Save uniform data for reference
        uniform_file = os.path.join(output_dir, 'uniform_baseline_metrics.csv')
        uniform_data.to_csv(uniform_file, index=False)
        print(f"Uniform sampling baseline metrics saved to {uniform_file}")
    except Exception as e:
        print(f"Warning: Could not compute uniform sampling baseline metrics: {e}")
    
    # Generate CDF/CCDF plots for correlation, MAE, and RMSE
    plot_ccdf = not args.cdf  # Default is CCDF unless --cdf is specified
    
    for metric in args.metrics:
        if metric not in results.columns:
            print(f"Warning: Metric '{metric}' not found in results. Skipping CDF plots for {metric}.")
            continue
        
        print(f"Generating {'CDF' if args.cdf else 'CCDF'} plots for {metric}...")
        plot_cdf_by_detector(
            results, 
            output_path=output_dir, 
            include_uniform_baseline=True, 
            uniform_data=uniform_data,
            plot_ccdf=plot_ccdf,
            metric=metric
        )
    
    print("\n" + "=" * 70)
    print("Comparison complete!")
    print("=" * 70)
