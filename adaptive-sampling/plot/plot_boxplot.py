#!/usr/bin/env python3
"""
Boxplot visualization for sampling quality vs contamination.
"""

import os
import numpy as np
import matplotlib.pyplot as plt


def plot_boxplot_by_contamination(results_df, detector=None, output_path=None):
    """
    Create boxplot of normalized cross-correlation vs contamination threshold.
    
    Args:
        results_df: DataFrame with columns [detector, contamination, correlation, ...]
        detector: Optional specific detector to plot. If None, plots all detectors with separate boxes.
        output_path: Optional path to save the plot
    
    Returns:
        tuple: (fig, ax) matplotlib figure and axes objects
    """
    # Filter by detector if specified (single detector mode)
    if detector:
        plot_data = results_df[results_df['detector'] == detector].copy()
        title = f'Sampling Quality vs Contamination - {detector.upper()}'
        
        # Get unique contamination values and sort them
        contaminations = sorted(plot_data['contamination'].unique())
        
        # Prepare data for boxplot
        boxplot_data = []
        labels = []
        
        for contam in contaminations:
            contam_correlations = plot_data[plot_data['contamination'] == contam]['correlation'].dropna()
            boxplot_data.append(contam_correlations.values)
            labels.append(f'{contam}')
        
        # Create figure
        fig, ax = plt.subplots(figsize=(8, 6))
        
        # Create boxplot without outliers
        bp = ax.boxplot(boxplot_data, 
                        labels=labels,
                        patch_artist=True,
                        widths=0.6,
                        showfliers=False,  # Hide outliers
                        medianprops=dict(color='blue', linewidth=2),
                        boxprops=dict(facecolor='white', edgecolor='black', linewidth=1.5),
                        whiskerprops=dict(color='black', linewidth=1.5),
                        capprops=dict(color='black', linewidth=1.5))
        
        ax.set_xlabel('Contamination', fontsize=14)
        
    else:
        # Multi-detector mode with grouped boxplots
        plot_data = results_df.copy()
        title = 'Sampling Quality vs Contamination - All Detectors'
        
        # Get unique values
        contaminations = sorted(plot_data['contamination'].unique())
        detectors = sorted(plot_data['detector'].unique())
        
        # Define colors for each detector
        colors = plt.cm.tab10(np.linspace(0, 1, len(detectors)))
        
        # Create figure
        fig, ax = plt.subplots(figsize=(12, 6))
        
        # Prepare positions for grouped boxplots
        num_detectors = len(detectors)
        num_contaminations = len(contaminations)
        box_width = 0.8 / num_detectors
        group_spacing = 1.0
        
        # Store box plot objects for legend
        box_objects = []
        
        for i, detector_name in enumerate(detectors):
            detector_data = plot_data[plot_data['detector'] == detector_name]
            boxplot_data = []
            
            for contam in contaminations:
                contam_correlations = detector_data[detector_data['contamination'] == contam]['correlation'].dropna()
                boxplot_data.append(contam_correlations.values)
            
            # Calculate positions for this detector
            positions = [j * group_spacing + i * box_width - (num_detectors - 1) * box_width / 2 
                        for j in range(num_contaminations)]
            
            # Create boxplot for this detector without outliers
            bp = ax.boxplot(boxplot_data,
                           positions=positions,
                           widths=box_width * 0.9,
                           patch_artist=True,
                           showfliers=False,  # Hide outliers
                           medianprops=dict(color='black', linewidth=1.5),
                           boxprops=dict(facecolor=colors[i], edgecolor='black', linewidth=1.2, alpha=0.7),
                           whiskerprops=dict(color='black', linewidth=1.2),
                           capprops=dict(color='black', linewidth=1.2))
            
            # Store first box for legend
            box_objects.append(bp['boxes'][0])
        
        # Set x-axis labels and ticks
        ax.set_xticks([j * group_spacing for j in range(num_contaminations)])
        ax.set_xticklabels([f'{c}' for c in contaminations])
        ax.set_xlabel('Contamination', fontsize=14)
        
        # Add legend
        ax.legend(box_objects, detectors, loc='best', fontsize=10, framealpha=0.9)
    
    # Common styling
    ax.set_ylabel('Normalized Correlation', fontsize=14)
    ax.set_title(title, fontsize=14)
    ax.grid(True, axis='y', alpha=0.3, linestyle='--')
    ax.set_ylim([0.0, 1.05])
    
    # Add horizontal line at y=1.0 for reference
    ax.axhline(y=1.0, color='gray', linestyle='--', linewidth=1, alpha=0.5)
    
    plt.tight_layout()
    
    if output_path:
        plt.savefig(output_path, dpi=300, bbox_inches='tight')
        print(f"Boxplot saved to {output_path}")
    else:
        plt.show()
    
    return fig, ax


def plot_boxplot_per_detector(results_df, output_dir=None):
    """
    Create separate boxplot for each detector.
    
    Args:
        results_df: DataFrame with comparison results
        output_dir: Optional directory to save plots
    """
    detectors = sorted(results_df['detector'].unique())
    
    for detector in detectors:
        output_path = None
        if output_dir:
            output_path = os.path.join(output_dir, f'boxplot_{detector}.png')
        
        plot_boxplot_by_contamination(results_df, detector=detector, output_path=output_path)
        
        if output_path:
            print(f"Created boxplot for {detector}")
        
        if not output_dir:
            plt.show()
        else:
            plt.close()
