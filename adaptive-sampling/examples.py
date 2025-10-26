#!/usr/bin/env python3
"""
Quick Start Guide for Sampling Performance Analysis

This script demonstrates basic usage of the refactored sampling modules.
"""

# ============================================================================
# Example 1: Load predictions and apply sampling
# ============================================================================

from sampling import (
    apply_sampling_strategy,
    reconstruct_signal,
    apply_dynamic_sampling,
    compute_correlation_metrics
)
from compare_sampling import load_predictions
import pandas as pd

# Configuration
RESULTS_DIR = "/path/to/results"
SERVICE_NAME = "redis-cart"
DETECTOR = "fdsketch"
CONTAMINATION = 0.05

# Load predictions
df_pred = load_predictions(RESULTS_DIR, SERVICE_NAME, DETECTOR, CONTAMINATION, k=10)

# Load original test data
TEST_FILE = f"{RESULTS_DIR}/../metrics/{SERVICE_NAME}/data_test.csv"
df_test = pd.read_csv(TEST_FILE, index_col='timestamp', parse_dates=['timestamp'])

# Join predictions with original data
df_with_pred = df_pred[['predicted']].join(df_test)

# Apply dynamic sampling
df_sampled, value_cols = apply_dynamic_sampling(
    df_with_pred, 
    uniform_sampling_interval='30s',
    interpolation_method='linear'
)

# Compute correlation metrics
corr_metrics = compute_correlation_metrics(df_sampled, df_test, value_cols)
print(f"Average correlation: {corr_metrics['correlation'].mean():.4f}")

# ============================================================================
# Example 2: Compare multiple detectors
# ============================================================================

from compare_sampling import compare_detectors_sampling

# Run comparison
results = compare_detectors_sampling(
    RESULTS_DIR=RESULTS_DIR,
    service_name=SERVICE_NAME,
    detectors=['fdsketch', 'pca', 'iforest'],
    contaminations=[0.01, 0.05, 0.10, 0.30],
    baseline_interval='30s',
    k=10  # Additional kwarg passed to load_predictions
)

# Save results
results.to_csv('comparison_results.csv', index=False)

# ============================================================================
# Example 3: Create visualizations
# ============================================================================

from plot import (
    plot_boxplot_by_contamination,
    plot_cdf_by_detector,
    plot_per_contamination
)
from sampling import uniform_sampling

# Boxplot: all detectors across contaminations
plot_boxplot_by_contamination(results, output_path='boxplot_all.png')

# Boxplot: single detector
plot_boxplot_by_contamination(
    results, 
    detector='fdsketch', 
    output_path='boxplot_fdsketch.png'
)

# CDF plot with uniform baseline
uniform_baseline = uniform_sampling(df_test, baseline_interval='30s')
plot_cdf_by_detector(
    results,
    contamination=0.05,
    include_uniform_baseline=True,
    uniform_data=uniform_baseline,
    plot_ccdf=True,
    output_path='ccdf_comparison.png'
)

# Bar plots per contamination level
plot_per_contamination(results, output_dir='./plots/')

# ============================================================================
# Example 4: Programmatic analysis
# ============================================================================

import pandas as pd

# Analyze results
summary = results.groupby(['detector', 'contamination']).agg({
    'correlation': ['mean', 'std', 'min', 'max'],
    'num_samples': 'first'
})

print(summary)

# Find best detector per contamination level
best_per_contam = results.groupby('contamination').apply(
    lambda x: x.loc[x['correlation'].idxmax(), 'detector']
)
print("\nBest detector per contamination level:")
print(best_per_contam)

# ============================================================================
# Example 5: Custom visualization
# ============================================================================

import matplotlib.pyplot as plt

# Create custom plot
fig, ax = plt.subplots(figsize=(10, 6))

for detector in results['detector'].unique():
    detector_data = results[results['detector'] == detector]
    summary = detector_data.groupby('contamination')['correlation'].mean()
    ax.plot(summary.index, summary.values, marker='o', label=detector.upper())

ax.set_xlabel('Contamination', fontsize=12)
ax.set_ylabel('Avg. Normalized Correlation', fontsize=12)
ax.set_title('Sampling Quality vs Contamination', fontsize=14)
ax.legend()
ax.grid(True, alpha=0.3)
plt.savefig('custom_plot.png', dpi=300, bbox_inches='tight')
plt.show()

# ============================================================================
# For more examples, see ts_sampling.ipynb
# For complete documentation, see README_SAMPLING.md
# ============================================================================
