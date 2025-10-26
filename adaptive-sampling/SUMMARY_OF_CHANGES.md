# Summary of Changes: CDF/CCDF Enhancement for Sampling Analysis

## What Was Modified

I've successfully enhanced your sampling analysis framework with the following changes:

### 1. **Added MAE and RMSE Metrics** (`sampling.py`)
   - Modified `compute_correlation_metrics()` to compute Mean Absolute Error (MAE) and Root Mean Squared Error (RMSE) in addition to correlation
   - Returns DataFrame with columns: `correlation`, `mae`, `rmse`, `metric`, `num_samples`

### 2. **Enhanced CDF/CCDF Plotting** (`plot/plot_cdf.py`)
   
   **Both `plot_cdf_by_detector()` and `plot_cdf_by_contamination()` now support:**
   
   - **`plot_ccdf` parameter** (default=True):
     - `True`: Plots CCDF (complementary CDF, shows tail distribution)
     - `False`: Plots CDF (cumulative distribution)
   
   - **`metric` parameter** (default='correlation'):
     - `'correlation'`: Plot normalized cross-correlation
     - `'mae'`: Plot Mean Absolute Error
     - `'rmse'`: Plot Root Mean Squared Error
   
   - **Smart file naming**: Automatically generates filenames like:
     - `ccdf_correlation_by_detector.png`
     - `cdf_mae_by_detector.png`
     - `ccdf_rmse_by_detector.png`
   
   - **Metric-specific formatting**:
     - Proper x-axis labels for each metric type
     - Correct scaling (correlation is 0-1, MAE/RMSE start at 0)
     - Reference lines only for correlation

### 3. **Command-Line Interface** (`compare_sampling.py`)
   
   **New flags:**
   - `--cdf`: Use CDF instead of CCDF (default is CCDF)
   - `--metrics M1 M2 ...`: Specify which metrics to plot (default: all three)
   
   **Examples:**
   ```bash
   # Default: Generate CCDF for all metrics
   python compare_sampling.py --id EXP --service SVC --detectors D1 D2
   
   # Generate CDF instead
   python compare_sampling.py --id EXP --service SVC --detectors D1 D2 --cdf
   
   # Plot specific metrics only
   python compare_sampling.py --id EXP --service SVC --detectors D1 D2 --metrics correlation mae
   ```

### 4. **Documentation Updates**
   - Updated `docs/README_SAMPLING.md` with new usage examples
   - Created `CHANGELOG_CDF.md` with detailed change documentation
   - Created `examples_cdf.py` with comprehensive usage examples

## Output Files Generated

When you run `compare_sampling.py`, it now generates:

**Data files:**
- `{service}_corr_metrics.csv` - Now includes correlation, MAE, and RMSE
- `{service}_corr_summary.csv` - Summary statistics
- `uniform_baseline_metrics.csv` - Baseline metrics with all three measures

**Plot files (by default, CCDF):**
- `ccdf_correlation_by_detector.png`
- `ccdf_mae_by_detector.png`
- `ccdf_rmse_by_detector.png`

**Plot files (with --cdf flag):**
- `cdf_correlation_by_detector.png`
- `cdf_mae_by_detector.png`
- `cdf_rmse_by_detector.png`

## How to Use

### Python API

```python
from plot import plot_cdf_by_detector
from sampling import compute_correlation_metrics

# Compute metrics (now includes MAE and RMSE)
metrics = compute_correlation_metrics(df_sampled, df_original, value_cols)
# Returns: correlation, mae, rmse for each metric

# Plot CCDF for correlation
plot_cdf_by_detector(results, output_path='./plots/', 
                     plot_ccdf=True, metric='correlation')

# Plot CDF for MAE
plot_cdf_by_detector(results, output_path='./plots/', 
                     plot_ccdf=False, metric='mae')

# Plot CCDF for RMSE with baseline
plot_cdf_by_detector(results, output_path='./plots/', 
                     plot_ccdf=True, metric='rmse',
                     include_uniform_baseline=True, uniform_data=baseline)
```

### Command Line

```bash
# Generate CCDF plots for all metrics (default)
python compare_sampling.py \
    --id online-boutique-redis-v2 \
    --service redis-cart \
    --detectors fdsketch pca iforest lof \
    --contamination 0.05 0.10 0.30

# Generate CDF plots
python compare_sampling.py \
    --id online-boutique-redis-v2 \
    --service redis-cart \
    --detectors fdsketch pca \
    --contamination 0.05 \
    --cdf

# Generate plots for specific metrics
python compare_sampling.py \
    --id online-boutique-redis-v2 \
    --service redis-cart \
    --detectors fdsketch \
    --contamination 0.05 \
    --metrics correlation rmse
```

## Interpretation Guide

### CCDF vs CDF

**CCDF (default):**
- Shows tail behavior
- Answers: "What fraction of metrics have quality ≥ x?"
- Better for comparing detector performance
- Curve closer to top-left is better for correlation
- Curve closer to bottom-left is better for MAE/RMSE

**CDF:**
- Shows cumulative distribution
- Answers: "What fraction of metrics have quality ≤ x?"
- Better for percentile analysis
- Curve closer to top-right is better for correlation
- Curve closer to top-left is better for MAE/RMSE

### Metrics

**Correlation** (higher is better, range 0-1):
- Measures similarity between original and reconstructed signals
- Use for understanding signal preservation

**MAE** (lower is better, range 0-∞):
- Average absolute difference
- More robust to outliers
- Use for understanding average reconstruction error

**RMSE** (lower is better, range 0-∞):
- Penalizes large errors more than MAE
- Use for understanding worst-case reconstruction errors

## Backward Compatibility

✅ **All changes are backward compatible**
- Existing code continues to work
- Default behavior is CCDF (changed from previous CDF default for better detector comparison)
- All previous function signatures still work

## Files Modified

1. `/home/cornaca/uview/adaptive-sampling/sampling.py`
2. `/home/cornaca/uview/adaptive-sampling/compare_sampling.py`
3. `/home/cornaca/uview/adaptive-sampling/plot/plot_cdf.py`
4. `/home/cornaca/uview/adaptive-sampling/docs/README_SAMPLING.md`

## Files Created

1. `/home/cornaca/uview/adaptive-sampling/CHANGELOG_CDF.md` - Detailed changelog
2. `/home/cornaca/uview/adaptive-sampling/examples_cdf.py` - Usage examples
3. `/home/cornaca/uview/adaptive-sampling/test_enhancements.py` - Basic tests

## Next Steps

To use the new functionality:

1. Run your existing comparison scripts - they will now automatically compute and save MAE and RMSE
2. Use the `--cdf` flag if you prefer CDF over CCDF
3. Use the `--metrics` flag to control which plots are generated
4. Check the generated plots to understand reconstruction quality from multiple perspectives

Enjoy the enhanced analysis capabilities! 🎉
