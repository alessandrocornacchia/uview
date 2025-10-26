# RCAEval Dataset Processing Pipeline

This document describes the pipeline for processing RCAEval datasets with uview's anomaly detection and adaptive sampling mechanisms.

## Overview

The pipeline converts RCAEval datasets to uview format, applies anomaly detection, performs adaptive sampling, and reconstructs time series for downstream root cause analysis tasks.

**Pipeline Steps:**
1. **Dataset Conversion**: RCAEval → uview format
2. **Anomaly Detection**: Apply detectors (PCA, FDSketch, etc.)
3. **Adaptive Sampling**: Apply bias-based sampling (e.g., SifterSampler)
4. **Reconstruction**: Interpolate sampled data back to original resolution
5. **Export**: Save reconstructed datasets for RCA evaluation

## Dataset Conventions

### RCAEval Format
**Source**: https://github.com/phamquiluan/RCAEval

**Structure:**
```
~/RCAEval/data/RE2/
├── RE2-OB/                          # Online Boutique benchmark
│   ├── checkoutservice_cpu/         # Service + failure type
│   │   ├── 1/                       # Run ID
│   │   │   ├── metrics.csv          # All services mixed in one file
│   │   │   └── injected_faults.txt  # Fault injection timestamp
│   │   ├── 2/
│   │   └── ...
│   ├── checkoutservice_mem/
│   └── ...
├── RE2-SS/                          # Sock Shop benchmark
└── RE2-TT/                          # Train Ticket benchmark
```

**Metrics File (`metrics.csv`):**
- **Column naming**: `<service_name>_<metric_name>` (e.g., `adservice_container-cpu-system-seconds-total`)
- **Time column**: `time` (Unix timestamp)
- **Format**: All microservices combined in single CSV
- **Sampling**: 1 second intervals

**Fault Injection File (`injected_faults.txt`):**
- Contains timestamp when failure was injected
- Used to create ground truth labels for anomaly detection

### uview Format
**Structure:**
```
~/RCAEval/data_per_service/RE2/
├── RE2-OB/
│   ├── checkoutservice_cpu/
│   │   ├── 1/
│   │   │   └── metrics/             # Per-service split
│   │   │       ├── adservice/
│   │   │       │   ├── data_train.csv
│   │   │       │   └── data_test.csv
│   │   │       ├── checkoutservice/
│   │   │       └── ...
│   │   └── ...
│   └── ...
└── ...
```

**Service File (`data_train.csv`, `data_test.csv`):**
- **Column naming**: `<service_name>_<metric_name>` (service prefix retained)
- **Time column**: `timestamp` (renamed from `time`)
- **Format**: One file per service
- **Split**: Training data (first N rows) + Test data (remaining rows)

## Step 1: Dataset Conversion

### Convert RCAEval to uview Format

**Script**: `usecases/postprocessing/rcaeval_to_uview_format.py`

**Single experiment:**
```bash
python3 usecases/postprocessing/rcaeval_to_uview_format.py \
  ~/RCAEval/data/RE2/RE2-OB/checkoutservice_cpu \
  ~/RCAEval/data_per_service/RE2/RE2-OB/checkoutservice_cpu \
  -s 100 -v
```

**Entire benchmark:**
```bash
python3 usecases/postprocessing/rcaeval_to_uview_format.py \
  ~/RCAEval/data/RE2/RE2-OB \
  ~/RCAEval/data_per_service/RE2/RE2-OB \
  -s 100 -v
```

**Parameters:**
- `-s, --train-size`: Number of rows for training dataset (e.g., 100)
- `-v, --verbose`: Print detailed progress

**What it does:**
1. Reads mixed `metrics.csv` file
2. Extracts service names from column prefixes (before first `_`)
3. Creates separate directory for each service
4. Splits data into `data_train.csv` (first N rows) and `data_test.csv` (remaining)
5. Renames `time` column to `timestamp`

### Reverse Conversion (uview → RCAEval)

After processing, convert back to RCAEval format:

```bash
python3 usecases/postprocessing/rcaeval_to_uview_format.py --reverse \
  ~/RCAEval/data_sampled/RE2/RE2-OB/checkoutservice_cpu \
  ~/RCAEval/data_reconstructed/RE2/RE2-OB/checkoutservice_cpu \
  -v
```

## Step 2: Anomaly Detection

### Prerequisites

**Environment Setup:**
1. Set `DATASET_DIR` to experiment root:
   ```bash
   export DATASET_DIR=~/RCAEval/data_per_service/RE2/RE2-OB/checkoutservice_cpu
   ```

2. Extract fault injection timestamp from original data:
   ```bash
   # Read timestamp from injected_faults.txt
   FAULT_TIMESTAMP=$(cat ~/RCAEval/data/RE2/RE2-OB/checkoutservice_cpu/1/injected_faults.txt)
   ```

3. **Add ground truth labels** to test data:
   - Add `label` column to each `data_test.csv`
   - Set `label=1` for timestamps ≥ fault injection time
   - Set `label=0` for timestamps < fault injection time

### Run Anomaly Detection

**Script**: `usecases/postprocessing/compare_detectors.sh`

**Usage:**
```bash
cd usecases/postprocessing
DATASET_DIR=~/RCAEval/data_per_service/RE2/RE2-OB/checkoutservice_cpu/1 \
  ./compare_detectors.sh 1 checkoutservice fdsketch pca
```

**Parameters:**
- `EXPERIMENT_ID`: Subfolder name (e.g., `1`, `2`, etc.)
- `SERVICE_NAME`: Service to analyze (e.g., `checkoutservice`)
- `DETECTORS`: List of detectors to test (e.g., `fdsketch pca knn`)

**Supported Detectors:**
- `fdsketch`: Frequent Directions Sketch
- `pca`: Principal Component Analysis
- `knn`: K-Nearest Neighbors
- `lof`: Local Outlier Factor
- `iforest`: Isolation Forest
- `vae`: Variational Autoencoder
- `ocsvm`: One-Class SVM
- `mcd`: Minimum Covariance Determinant
- `gmm`: Gaussian Mixture Model

**Configuration** (edit in script):
- `CONTAMINATIONS`: Array of contamination levels (default: `["0.01"]`)
- `K`: Number of neighbors for k-NN based methods (default: `10`)

**Output:**
Creates predictions with anomaly scores in:
```
~/RCAEval/data_per_service/RE2/RE2-OB/checkoutservice_cpu/1/results/
└── checkoutservice/
    ├── fdsketch_0.01_predictions.csv
    ├── pca_0.01_predictions.csv
    └── ...
```

**Predictions File Format:**
- `timestamp`: Unix timestamp
- `predicted`: Binary anomaly label (0=normal, 1=anomaly)
- `score`: Anomaly score (higher = more anomalous)
- `label`: Ground truth label (from fault injection)

## Step 3: Adaptive Sampling

### Overview

Apply adaptive sampling mechanisms that use anomaly scores to bias sampling toward interesting periods.

**Samplers Available:**
- **SifterSampler**: Simplified version with relative weighting over sliding window
- **SifterSamplerOriginal**: Original with alpha correction for rate control
- **SieveSampler**: Variance-based sampling with sigmoid activation

**Key Concept:**
Instead of uniform sampling (e.g., every 30 seconds), adaptive sampling:
1. Computes sampling probability ρ_t for each point based on anomaly score
2. Samples stochastically with probability ρ_t
3. Focuses sampling budget on high-anomaly regions
4. Maintains overall sampling rate via budget parameter

### Sampling Workflow

**Reference**: `adaptive-sampling/notebooks/sifter_sampling.ipynb`

**Steps:**
1. Load predictions with anomaly scores
2. Create sampler instance (e.g., `SifterSamplerOriginal(window_size=100, samp_prob=0.1)`)
3. Apply sampling to each time series point
4. Reconstruct full time series via linear interpolation
5. Compute reconstruction quality metrics

### SifterSamplerOriginal

**Formula:**
```
α_t = 2^(sampled_ideal - sampled_actual)
w_i = loss_i - min(losses)
ρ_t = (w_t / sum(w_i)) * k * α_base * α_t
```

**Parameters:**
- `window_size` (k): Number of recent scores to consider (e.g., 100)
- `samp_prob` (α_base): Base sampling rate/budget (e.g., 0.1 = 10%)
- `use_alpha`: Enable alpha correction to maintain target rate (default: True)

**Example:**
```python
from normalizers import SifterSamplerOriginal

# Create sampler with 10% sampling budget
sifter = SifterSamplerOriginal(window_size=100, samp_prob=0.1)

# For each anomaly score
for score in anomaly_scores:
    probability = sifter.sample(score)
    if np.random.random() < probability:
        # Sample this point
        sampled_indices.append(i)
```

### Sampling Budget

**Definition**: Target percentage of points to sample (e.g., 0.1 = 10%)

**Trade-offs:**
- **Lower budget** (0.05-0.1): More compression, potential quality loss
- **Higher budget** (0.2-0.4): Better quality, less data reduction
- **Baseline**: Uniform sampling at fixed interval (e.g., 30s = ~3.3% for 1s data)

**Comparison to Uniform:**
```python
# Uniform: Sample every 30 seconds (1/30 rate for 1s data)
uniform_rate = 1.0 / 30  # ≈ 0.033 (3.3%)

# Adaptive: Use similar budget but focus on anomalies
sifter = SifterSamplerOriginal(window_size=100, samp_prob=0.033)
```

## Step 4: Time Series Reconstruction

### Linear Interpolation

After sampling, reconstruct to original resolution using linear interpolation.

**Method** (from `sampling.py`):
```python
def reconstruct_signal(df_sampled, interpolation_method='linear'):
    """
    Reconstruct time series from sampled points.
    
    Args:
        df_sampled: DataFrame with 'sampled' boolean column
        interpolation_method: 'linear', 'cubic', 'nearest'
    
    Returns:
        df_reconstructed: Full time series with interpolated values
        value_cols: List of metric column names
    """
    # Identify sampled points
    sampled_points = df_sampled[df_sampled['sampled']]
    
    # For each metric column
    for col in value_cols:
        # Interpolate missing values
        df_reconstructed[col] = df_reconstructed[col].interpolate(
            method=interpolation_method
        )
    
    return df_reconstructed, value_cols
```

### Quality Metrics

For us the quality metric will be the performance on downstream RCA tasks using the reconstructed data. Do not add code to compute correlation, MAE, RMSE against original data.

## Step 5: Export Sampled Datasets

### Output Structure

```
~/RCAEval/data_sampled/RE2/
├── RE2-OB/
│   ├── checkoutservice_cpu/
│   │   ├── 1/
│   │   │   └── metrics/
│   │   │       ├── adservice/
│   │   │       │   └── data.csv          # Reconstructed time series
│   │   │       ├── checkoutservice/
│   │   │       └── ...
│   │   └── ...
│   └── ...
└── ...
```

### Format for RCA Tasks

**Requirements for downstream RCA:**
1. Same number of samples as original (via interpolation)
2. Same time resolution (1 second intervals)
3. Same column naming convention
4. Preserved temporal alignment across services

**Convert back to RCAEval format:**
```bash
# Export sampled datasets in RCAEval convention
python3 usecases/postprocessing/rcaeval_to_uview_format.py --reverse \
  ~/RCAEval/data_sampled/RE2/RE2-OB \
  ~/RCAEval/data_reconstructed/RE2/RE2-OB \
  -v
```

## Workflow Summary

### Complete Pipeline

```bash
# 1. Convert RCAEval to uview format
python3 usecases/postprocessing/rcaeval_to_uview_format.py \
  ~/RCAEval/data/RE2/RE2-OB/checkoutservice_cpu \
  ~/RCAEval/data_per_service/RE2/RE2-OB/checkoutservice_cpu \
  -s 100 -v

# 2. Add ground truth labels (TODO: automate this)
# Manually add 'label' column to data_test.csv based on injected_faults.txt

# 3. Run anomaly detection
cd usecases/postprocessing
DATASET_DIR=~/RCAEval/data_per_service/RE2/RE2-OB/checkoutservice_cpu/1 \
  ./compare_detectors.sh 1 checkoutservice fdsketch pca

# 4. Apply adaptive sampling (use notebook or create script)
# See adaptive-sampling/notebooks/sifter_sampling.ipynb
# Output: ~/RCAEval/data_sampled/RE2/RE2-OB/checkoutservice_cpu/1/metrics/

# 5. Convert back to RCAEval format for RCA evaluation
python3 usecases/postprocessing/rcaeval_to_uview_format.py --reverse \
  ~/RCAEval/data_sampled/RE2/RE2-OB/checkoutservice_cpu \
  ~/RCAEval/data_reconstructed/RE2/RE2-OB/checkoutservice_cpu \
  -v
```

## Expected Experiments

### Research Question
**Does adaptive sampling (Sifter) maintain RCA accuracy compared to full-resolution data?**

### Experimental Variables

**Sampling Budgets:**
- 0.05 (5% - aggressive compression)
- 0.1 (10% - moderate)
- 0.2 (20% - conservative)
- Baseline: Uniform sampling at 30s intervals (~3.3%)

**Metrics to Track:**
1. **Reconstruction Quality**:
   - Correlation (per-service average)
   - MAE/RMSE (per-service average)
   
2. **RCA Performance**:
   - Accuracy (% correct root cause identification)
   - Precision/Recall
   - Time to detection

3. **Compression**:
   - Actual sampling rate achieved
   - Data reduction percentage

### Hypothesis
Adaptive sampling should:
- ✅ Focus on anomalous regions (failure injection period)
- ✅ Maintain high reconstruction quality in critical regions
- ✅ Preserve RCA accuracy despite lower overall sampling rate
- ✅ Outperform uniform sampling at same budget

### Validation
Compare RCA results on:
1. **Original data** (full resolution)
2. **Uniformly sampled data** (e.g., 30s intervals)
3. **Adaptively sampled data** (Sifter with various budgets)

## Directory Structure Reference

```
~/RCAEval/
├── data/                           # Original RCAEval datasets
│   └── RE2/
│       ├── RE2-OB/                 # Online Boutique
│       ├── RE2-SS/                 # Sock Shop
│       └── RE2-TT/                 # Train Ticket
│
├── data_per_service/               # Converted to uview format
│   └── RE2/
│       └── RE2-OB/
│           └── checkoutservice_cpu/
│               └── 1/
│                   ├── metrics/
│                   │   ├── adservice/
│                   │   │   ├── data_train.csv
│                   │   │   └── data_test.csv
│                   │   └── ...
│                   └── results/     # Anomaly detection outputs
│                       └── adservice/
│                           └── fdsketch_0.01_predictions.csv
│
├── data_sampled/                   # After adaptive sampling
│   └── RE2/
│       └── RE2-OB/
│           └── checkoutservice_cpu/
│               └── 1/
│                   └── metrics/
│                       └── adservice/
│                           └── data.csv  # Reconstructed
│
└── data_reconstructed/             # Converted back to RCAEval
    └── RE2/
        └── RE2-OB/
            └── checkoutservice_cpu/
                └── 1/
                    └── metrics.csv     # All services merged
```

## Key Files

### Scripts
- `usecases/postprocessing/rcaeval_to_uview_format.py`: Dataset conversion (both directions)
- `usecases/postprocessing/compare_detectors.sh`: Run anomaly detection
- `usecases/postprocessing/AD.py`: Anomaly detection implementation
- `adaptive-sampling/sampling.py`: Sampling and reconstruction functions

### Notebooks
- `adaptive-sampling/notebooks/sifter_sampling.ipynb`: Sampling demonstration
- Create new notebook for RCAEval batch processing

### Modules
- `usecases/postprocessing/normalizers.py`: SifterSampler implementations
- `adaptive-sampling/compare_sampling.py`: Loading and comparison utilities
- `adaptive-sampling/plot/`: Visualization functions

## Troubleshooting

### Issue: Missing 'score' column in predictions
**Solution**: Ensure anomaly detector outputs include score column, not just binary predictions

### Issue: Label mismatch
**Solution**: Verify fault injection timestamp matches between `injected_faults.txt` and labels

### Issue: Reconstruction quality poor
**Solution**: 
- Increase sampling budget
- Check interpolation method (try 'cubic' instead of 'linear')
- Verify sampler window_size is appropriate

### Issue: DATASET_DIR not recognized
**Solution**: Export environment variable before running:
```bash
export DATASET_DIR=~/RCAEval/data_per_service/RE2/RE2-OB/checkoutservice_cpu/1
```

## References

- **RCAEval**: https://github.com/phamquiluan/RCAEval
- **uview**: https://github.com/alessandrocornacchia/uview
- **Sifter Sampling**: See `adaptive-sampling/notebooks/sifter_sampling.ipynb`
- **Frequent Directions**: See `classifiers/fdsketch/`

## Next Steps

1. ✅ Automate label addition from `injected_faults.txt`
2. ✅ Create batch processing notebook for sampling all experiments
3. ✅ Define RCA accuracy evaluation metrics
4. ✅ Run systematic experiments across budgets
5. ✅ Generate comparison plots (quality vs. budget)
6. ✅ Validate RCA performance on sampled data
