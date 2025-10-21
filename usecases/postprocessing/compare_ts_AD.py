"""
Aggregate and Compare Anomaly Detection Results

This script compares the performance of different anomaly detectors
by reading their prediction outputs and computing comparative metrics.

Usage:
    python compare_results.py --id EXPERIMENT_ID --service SERVICE_NAME [--detectors DETECTOR1 DETECTOR2 ...]
"""

import os
import sys
import argparse
import pandas as pd
import numpy as np
from sklearn.metrics import (
    classification_report,
    precision_score,
    recall_score,
    f1_score,
    accuracy_score,
    roc_auc_score,
    confusion_matrix
)


def load_predictions(metrics_dir, service_name, detector_name, contamination=None):
    """Load predictions for a given detector and contamination level."""
    if contamination is not None:
        contamination_str = f"{contamination:.3f}".replace('.', '_')
        filename = f"data_test_labeled_with_pred_{detector_name}_c{contamination_str}.csv"
    else:
        # Try to find any file matching the pattern
        filename = f"data_test_labeled_with_pred_{detector_name}.csv"
    
    filepath = os.path.join(metrics_dir, service_name, filename)
    
    if not os.path.exists(filepath):
        # If specific contamination file not found, try to find any matching file
        if contamination is not None:
            print(f"Warning: {filepath} not found. Trying without contamination suffix.")
            return load_predictions(metrics_dir, service_name, detector_name, contamination=None)
        else:
            print(f"Warning: {filepath} not found. Skipping {detector_name}.")
            return None
    
    df = pd.read_csv(filepath)
    return df


def compute_metrics(y_true, y_pred):
    """Compute various performance metrics."""
    metrics = {
        'accuracy': accuracy_score(y_true, y_pred),
        'precision': precision_score(y_true, y_pred, zero_division=0),
        'recall': recall_score(y_true, y_pred, zero_division=0),
        'f1_score': f1_score(y_true, y_pred, zero_division=0),
    }
    
    # ROC AUC (only if both classes are present)
    if len(np.unique(y_true)) > 1 and len(np.unique(y_pred)) > 1:
        try:
            metrics['roc_auc'] = roc_auc_score(y_true, y_pred)
        except:
            metrics['roc_auc'] = np.nan
    else:
        metrics['roc_auc'] = np.nan
    
    # Confusion matrix
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred).ravel()
    metrics['true_negative'] = tn
    metrics['false_positive'] = fp
    metrics['false_negative'] = fn
    metrics['true_positive'] = tp
    
    return metrics


def compare_detectors(metrics_dir, service_name, detectors, contaminations=None):
    """Compare multiple detectors and create a summary table."""
    results = []
    
    print(f"\nComparing detectors for service: {service_name}")
    print("=" * 80)
    
    # If contaminations are specified, compare across all combinations
    if contaminations:
        for contamination in contaminations:
            for detector in detectors:
                df = load_predictions(metrics_dir, service_name, detector, contamination)
                if df is None:
                    continue
                
                y_true = df['label'].values
                y_pred = df['predicted'].values
                
                metrics = compute_metrics(y_true, y_pred)
                metrics['detector'] = detector
                metrics['contamination'] = contamination
                results.append(metrics)
    else:
        # Legacy behavior: no contamination specified
        for detector in detectors:
            df = load_predictions(metrics_dir, service_name, detector)
            if df is None:
                continue
            
            y_true = df['label'].values
            y_pred = df['predicted'].values
            
            metrics = compute_metrics(y_true, y_pred)
            metrics['detector'] = detector
            results.append(metrics)
        
        contamination_label = f" (c={metrics['contamination']})" if 'contamination' in metrics else ""
        print(f"\n{detector.upper()}{contamination_label} Results:")
        print(f"  Accuracy:  {metrics['accuracy']:.4f}")
        print(f"  Precision: {metrics['precision']:.4f}")
        print(f"  Recall:    {metrics['recall']:.4f}")
        print(f"  F1-Score:  {metrics['f1_score']:.4f}")
        if not np.isnan(metrics['roc_auc']):
            print(f"  ROC AUC:   {metrics['roc_auc']:.4f}")
        print(f"  Confusion Matrix: TP={metrics['true_positive']}, "
              f"TN={metrics['true_negative']}, "
              f"FP={metrics['false_positive']}, "
              f"FN={metrics['false_negative']}")
    
    if not results:
        print("No results found. Make sure to run the detectors first.")
        return None
    
    # Create summary DataFrame
    df_results = pd.DataFrame(results)
    
    # Reorder columns
    if 'contamination' in df_results.columns:
        cols = ['detector', 'contamination', 'accuracy', 'precision', 'recall', 'f1_score', 'roc_auc',
                'true_positive', 'true_negative', 'false_positive', 'false_negative']
    else:
        cols = ['detector', 'accuracy', 'precision', 'recall', 'f1_score', 'roc_auc',
                'true_positive', 'true_negative', 'false_positive', 'false_negative']
    df_results = df_results[cols]
    
    print("\n" + "=" * 80)
    print("SUMMARY TABLE")
    print("=" * 80)
    print(df_results.to_string(index=False))
    
    # Find best detector by F1 score
    best_idx = df_results['f1_score'].idxmax()
    best_detector = df_results.loc[best_idx, 'detector']
    best_f1 = df_results.loc[best_idx, 'f1_score']
    
    print("\n" + "=" * 80)
    if 'contamination' in df_results.columns:
        best_contamination = df_results.loc[best_idx, 'contamination']
        print(f"Best Configuration (by F1-Score): {best_detector.upper()} with contamination={best_contamination} (F1={best_f1:.4f})")
    else:
        print(f"Best Detector (by F1-Score): {best_detector.upper()} (F1={best_f1:.4f})")
    print("=" * 80)
    
    return df_results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Compare anomaly detection results.')
    parser.add_argument('--id', type=str, help='Experiment ID', required=True)
    parser.add_argument('--service', '-s', type=str, help='Service name', required=True)
    parser.add_argument('--detectors', '-d', nargs='+', 
                       help='List of detectors to compare',
                       default=['vae', 'knn', 'pca', 'lof', 'iforest', 'ocsvm', 'mcd', 'gmm'])
    parser.add_argument('--contamination', '-c', nargs='+', type=float,
                       help='List of contamination values to compare (optional)')
    parser.add_argument('--output', '-o', type=str, 
                       help='Output CSV file to save results (optional)')
    
    args = parser.parse_args()
    
    # Get base directory
    BASE_DIR = os.getenv('DATASET_DIR')
    if BASE_DIR is None:
        raise ValueError("DATASET_DIR environment variable is not set.")
    
    METRICS_DIR = f"{BASE_DIR}/{args.id}/metrics/"
    if not os.path.exists(METRICS_DIR):
        print(f"Directory {METRICS_DIR} does not exist.")
        sys.exit(1)
    
    # Compare detectors
    df_results = compare_detectors(METRICS_DIR, args.service, args.detectors, args.contamination)
    
    # Save results if output file specified
    if args.output and df_results is not None:
        df_results.to_csv(args.output, index=False)
        print(f"\nResults saved to {args.output}")
