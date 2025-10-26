#!/usr/bin/env python3
"""
Quick Reference: CDF/CCDF Plotting with MAE and RMSE

This is a quick reference guide for the enhanced plotting functionality.
Copy-paste these examples and modify for your needs.
"""

# ==============================================================================
# EXAMPLE 1: Basic usage with all metrics
# ==============================================================================

"""
Command line: Generate CCDF for all metrics (correlation, MAE, RMSE)
"""
# python compare_sampling.py \
#     --id online-boutique-redis-v2 \
#     --service redis-cart \
#     --detectors fdsketch pca iforest lof \
#     --contamination 0.05 0.10 0.30 \
#     --output ./results


# ==============================================================================
# EXAMPLE 2: Switch to CDF instead of CCDF
# ==============================================================================

"""
Command line: Use CDF (cumulative) instead of CCDF (complementary)
"""
# python compare_sampling.py \
#     --id online-boutique-redis-v2 \
#     --service redis-cart \
#     --detectors fdsketch pca \
#     --contamination 0.05 \
#     --cdf \
#     --output ./results


# ==============================================================================
# EXAMPLE 3: Plot specific metrics only
# ==============================================================================

"""
Command line: Generate plots for correlation and MAE only
"""
# python compare_sampling.py \
#     --id online-boutique-redis-v2 \
#     --service redis-cart \
#     --detectors fdsketch \
#     --contamination 0.05 \
#     --metrics correlation mae \
#     --output ./results


# ==============================================================================
# EXAMPLE 4: Python API - Plot all metrics
# ==============================================================================

"""
Python: Create CCDF plots for all three metrics
"""
# from plot import plot_cdf_by_detector
# 
# # Assuming 'results' DataFrame exists with correlation, mae, rmse columns
# 
# for metric in ['correlation', 'mae', 'rmse']:
#     plot_cdf_by_detector(
#         results,
#         output_path='./plots/',
#         plot_ccdf=True,  # Use CCDF
#         metric=metric,
#         include_uniform_baseline=True,
#         uniform_data=baseline_data
#     )


# ==============================================================================
# EXAMPLE 5: Python API - Compare CDF vs CCDF
# ==============================================================================

"""
Python: Create both CDF and CCDF for MAE
"""
# from plot import plot_cdf_by_detector
# 
# # CCDF
# plot_cdf_by_detector(results, output_path='./mae_ccdf.png', 
#                      plot_ccdf=True, metric='mae')
# 
# # CDF
# plot_cdf_by_detector(results, output_path='./mae_cdf.png', 
#                      plot_ccdf=False, metric='mae')


# ==============================================================================
# EXAMPLE 6: Python API - Plot by contamination
# ==============================================================================

"""
Python: Show how MAE varies across contamination levels
"""
# from plot import plot_cdf_by_contamination
# 
# plot_cdf_by_contamination(
#     results,
#     detector='fdsketch',  # Specific detector
#     output_path='./mae_by_contamination.png',
#     plot_ccdf=True,
#     metric='mae'
# )


# ==============================================================================
# QUICK REFERENCE TABLE
# ==============================================================================

QUICK_REFERENCE = """
╔══════════════════════════════════════════════════════════════════════╗
║                    QUICK REFERENCE GUIDE                             ║
╠══════════════════════════════════════════════════════════════════════╣
║                                                                      ║
║  METRICS                                                             ║
║  --------                                                            ║
║  correlation  →  Higher is better (range: 0-1)                      ║
║  mae          →  Lower is better (Mean Absolute Error)              ║
║  rmse         →  Lower is better (Root Mean Squared Error)          ║
║                                                                      ║
║  PLOT TYPES                                                          ║
║  -----------                                                         ║
║  CCDF (default)  →  Tail distribution, better for comparisons       ║
║  CDF (--cdf)     →  Cumulative, better for percentiles              ║
║                                                                      ║
║  COMMAND-LINE FLAGS                                                  ║
║  ------------------                                                  ║
║  --cdf              Use CDF instead of CCDF                          ║
║  --metrics M1 M2    Specify metrics (default: all)                  ║
║  --output DIR       Output directory                                ║
║                                                                      ║
║  PYTHON PARAMETERS                                                   ║
║  ------------------                                                  ║
║  plot_ccdf=True     CCDF (default) or False for CDF                 ║
║  metric='...'       'correlation', 'mae', or 'rmse'                 ║
║                                                                      ║
║  OUTPUT FILES                                                        ║
║  -------------                                                       ║
║  ccdf_correlation_by_detector.png                                   ║
║  ccdf_mae_by_detector.png                                           ║
║  ccdf_rmse_by_detector.png                                          ║
║  cdf_correlation_by_detector.png    (with --cdf)                    ║
║  cdf_mae_by_detector.png            (with --cdf)                    ║
║  cdf_rmse_by_detector.png           (with --cdf)                    ║
║                                                                      ║
║  INTERPRETATION                                                      ║
║  --------------                                                      ║
║                                                                      ║
║  For Correlation (higher is better):                                ║
║    CCDF: Curve at top-left is best                                  ║
║    CDF:  Curve at top-right is best                                 ║
║                                                                      ║
║  For MAE/RMSE (lower is better):                                    ║
║    CCDF: Curve at bottom-left is best                               ║
║    CDF:  Curve at top-left is best                                  ║
║                                                                      ║
╚══════════════════════════════════════════════════════════════════════╝
"""

if __name__ == "__main__":
    print(QUICK_REFERENCE)
    print("\nFor detailed examples, see:")
    print("  - examples_cdf.py")
    print("  - CHANGELOG_CDF.md")
    print("  - SUMMARY_OF_CHANGES.md")
    print("  - docs/README_SAMPLING.md")
