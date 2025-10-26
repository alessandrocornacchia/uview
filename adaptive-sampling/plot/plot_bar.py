#!/usr/bin/env python3
"""
Bar plot visualization for sampling quality comparison.
"""

import matplotlib.pyplot as plt


def plot_per_contamination(results_df, output_dir=None):
    """
    Create separate bar plots for each contamination level.
    
    Args:
        results_df: DataFrame with comparison results
        output_dir: Optional directory to save plots
    """
    contaminations = sorted(results_df['contamination'].unique())
    
    for contamination in contaminations:
        contam_data = results_df[results_df['contamination'] == contamination]
        
        # Aggregate by detector
        summary = contam_data.groupby('detector').agg({
            'correlation': 'mean',
            'num_samples': 'first'
        }).reset_index()
        
        summary = summary.sort_values('correlation', ascending=False)
        
        # Create bar plot
        fig, ax = plt.subplots(figsize=(8, 5))
        bars = ax.bar(summary['detector'], summary['correlation'], color='steelblue')
        
        ax.set_xlabel('Detector', fontsize=12)
        ax.set_ylabel('Avg. Normalized Cross-Correlation', fontsize=12)
        ax.set_title(f'Sampling Quality at Contamination = {contamination}', fontsize=14)
        ax.set_ylim([0, 1.0])
        ax.grid(True, axis='y', alpha=0.3)
        
        # Rotate x-axis labels
        plt.xticks(rotation=45, ha='right')
        
        plt.tight_layout()
        
        if output_dir:
            contam_str = f"{contamination:.3f}".replace('.', '_')
            output_path = f"{output_dir}/sampling_c{contam_str}.png"
            plt.savefig(output_path, dpi=300, bbox_inches='tight')
            print(f"Saved plot: {output_path}")
        else:
            plt.show()
        
        plt.close()
