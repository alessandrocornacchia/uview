# CDF/CCDF Plotting Enhancement - Changelog

## Overview

Enhanced the sampling analysis framework to support flexible CDF/CCDF plotting and multiple quality metrics (correlation, MAE, RMSE).

## Changes Made

### 1. Enhanced `sampling.py`

**Function:** `compute_correlation_metrics()`

- **Added:** MAE (Mean Absolute Error) and RMSE (Root Mean Squared Error) computation
- **Returns:** DataFrame with columns: `correlation`, `mae`, `rmse`, `metric`, `num_samples`
- **Benefit:** Provides multiple perspectives on reconstruction quality

**Before:**
```python
ret = pd.DataFrame({
    'correlation': ratios,
    'metric': cols,
})
```

**After:**
```python
ret = pd.DataFrame({
    'correlation': ratios,
    'mae': maes,
    'rmse': rmses,
    'metric': cols,
})
```

### 2. Enhanced `plot/plot_cdf.py`

#### Function: `plot_cdf_by_detector()`

**New Parameters:**
- `plot_ccdf` (bool, default=True): Switch between CCDF and CDF
- `metric` (str, default='correlation'): Choose metric to plot ('correlation', 'mae', 'rmse')

**New Features:**
- Automatic filename generation based on metric and CDF type
- Metric-specific x-axis labels
- Proper scaling for different metric ranges
- Directory support for `output_path`

**Usage Examples:**
```python
# Plot CCDF of correlation (default)
plot_cdf_by_detector(results, output_path='./plots/', plot_ccdf=True, metric='correlation')

# Plot CDF of MAE
plot_cdf_by_detector(results, output_path='./plots/', plot_ccdf=False, metric='mae')

# Plot CCDF of RMSE with baseline
plot_cdf_by_detector(results, output_path='./plots/', plot_ccdf=True, metric='rmse',
                     include_uniform_baseline=True, uniform_data=baseline)
```

#### Function: `plot_cdf_by_contamination()`

**Same enhancements** as `plot_cdf_by_detector()`:
- `plot_ccdf` parameter
- `metric` parameter
- Metric-specific labels and scaling

### 3. Enhanced `compare_sampling.py`

**New Command-line Arguments:**
- `--cdf`: Plot CDF instead of CCDF (default: CCDF)
- `--metrics M1 M2 ...`: Specify which metrics to plot (default: all three)

**New Features:**
- Automatically generates plots for specified metrics
- Creates both CCDF and CDF when appropriate
- Consistent naming for output files

**Command-line Usage:**
```bash
# Default: Generate CCDF for all metrics
python compare_sampling.py --id EXP --service SVC --detectors D1 D2

# Generate CDF instead of CCDF
python compare_sampling.py --id EXP --service SVC --detectors D1 D2 --cdf

# Generate plots for specific metrics only
python compare_sampling.py --id EXP --service SVC --detectors D1 D2 --metrics correlation mae

# Combine flags
python compare_sampling.py --id EXP --service SVC --detectors D1 D2 --cdf --metrics rmse
```

### 4. Updated Documentation

**File:** `docs/README_SAMPLING.md`

- Updated usage examples with new flags
- Documented new metrics
- Explained output file naming conventions
- Added examples for different use cases

### 5. New Example File

**File:** `examples_cdf.py`

Comprehensive examples demonstrating:
- Plotting all metrics
- Including baseline comparisons
- Plotting by contamination level
- Command-line usage patterns
- Interpretation guidelines

## Output Files

The enhanced framework generates the following files:

### Data Files
- `{service}_corr_metrics.csv`: Detailed results with correlation, MAE, RMSE
- `{service}_corr_summary.csv`: Summary statistics
- `uniform_baseline_metrics.csv`: Baseline metrics

### Plot Files
- `ccdf_correlation_by_detector.png`: CCDF of correlation scores
- `ccdf_mae_by_detector.png`: CCDF of MAE values
- `ccdf_rmse_by_detector.png`: CCDF of RMSE values
- `cdf_correlation_by_detector.png`: CDF of correlation scores (if --cdf)
- `cdf_mae_by_detector.png`: CDF of MAE values (if --cdf)
- `cdf_rmse_by_detector.png`: CDF of RMSE values (if --cdf)

## Interpretation Guide

### CCDF vs CDF

**CCDF (Complementary CDF):**
- Shows tail distribution
- Answers: "What fraction of metrics have quality **≥** x?"
- Useful for understanding worst-case performance
- Default choice for comparing detectors

**CDF (Cumulative Distribution):**
- Shows cumulative distribution
- Answers: "What fraction of metrics have quality **≤** x?"
- Useful for understanding overall distribution
- Good for percentile analysis

### Metric Interpretation

**Correlation (higher is better):**
- Range: [0, 1] (normalized)
- CCDF: Curve closer to top-left is better
- CDF: Curve closer to top-right is better
- Measures similarity between original and reconstructed signals

**MAE (lower is better):**
- Range: [0, ∞)
- CCDF: Curve closer to bottom-left is better
- CDF: Curve closer to top-left is better
- Average absolute difference between signals

**RMSE (lower is better):**
- Range: [0, ∞)
- CCDF: Curve closer to bottom-left is better
- CDF: Curve closer to top-left is better
- Penalizes large errors more than MAE

## Migration Notes

### Breaking Changes
None. All changes are backward compatible.

### Default Behavior Changes
- `plot_ccdf` default is now `True` (was `False`)
  - Rationale: CCDF is more intuitive for comparing detectors
  - Migration: Use `--cdf` flag to get old behavior

### Deprecated Functions
None.

## Testing

To test the new functionality:

```bash
# Test with small dataset
python compare_sampling.py \
    --id online-boutique-redis-v2 \
    --service redis-cart \
    --detectors fdsketch \
    --contamination 0.05 \
    --metrics correlation mae rmse \
    --output ./test_output

# Verify output files
ls ./test_output/
# Should see: ccdf_correlation_by_detector.png, ccdf_mae_by_detector.png, ccdf_rmse_by_detector.png

# Test CDF mode
python compare_sampling.py \
    --id online-boutique-redis-v2 \
    --service redis-cart \
    --detectors fdsketch \
    --contamination 0.05 \
    --cdf \
    --output ./test_output_cdf

# Verify CDF files
ls ./test_output_cdf/
# Should see: cdf_correlation_by_detector.png, cdf_mae_by_detector.png, cdf_rmse_by_detector.png
```

## Future Enhancements

Potential improvements for future versions:

1. **Additional Metrics:**
   - R² (coefficient of determination)
   - MAPE (Mean Absolute Percentage Error)
   - SMAPE (Symmetric MAPE)

2. **Interactive Plots:**
   - Plotly-based interactive visualizations
   - Hover tooltips with detector details
   - Zoom and pan capabilities

3. **Statistical Tests:**
   - Automated significance testing between detectors
   - Confidence intervals on CDFs
   - Effect size calculations

4. **Performance:**
   - Parallel processing for multiple metrics
   - Caching of intermediate results
   - Progress bars for long-running comparisons

## Contributors

- Initial implementation: Enhanced sampling analysis framework
- Date: 2025-10-22
