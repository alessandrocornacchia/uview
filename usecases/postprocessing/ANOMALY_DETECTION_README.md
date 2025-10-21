# Generalized Anomaly Detection Framework

This framework provides a unified interface for training and testing multiple unsupervised anomaly detection algorithms on time-series or tabular data.

## Installation

Ensure you have the required dependencies:

```bash
pip install numpy pandas scikit-learn torch
```

## Usage

### Basic Usage

Train and test a single detector:

```bash
python AD.py --id EXPERIMENT_ID --service SERVICE_NAME --detector DETECTOR_NAME
```

**Arguments:**
- `--id`: Experiment ID (required)
- `--service` or `-s`: Service name (required)
- `--detector` or `-d`: Detector name (default: vae)
  - Options: `vae`, `knn`, `pca`, `lof`, `iforest`, `ocsvm`, `mcd`, `gmm`
- `--contamination` or `-c`: Expected proportion of anomalies (default: 0.05)

### Examples

```bash
# Train VAE detector
python AD.py --id nsdi26 --service frontend --detector vae

# Train kNN detector with custom contamination rate
python AD.py --id nsdi26 --service frontend --detector knn --contamination 0.1

# Train PCA detector
python AD.py --id nsdi26 --service backend --detector pca
```

### Compare Multiple Detectors

Use the comparison script to test multiple detectors at once:

```bash
# Test all available detectors
./compare_detectors.sh nsdi26 frontend

# Test specific detectors
./compare_detectors.sh nsdi26 frontend vae knn pca
```

```

## Data Format

The script expects the following directory structure:

```
$DATASET_DIR/
└── {EXPERIMENT_ID}/
    └── metrics/
        └── {SERVICE_NAME}/
            ├── data_train.csv          # Training data (no labels needed)
            ├── data_test_labeled.csv   # Test data with labels
            └── ...
```

### Required CSV Format

- **data_train.csv**: Should contain a `timestamp` column and feature columns (no labels required)
- **data_test_labeled.csv**: Should contain `timestamp`, feature columns, and a `label` column (0=normal, 1=anomaly)
```

## Environment Variables

- `DATASET_DIR`: Base directory for datasets (required)

Example:
```bash
export DATASET_DIR=/path/to/datasets
```

## Architecture

The framework uses a factory pattern with a common interface for all detectors:

```python
class BaseDetector:
    def fit(self, X_train):       # Train on normal data
    def predict(self, X_test):    # Predict anomalies (returns 0/1)
    def report(self, y_true, y_pred):  # Print classification report
    def save(self, path):         # Save trained model
    def load(self, path):         # Load trained model
```

All detectors inherit from `BaseDetector` and implement the same interface, making it easy to add new methods.

## Adding New Detectors

To add a new detector:

1. Create a new class inheriting from `BaseDetector`
2. Implement the `fit()` and `predict()` methods
3. Add the detector to the `get_detector()` factory function
4. Update documentation

Example:

```python
class NewDetector(BaseDetector):
    def __init__(self, contamination=0.05, verbose=True):
        super().__init__(contamination, verbose)
        # Initialize your detector
    
    def fit(self, X_train):
        # Train your detector
        pass
    
    def predict(self, X_test, y_test=None):
        # Return predictions (0=normal, 1=anomaly)
        pass

# Add to factory
def get_detector(detector_name, ...):
    # ...
    elif detector_name == 'newdetector':
        return NewDetector(contamination=contamination, verbose=verbose)
```
