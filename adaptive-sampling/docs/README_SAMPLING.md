# Sampling Performance Analysis - Refactored Structure

This directory contains tools for analyzing and comparing the performance of different anomaly detectors on dynamic sampling tasks.

## Structure

```
adaptive-sampling/
├── sampling.py              # Core sampling utilities and correlation metrics
├── compare_sampling.py      # Main comparison script with load_predictions
├── plot/                    # Plotting functions organized by type
│   ├── __init__.py
│   ├── plot_bar.py         # Bar plots for per-contamination comparison
│   ├── plot_boxplot.py     # Boxplot visualizations
│   ├── plot_cdf.py         # CDF and CCDF plots
│   └── ts_sampling.ipynb   # Interactive notebook for testing
├── plot_sampling_performance.py  # DEPRECATED - kept for backward compatibility
├── README_SAMPLING.md       # This file
├── REFACTORING_SUMMARY.md   # Migration guide
└── EXAMPLES.py              # Quick start examples
```

## Modules

### `sampling.py`
Core utilities for dynamic sampling of time series data:
- `apply_dynamic_sampling()`: Apply dynamic sampling based on anomaly predictions
- `compute_correlation_metrics()`: Compute normalized cross-correlation metrics
- `compute_uniform_sampling_baseline()`: Baseline uniform sampling for comparison

### `compare_sampling.py`
Main comparison script and utilities:
- `load_predictions()`: Load prediction results for detectors
- `compare_detectors_sampling()`: Compare multiple detectors across contamination levels
- Command-line interface for running comparisons

### `plot/` package
Organized plotting functions:
- **`plot_bar.py`**: Bar plots showing average correlation per detector
- **`plot_boxplot.py`**: Boxplots comparing sampling quality vs contamination
- **`plot_cdf.py`**: CDF and CCDF plots for distribution analysis

## Usage

### Command Line

Run a full comparison across detectors and contamination levels:

```bash
python compare_sampling.py \
    --id online-boutique-redis-v2 \
    --service redis-cart \
    --detectors fdsketch pca iforest lof \
    --contamination 0.01 0.05 0.10 0.30 0.50 \
    --baseline-interval 30s \
    --output /path/to/output
```

To generate CDF plots instead of CCDF (default):

```bash
python compare_sampling.py \
    --id online-boutique-redis-v2 \
    --service redis-cart \
    --detectors fdsketch pca iforest lof \
    --contamination 0.01 0.05 0.10 0.30 0.50 \
    --baseline-interval 30s \
    --cdf \
    --output /path/to/output
```

To plot specific metrics only:

```bash
python compare_sampling.py \
    --id online-boutique-redis-v2 \
    --service redis-cart \
    --detectors fdsketch pca iforest lof \
    --contamination 0.01 0.05 0.10 0.30 0.50 \
    --metrics correlation mae \
    --output /path/to/output
```

### Python API

```python
from sampling import apply_dynamic_sampling, compute_correlation_metrics
from compare_sampling import load_predictions, compare_detectors_sampling
from plot import plot_boxplot_by_contamination, plot_cdf_by_detector

# Load predictions for a specific detector
df_pred = load_predictions(RESULTS_DIR, service_name, detector, contamination, k=10)

# Apply dynamic sampling
df_sampled, value_cols = apply_dynamic_sampling(df_pred, uniform_sampling_interval='30s')

# Compute correlation metrics
corr_metrics = compute_correlation_metrics(df_sampled, df_original, value_cols)

# Compare multiple detectors
results = compare_detectors_sampling(
    RESULTS_DIR, 
    service_name, 
    detectors=['fdsketch', 'pca'],
    contaminations=[0.05, 0.10, 0.30]
)

# Create visualizations
plot_boxplot_by_contamination(results, output_path='boxplot.png')
plot_cdf_by_detector(results, contamination=0.5, plot_ccdf=True)
```

### Jupyter Notebook

See `plot/ts_sampling.ipynb` for an interactive walkthrough of:
1. Loading and visualizing predictions
2. Applying dynamic sampling
3. Computing correlation metrics
4. Creating comparison visualizations

## Key Functions

### Sampling

- **`apply_dynamic_sampling(df_test, uniform_sampling_interval, interpolation_method)`**
  - Applies bias sampling (on anomalies) + uniform sampling
  - Supports multiple interpolation methods: linear, cubic, ffill, etc.
  - Returns sampled DataFrame and value column names

- **`compute_correlation_metrics(df_sampled, df_original, value_cols, time_slice)`**
  - Computes normalized cross-correlation, MAE, and RMSE between sampled and original signals
  - Returns per-metric scores for correlation, MAE (Mean Absolute Error), and RMSE (Root Mean Squared Error)

### Visualization

- **`plot_boxplot_by_contamination(results_df, detector, output_path)`**
  - Single or multi-detector boxplot comparison
  - Shows correlation distribution across contamination levels

- **`plot_cdf_by_detector(results_df, contamination, output_path, plot_ccdf, metric)`**
  - Publication-ready CDF/CCDF plots
  - Supports 'correlation', 'mae', and 'rmse' metrics
  - Optionally includes uniform baseline
  - Customizable styling for different detectors
  - `plot_ccdf=True` (default) for CCDF, `plot_ccdf=False` for CDF

- **`plot_per_contamination(results_df, output_dir)`**
  - Bar plots for each contamination level
  - Shows average correlation per detector

## Output Files

When running `compare_sampling.py`, the following files are generated:

- `{service}_corr_metrics.csv`: Detailed per-metric results (correlation, MAE, RMSE)
- `{service}_corr_summary.csv`: Aggregated summary statistics
- `uniform_baseline_metrics.csv`: Baseline uniform sampling metrics
- `sampling_c{contamination}.png`: Bar plots per contamination level
- `ccdf_{metric}_by_detector.png`: CCDF plots for each metric (correlation, MAE, RMSE)
- `cdf_{metric}_by_detector.png`: CDF plots for each metric (if --cdf flag is used)
- Various boxplot visualizations

## Dependencies

- pandas
- numpy
- scipy
- matplotlib

## Migration from Old Code

The original `plot_sampling_performance.py` has been refactored into:

- **Sampling logic** → `sampling.py`
- **Loading & comparison** → `compare_sampling.py`
- **Plotting** → `plot/` package (organized by plot type)

All functionality is preserved with the same API, just better organized.
