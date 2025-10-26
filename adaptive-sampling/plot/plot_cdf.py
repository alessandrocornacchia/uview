#!/usr/bin/env python3
"""
CDF and CCDF plot visualization for sampling quality comparison.
"""

import numpy as np
import matplotlib.pyplot as plt
import os


def plot_cdf_by_detector(results_df, contamination=None, output_path=None, 
                         include_uniform_baseline=False, uniform_data=None,
                         plot_ccdf=True, metric='correlation'):
    """
    Create CDF or CCDF plot of normalized cross-correlation, MAE, or RMSE for each detector.
    Publication-ready version with clean styling.
    
    Args:
        results_df: DataFrame with columns [detector, contamination, correlation, mae, rmse, ...]
        contamination: Optional specific contamination level to plot. If None, uses all data.
        output_path: Optional path to save the plot (can be directory or file)
        include_uniform_baseline: If True, adds uniform sampling baseline
        uniform_data: DataFrame with uniform sampling data (if available)
        plot_ccdf: If True, plots complementary CDF (1 - CDF) instead of CDF (default: True)
        metric: Metric to plot ('correlation', 'mae', or 'rmse') (default: 'correlation')
    
    Returns:
        tuple: (fig, ax) matplotlib figure and axes objects
    """
    # Validate metric
    valid_metrics = ['correlation', 'mae', 'rmse']
    if metric not in valid_metrics:
        raise ValueError(f"Invalid metric '{metric}'. Must be one of {valid_metrics}")
    
    # Check if metric exists in dataframe
    if metric not in results_df.columns:
        raise ValueError(f"Metric '{metric}' not found in results_df. Available columns: {results_df.columns.tolist()}")
    
    # Filter by contamination if specified
    if contamination is not None:
        plot_data = results_df[results_df['contamination'] == contamination].copy()
    else:
        plot_data = results_df.copy()
    
    # Get unique detectors
    detectors = sorted(plot_data['detector'].unique())
    
    # Define colors and line styles for detectors
    # Using distinct colors and line styles for clear differentiation
    detector_styles = {
        'fdsketch': {'color': '#1f77b4', 'linestyle': '-', 'linewidth': 2.5},
        'pca': {'color': '#ff7f0e', 'linestyle': '--', 'linewidth': 2.5},
        'iforest': {'color': '#2ca02c', 'linestyle': '-.', 'linewidth': 2.5},
        'lof': {'color': '#d62728', 'linestyle': ':', 'linewidth': 2.5},
    }
    
    # Default style for any other detector
    default_styles = ['-', '--', '-.', ':']
    default_colors = plt.cm.Set1(np.linspace(0, 1, 9))
    
    # Create figure with half-column width (3.5 inches standard for IEEE, ACM)
    fig, ax = plt.subplots(figsize=(3, 2.))
    
    # Plot uniform baseline first (if requested) - lighter and thinner
    if include_uniform_baseline and uniform_data is not None:
        if metric in uniform_data.columns:
            uniform_metric = uniform_data[metric].dropna()
            
            if len(uniform_metric) > 0:
                sorted_data = np.sort(uniform_metric.values)
                cdf_values = np.arange(1, len(sorted_data) + 1) / len(sorted_data)
                
                if plot_ccdf:
                    cdf_values = 1 - cdf_values
                
                ax.plot(sorted_data, cdf_values, 
                        label='Uniform', 
                        color='gray',
                        linewidth=1.5, 
                        linestyle='-',
                        alpha=0.5)
    
    # Plot CDF/CCDF for each detector
    for i, detector_name in enumerate(detectors):
        detector_data = plot_data[plot_data['detector'] == detector_name][metric].dropna()
        
        if len(detector_data) == 0:
            print(f"Warning: No data for detector {detector_name}")
            continue
        
        # Sort data for CDF
        sorted_data = np.sort(detector_data.values)
        
        # Compute CDF values (y-axis)
        cdf_values = np.arange(1, len(sorted_data) + 1) / len(sorted_data)
        
        if plot_ccdf:
            cdf_values = 1 - cdf_values
        
        # Get style for this detector
        if detector_name in detector_styles:
            style = detector_styles[detector_name]
        else:
            style = {
                'color': default_colors[i % len(default_colors)],
                'linestyle': default_styles[i % len(default_styles)],
                'linewidth': 2.5
            }
        
        # Plot CDF/CCDF line
        ax.plot(sorted_data, cdf_values, 
                label=detector_name.upper(), 
                **style)
    
    # Styling - publication ready
    # Set xlabel based on metric
    xlabel_map = {
        'correlation': 'Normalized Correlation',
        'mae': 'Mean Absolute Error (MAE)',
        'rmse': 'Root Mean Squared Error (RMSE)'
    }
    ax.set_xlabel(xlabel_map[metric], fontsize=10)
    ax.set_ylabel('CCDF' if plot_ccdf else 'CDF', fontsize=10)
    
    # Set xlim based on metric (only correlation is 0-1)
    if metric == 'correlation':
        ax.set_xlim([0.0, 1.05])
    else:
        # For MAE and RMSE, let matplotlib auto-scale, but ensure 0 is included
        xmin, xmax = ax.get_xlim()
        ax.set_xlim([0, xmax])
    
    ax.set_ylim([0.0, 1.05])
    
    # Clean grid
    ax.grid(True, alpha=0.25, linestyle='--', linewidth=0.5)
    
    # Legend with smaller font
    ax.legend(loc='best', fontsize=8, 
              frameon=False, fancybox=False)
    
    # Despine - remove top and right spines
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    
    # Make remaining spines thinner
    ax.spines['left'].set_linewidth(0.8)
    ax.spines['bottom'].set_linewidth(0.8)
    
    # Adjust tick parameters
    ax.tick_params(axis='both', which='major', labelsize=9, 
                   width=0.8, length=4)
    
    # Add reference line at x=1.0 for correlation - subtle
    if metric == 'correlation':
        ax.axvline(x=1.0, color='gray', linestyle='--', linewidth=0.8, alpha=0.4)
    
    plt.tight_layout(pad=0.3)
    
    if output_path:
        # If output_path is a directory, create filename
        if os.path.isdir(output_path):
            cdf_type = 'ccdf' if plot_ccdf else 'cdf'
            filename = f'{cdf_type}_{metric}_by_detector'
            if contamination is not None:
                filename += f'_c{contamination}'
            filename += '.png'
            save_path = os.path.join(output_path, filename)
        else:
            save_path = output_path
            
        plt.savefig(save_path, dpi=300, bbox_inches='tight')
        print(f"{'CCDF' if plot_ccdf else 'CDF'} plot for {metric} saved to {save_path}")
    else:
        plt.show()
    
    return fig, ax


def plot_cdf_by_contamination(results_df, detector=None, output_path=None, plot_ccdf=True, metric='correlation'):
    """
    Create CDF or CCDF plot of normalized cross-correlation, MAE, or RMSE for different contamination levels.
    
    Args:
        results_df: DataFrame with columns [detector, contamination, correlation, mae, rmse, ...]
        detector: Optional specific detector to plot. If None, plots all detectors separately.
        output_path: Optional path to save the plot
        plot_ccdf: If True, plots complementary CDF (1 - CDF) instead of CDF (default: True)
        metric: Metric to plot ('correlation', 'mae', or 'rmse') (default: 'correlation')
    
    Returns:
        tuple: (fig, ax) matplotlib figure and axes objects
    """
    # Validate metric
    valid_metrics = ['correlation', 'mae', 'rmse']
    if metric not in valid_metrics:
        raise ValueError(f"Invalid metric '{metric}'. Must be one of {valid_metrics}")
    
    # Check if metric exists in dataframe
    if metric not in results_df.columns:
        raise ValueError(f"Metric '{metric}' not found in results_df. Available columns: {results_df.columns.tolist()}")
    
    # Filter by detector if specified
    if detector:
        plot_data = results_df[results_df['detector'] == detector].copy()
        if plot_ccdf:
            title = f'CCDF of {metric.upper()} - {detector.upper()}'
        else:
            title = f'CDF of {metric.upper()} - {detector.upper()}'
    else:
        plot_data = results_df.copy()
        if plot_ccdf:
            title = f'CCDF of {metric.upper()} - All Detectors'
        else:
            title = f'CDF of {metric.upper()} - All Detectors'
    
    # Get unique contamination levels
    contaminations = sorted(plot_data['contamination'].unique())
    
    # Define colors for each contamination level
    colors = plt.cm.viridis(np.linspace(0, 1, len(contaminations)))
    
    # Create figure
    fig, ax = plt.subplots(figsize=(10, 6))
    
    # Plot CDF/CCDF for each contamination level
    for i, contam in enumerate(contaminations):
        contam_data = plot_data[plot_data['contamination'] == contam][metric].dropna()
        
        if len(contam_data) == 0:
            print(f"Warning: No data for contamination {contam}")
            continue
        
        # Sort data for CDF
        sorted_data = np.sort(contam_data.values)
        
        # Compute CDF values (y-axis)
        cdf_values = np.arange(1, len(sorted_data) + 1) / len(sorted_data)
        
        if plot_ccdf:
            cdf_values = 1 - cdf_values
        
        # Plot CDF/CCDF line
        ax.plot(sorted_data, cdf_values, 
                label=f'c={contam}', 
                color=colors[i], 
                linewidth=2.5, 
                alpha=0.8)
    
    # Styling
    xlabel_map = {
        'correlation': 'Normalized Correlation',
        'mae': 'Mean Absolute Error (MAE)',
        'rmse': 'Root Mean Squared Error (RMSE)'
    }
    ax.set_xlabel(xlabel_map[metric], fontsize=14)
    if plot_ccdf:
        ax.set_ylabel('Complementary Cumulative Probability', fontsize=14)
    else:
        ax.set_ylabel('Cumulative Probability', fontsize=14)
    ax.set_title(title, fontsize=14)
    
    # Set xlim based on metric
    if metric == 'correlation':
        ax.set_xlim([0.0, 1.05])
    else:
        # For MAE and RMSE, let matplotlib auto-scale, but ensure 0 is included
        xmin, xmax = ax.get_xlim()
        ax.set_xlim([0, xmax])
    
    ax.set_ylim([0.0, 1.05])
    ax.grid(True, alpha=0.3, linestyle='--')
    ax.legend(loc='best', fontsize=11, framealpha=0.9)
    
    # Add reference line at x=1.0 for correlation
    if metric == 'correlation':
        ax.axvline(x=1.0, color='gray', linestyle='--', linewidth=1, alpha=0.5)
    
    plt.tight_layout()
    
    if output_path:
        plt.savefig(output_path, dpi=300, bbox_inches='tight')
        print(f"{'CCDF' if plot_ccdf else 'CDF'} plot saved to {output_path}")
    else:
        plt.show()
    
    return fig, ax
