# Adaptive Sampling - Refactored Code Structure

All sampling-related code has been successfully moved to `adaptive-sampling/` folder.

## Final Structure

```
adaptive-sampling/
├── sampling.py                      # ✓ Core sampling utilities
├── compare_sampling.py              # ✓ Comparison & loading functions
├── plot/                            # ✓ Plotting package
│   ├── __init__.py                 # ✓ Package exports
│   ├── plot_bar.py                 # ✓ Bar plots
│   ├── plot_boxplot.py             # ✓ Boxplot visualizations
│   ├── plot_cdf.py                 # ✓ CDF/CCDF plots
│   └── ts_sampling.ipynb           # ✓ Interactive notebook
├── plot_sampling_performance.py     # ⚠️  DEPRECATED (backward compat)
├── README_SAMPLING.md               # ✓ Complete documentation
├── REFACTORING_SUMMARY.md           # ✓ Migration guide
└── EXAMPLES.py                      # ✓ Quick start examples
```

## Quick Start

### Command Line
```bash
cd adaptive-sampling

# Run comparison across detectors
python compare_sampling.py \
    --id online-boutique-redis-v2 \
    --service redis-cart \
    --detectors fdsketch pca \
    --contamination 0.01 0.05 0.10
```

### Python API
```python
import sys
sys.path.insert(0, '/path/to/adaptive-sampling')

from sampling import apply_dynamic_sampling, compute_correlation_metrics
from compare_sampling import load_predictions, compare_detectors_sampling
from plot import plot_boxplot_by_contamination, plot_cdf_by_detector

# Your code here...
```

### Jupyter Notebook
Open `plot/ts_sampling.ipynb` for an interactive walkthrough.

## Documentation
- **README_SAMPLING.md** - Complete API reference and usage guide
- **EXAMPLES.py** - Code examples for common tasks
- **REFACTORING_SUMMARY.md** - Details of refactoring changes

## Migration Notes
- Old `plot_sampling_performance.py` is deprecated but kept for backward compatibility
- All new code should use the modular imports
- Notebook has been updated to use new import structure
