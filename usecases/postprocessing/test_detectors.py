#!/usr/bin/env python3
"""
Quick Test Script for Anomaly Detectors

This script provides a simple way to test that all detectors are working correctly
by generating synthetic data and running each detector.
"""

import numpy as np
from sklearn.datasets import make_classification
from sklearn.preprocessing import StandardScaler
import sys
import os

# Add parent directory to path if needed
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Import the detector factory
try:
    from usecases.postprocessing.AD import get_detector
    print("✓ Successfully imported detector factory")
except ImportError as e:
    print(f"✗ Failed to import: {e}")
    sys.exit(1)


def test_detector(detector_name, X_train, X_test, y_test, contamination=0.1):
    """Test a single detector."""
    print(f"\nTesting {detector_name.upper()}...")
    print("-" * 50)
    
    try:
        # Create detector
        detector = get_detector(
            detector_name, 
            input_dim=X_train.shape[1],
            contamination=contamination,
            verbose=False
        )
        print(f"✓ Detector created")
        
        # Train
        detector.fit(X_train)
        print(f"✓ Training completed")
        
        # Predict
        y_pred = detector.predict(X_test)
        print(f"✓ Prediction completed")
        
        # Check predictions
        n_anomalies = np.sum(y_pred)
        print(f"  Detected {n_anomalies}/{len(y_pred)} anomalies ({n_anomalies/len(y_pred)*100:.1f}%)")
        
        # Compute accuracy
        accuracy = np.mean(y_pred == y_test)
        print(f"  Accuracy: {accuracy:.3f}")
        
        return True
        
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Run tests on all detectors."""
    print("=" * 60)
    print("Anomaly Detector Test Suite")
    print("=" * 60)
    
    # Generate synthetic data
    print("\nGenerating synthetic dataset...")
    n_samples = 1000
    n_features = 20
    contamination = 0.1
    
    X, y = make_classification(
        n_samples=n_samples,
        n_features=n_features,
        n_informative=15,
        n_redundant=5,
        n_classes=2,
        weights=[1-contamination, contamination],
        flip_y=0,
        random_state=42
    )
    
    # Split data
    split_idx = int(0.7 * n_samples)
    X_train, X_test = X[:split_idx], X[split_idx:]
    y_train, y_test = y[:split_idx], y[split_idx:]
    
    # Standardize
    scaler = StandardScaler()
    X_train = scaler.fit_transform(X_train)
    X_test = scaler.transform(X_test)
    
    print(f"✓ Generated {n_samples} samples with {n_features} features")
    print(f"  Train: {X_train.shape[0]} samples, Test: {X_test.shape[0]} samples")
    print(f"  Contamination: {contamination:.1%}")
    
    # List of detectors to test
    detectors = ['vae', 'knn', 'pca', 'lof', 'iforest', 'ocsvm', 'mcd', 'gmm']
    
    print("\n" + "=" * 60)
    print("Testing Detectors")
    print("=" * 60)
    
    results = {}
    for detector_name in detectors:
        success = test_detector(detector_name, X_train, X_test, y_test, contamination)
        results[detector_name] = success
    
    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    
    passed = sum(results.values())
    total = len(results)
    
    for detector, success in results.items():
        status = "✓ PASS" if success else "✗ FAIL"
        print(f"{detector.upper():20s} {status}")
    
    print("-" * 60)
    print(f"Total: {passed}/{total} detectors passed")
    print("=" * 60)
    
    if passed == total:
        print("\n🎉 All detectors working correctly!")
        return 0
    else:
        print(f"\n⚠️  {total - passed} detector(s) failed. Check errors above.")
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
