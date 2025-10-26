# Adaptive Sampling Notebooks

This directory contains Jupyter notebooks demonstrating various adaptive sampling techniques for time series monitoring.

## Available Notebooks

### 📊 `sifter_sampling.ipynb` ⭐ NEW

**SifterSampler: Adaptive Metric Sampling**

Comprehensive guide to using the SifterSampler for adaptive time series sampling based on anomaly scores.

**Contents:**
- Introduction to SifterSampler methodology
- Setup and configuration
- Data loading with anomaly scores
- Applying adaptive sampling strategy
- Signal reconstruction with interpolation
- Detailed visualizations:
  - Time series with sampling probability heatmap
  - Anomaly scores vs sampling probabilities
  - Alpha parameter comparison
  - Probability distribution analysis
- Quality assessment via correlation metrics
- Parameter tuning guidelines

**Key Features:**
- Adapts sampling based on relative anomaly scores
- Budget-aware with configurable base rate (α)
- Sliding window for drift adaptation
- Stochastic sampling with computed probabilities

**When to use:**
- Budget-constrained monitoring scenarios
- Time series with varying anomaly densities
- Need adaptive focus on interesting patterns
- Streaming scenarios with bounded sampling rate

---

### 📈 `ts_sampling.ipynb`

**Dynamic Sampling Comparison Testing**

Step-by-step testing of dynamic sampling comparison functionality across multiple detectors.

**Contents:**
- Library imports and setup
- Configuration and path setup
- Loading predictions for detectors
- Applying dynamic sampling strategies
- Signal reconstruction with interpolation
- Correlation metrics computation
- Full detector comparison across contamination levels
- Boxplot and CDF visualizations

**Key Features:**
- Compare multiple anomaly detectors
- Test different contamination levels
- Uniform baseline sampling comparison
- Various interpolation methods (linear, cubic, ffill, etc.)

**When to use:**
- Comparing detector performance on sampling task
- Evaluating different sampling strategies
- Testing contamination parameter sensitivity
- Benchmarking against uniform sampling baseline

---

## Getting Started

### Prerequisites

```bash
# Ensure you're in the uview environment
conda activate uview

# Navigate to notebooks directory
cd /home/cornaca/uview/adaptive-sampling/notebooks
```

### Running Notebooks

```bash
# Start Jupyter
jupyter notebook

# Or use VS Code with Jupyter extension
code sifter_sampling.ipynb
```

### Configuration

Each notebook uses relative paths from the `adaptive-sampling` directory:

```python
# Notebooks expect this structure:
adaptive-sampling/
├── notebooks/           # This directory
├── artifacts/          # Experiment results
│   └── {experiment_id}/
│       ├── metrics/    # Test datasets
│       └── results/    # Predictions with scores
├── sampling.py         # Core sampling functions
├── compare_sampling.py # Comparison utilities
└── plot/              # Plotting functions
```

## Notebook Structure

All notebooks follow a consistent structure:

1. **Introduction** - Overview and methodology
2. **Setup** - Imports and configuration
3. **Data Loading** - Load test data and predictions
4. **Core Analysis** - Main sampling and reconstruction
5. **Visualization** - Plots and charts
6. **Quality Assessment** - Metrics and evaluation
7. **Parameter Exploration** - Sensitivity analysis
8. **Summary** - Key findings and recommendations

## Adding New Notebooks

When creating new notebooks:

1. Place them in this directory
2. Use relative paths via `Path().resolve().parent`
3. Follow the consistent structure above
4. Update this README with a description
5. Include markdown cells explaining methodology
6. Add configuration section at the top
7. Include summary and recommendations at the end

## Related Documentation

- `../README_SAMPLING.md` - Overview of sampling module
- `../docs/START_HERE.md` - Getting started guide
- `../docs/REFACTORING_SUMMARY.md` - Code organization

## Tips

- **Restart kernel** if imports fail after code changes
- **Run cells sequentially** for proper variable initialization
- **Adjust parameters** in configuration cell for experiments
- **Export plots** using `plt.savefig()` if needed
- **Save results** to CSV for further analysis

## Common Issues

**Import errors:**
```python
# Solution: Add parent directory to path
import sys
from pathlib import Path
sys.path.insert(0, str(Path().resolve().parent))
```

**Missing data:**
- Check `EXPERIMENT_ID` matches your artifacts directory
- Verify `RESULTS_DIR` contains prediction files with scores
- Ensure `METRICS_DIR` has test datasets

**Plot not showing:**
- Add `plt.show()` at the end of plotting code
- Check matplotlib backend: `%matplotlib inline`

## Support

For questions or issues:
1. Check the main README in `adaptive-sampling/`
2. Review documentation in `docs/`
3. Examine example scripts in parent directory
