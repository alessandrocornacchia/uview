#!/usr/bin/env python3
"""
Example usage of CDF/CCDF plotting for MAE, RMSE, and Correlation metrics.

This script demonstrates how to use the enhanced plotting functions to create
CDF and CCDF plots for different quality metrics.
"""

import os
import pandas as pd
from plot import plot_cdf_by_detector, plot_cdf_by_contamination


def example_plot_all_metrics():
    """
    Example: Plot CDF/CCDF for correlation, MAE, and RMSE.
    
    This example shows how to generate both CDF and CCDF plots for all
    three quality metrics: correlation, MAE, and RMSE.
    """
    # Load example results (replace with your actual data)
    # results_df should have columns: detector, contamination, correlation, mae, rmse, metric, num_samples
    
    # Example dummy data structure (replace with actual data loading)
    # results = pd.read_csv('path/to/corr_metrics.csv')
    
    print("Example: Plotting CDF/CCDF for all metrics")
    print("=" * 60)
    
    # For each metric, plot both CCDF and CDF
    metrics = ['correlation', 'mae', 'rmse']
    
    for metric in metrics:
        print(f"\nProcessing metric: {metric}")
        
        # Plot CCDF (default, shows tail distribution)
        print(f"  Creating CCDF plot for {metric}...")
        # plot_cdf_by_detector(
        #     results,
        #     output_path=f'./plots/ccdf_{metric}.png',
        #     plot_ccdf=True,
        #     metric=metric
        # )
        
        # Plot CDF (cumulative distribution)
        print(f"  Creating CDF plot for {metric}...")
        # plot_cdf_by_detector(
        #     results,
        #     output_path=f'./plots/cdf_{metric}.png',
        #     plot_ccdf=False,
        #     metric=metric
        # )


def example_with_baseline():
    """
    Example: Plot with uniform sampling baseline.
    
    Shows how to include a uniform sampling baseline for comparison.
    """
    print("\nExample: Including uniform baseline")
    print("=" * 60)
    
    # Load results and uniform baseline
    # results = pd.read_csv('path/to/corr_metrics.csv')
    # uniform_data = pd.read_csv('path/to/uniform_baseline_metrics.csv')
    
    # Plot CCDF with baseline comparison
    print("Creating CCDF with baseline for correlation...")
    # plot_cdf_by_detector(
    #     results,
    #     output_path='./plots/ccdf_correlation_with_baseline.png',
    #     include_uniform_baseline=True,
    #     uniform_data=uniform_data,
    #     plot_ccdf=True,
    #     metric='correlation'
    # )
    
    # Plot CCDF with baseline for MAE
    print("Creating CCDF with baseline for MAE...")
    # plot_cdf_by_detector(
    #     results,
    #     output_path='./plots/ccdf_mae_with_baseline.png',
    #     include_uniform_baseline=True,
    #     uniform_data=uniform_data,
    #     plot_ccdf=True,
    #     metric='mae'
    # )


def example_by_contamination():
    """
    Example: Plot CDF/CCDF by contamination level.
    
    Shows how to visualize the effect of contamination on quality metrics.
    """
    print("\nExample: Plotting by contamination level")
    print("=" * 60)
    
    # Load results
    # results = pd.read_csv('path/to/corr_metrics.csv')
    
    # Plot CCDF by contamination for a specific detector
    print("Creating CCDF by contamination for fdsketch detector...")
    # plot_cdf_by_contamination(
    #     results,
    #     detector='fdsketch',
    #     output_path='./plots/ccdf_fdsketch_by_contamination.png',
    #     plot_ccdf=True,
    #     metric='correlation'
    # )
    
    # Plot CDF for MAE across all detectors
    print("Creating CDF for MAE across all detectors...")
    # plot_cdf_by_contamination(
    #     results,
    #     output_path='./plots/cdf_mae_all_detectors.png',
    #     plot_ccdf=False,
    #     metric='mae'
    # )


def example_command_line_usage():
    """
    Example: Command-line usage patterns.
    
    Shows common command-line patterns for generating plots.
    """
    print("\nExample: Command-line usage")
    print("=" * 60)
    
    print("""
# Generate CCDF plots for all metrics (default):
python compare_sampling.py \\
    --id online-boutique-redis-v2 \\
    --service redis-cart \\
    --detectors fdsketch pca iforest lof \\
    --contamination 0.01 0.05 0.10 0.30 0.50 \\
    --output ./results

# Generate CDF plots instead of CCDF:
python compare_sampling.py \\
    --id online-boutique-redis-v2 \\
    --service redis-cart \\
    --detectors fdsketch pca iforest lof \\
    --contamination 0.01 0.05 0.10 0.30 0.50 \\
    --cdf \\
    --output ./results

# Generate plots for specific metrics only:
python compare_sampling.py \\
    --id online-boutique-redis-v2 \\
    --service redis-cart \\
    --detectors fdsketch pca \\
    --contamination 0.05 0.10 \\
    --metrics correlation mae \\
    --output ./results

# Generate CDF for RMSE only:
python compare_sampling.py \\
    --id online-boutique-redis-v2 \\
    --service redis-cart \\
    --detectors fdsketch \\
    --contamination 0.05 \\
    --cdf \\
    --metrics rmse \\
    --output ./results
    """)


def print_usage_summary():
    """Print a summary of available options."""
    print("\n" + "=" * 60)
    print("USAGE SUMMARY")
    print("=" * 60)
    print("""
Key Parameters:
--------------
plot_ccdf : bool
    - True (default): Plot CCDF (complementary CDF, tail distribution)
    - False: Plot CDF (cumulative distribution)

metric : str
    - 'correlation': Normalized cross-correlation (higher is better)
    - 'mae': Mean Absolute Error (lower is better)
    - 'rmse': Root Mean Squared Error (lower is better)

When to use CCDF vs CDF:
-----------------------
- CCDF (default): Shows tail behavior, useful for understanding worst-case
  performance and identifying outliers. Answers: "What fraction of metrics
  have quality >= x?"

- CDF: Shows cumulative distribution, useful for understanding overall
  distribution. Answers: "What fraction of metrics have quality <= x?"

Interpretation:
--------------
Correlation (higher is better):
  - CCDF: Curve closer to top-left is better (more metrics with high correlation)
  - CDF: Curve closer to top-right is better

MAE/RMSE (lower is better):
  - CCDF: Curve closer to bottom-left is better (fewer metrics with high error)
  - CDF: Curve closer to top-left is better (more metrics with low error)

Command-line flags:
------------------
--cdf         : Use CDF instead of CCDF
--metrics M1 M2 : Specify which metrics to plot (default: all three)
    """)


if __name__ == "__main__":
    print("CDF/CCDF Plotting Examples")
    print("=" * 60)
    print("\nThis script demonstrates the new plotting capabilities.\n")
    
    # Run examples
    example_plot_all_metrics()
    example_with_baseline()
    example_by_contamination()
    example_command_line_usage()
    print_usage_summary()
    
    print("\n" + "=" * 60)
    print("Examples complete!")
    print("=" * 60)
    print("\nNote: Uncomment the plot function calls in this script to")
    print("generate actual plots with your data.")
