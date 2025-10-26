#!/usr/bin/env python3
"""
Script to convert RCAEval metrics.csv files to uview format.

This script processes RCAEval dataset files: https://github.com/phamquiluan/RCAEval 
where all microservice metrics are mixed in a single metrics.csv file, 
and splits them into separate files for each service with train/test split,
creating a directory structure similar to uview artifacts.

Input structure:
  ~/RCAEval/data/RE2/RE2-OB/<service>_<failure>/2/metrics.csv

Output structure:
  ~/RCAEval/data_per_service/RE2/RE2-OB/<service>_<failure>/2/metrics/<service_name>/data_train.csv
  ~/RCAEval/data_per_service/RE2/RE2-OB/<service>_<failure>/2/metrics/<service_name>/data_test.csv
"""

import os
import sys
import pandas as pd
from pathlib import Path
from typing import Dict, List
import argparse

try:
    from tqdm import tqdm
except ImportError:
    # Fallback if tqdm is not available
    def tqdm(iterable, desc=None):
        return iterable


def extract_service_name(column: str) -> str:
    """
    Extract service name from column name.
    Service name is everything before the first underscore.
    
    Args:
        column: Column name (e.g., 'adservice_container-cpu-system-seconds-total')
    
    Returns:
        Service name (e.g., 'adservice')
    """
    if column == 'time' or column == 'timestamp':
        return 'timestamp'
    
    parts = column.split('_')
    if len(parts) > 0:
        return parts[0]
    return None


def group_columns_by_service(df: pd.DataFrame) -> Dict[str, List[str]]:
    """
    Group DataFrame columns by service name.
    
    Args:
        df: DataFrame with mixed service metrics
    
    Returns:
        Dictionary mapping service names to list of their column names
    """
    service_columns = {}
    
    for col in df.columns:
        service = extract_service_name(col)
        if service is None:
            continue
            
        if service not in service_columns:
            service_columns[service] = []
        service_columns[service].append(col)
    
    return service_columns


def convert_uview_to_rcaeval(input_dir: Path, output_file: Path, verbose: bool = False):
    """
    Convert uview format (per-service files) back to RCAEval format (single mixed file).
    
    Args:
        input_dir: Directory containing per-service subdirectories with data files
        output_file: Path to output metrics.csv file
        verbose: Print detailed progress information
    """
    if not input_dir.exists():
        print(f"Error: Input directory does not exist: {input_dir}")
        return
    
    if verbose:
        print(f"Converting from uview format: {input_dir}")
    
    # Find all service directories
    service_dirs = [d for d in input_dir.iterdir() if d.is_dir()]
    
    if len(service_dirs) == 0:
        print(f"Error: No service directories found in {input_dir}")
        return
    
    # Collect all dataframes
    service_dataframes = {}
    
    for service_dir in service_dirs:
        service_name = service_dir.name
        
        # Look for data files (prefer data.csv, then try data_train.csv + data_test.csv)
        data_file = service_dir / 'data.csv'
        train_file = service_dir / 'data_train.csv'
        test_file = service_dir / 'data_test.csv'
        
        if data_file.exists():
            # Single data file
            try:
                df = pd.read_csv(data_file)
                service_dataframes[service_name] = df
                if verbose:
                    print(f"  Loaded {service_name}: {len(df)} rows from {data_file.name}")
            except Exception as e:
                print(f"Error reading {data_file}: {e}")
                continue
        elif train_file.exists() and test_file.exists():
            # Concatenate train and test files
            try:
                train_df = pd.read_csv(train_file)
                test_df = pd.read_csv(test_file)
                df = pd.concat([train_df, test_df], ignore_index=True)
                service_dataframes[service_name] = df
                if verbose:
                    print(f"  Loaded {service_name}: {len(train_df)} train + {len(test_df)} test = {len(df)} rows")
            except Exception as e:
                print(f"Error reading {train_file} or {test_file}: {e}")
                continue
        else:
            if verbose:
                print(f"  Skipping {service_name}: no data files found")
            continue
    
    if len(service_dataframes) == 0:
        print("Error: No valid service data found")
        return
    
    # Merge all dataframes on timestamp
    merged_df = None
    timestamp_col = None
    
    for service_name, df in service_dataframes.items():
        # Rename 'timestamp' back to 'time' if needed
        if 'timestamp' in df.columns:
            timestamp_col = 'timestamp'
        elif 'time' in df.columns:
            timestamp_col = 'time'
        else:
            print(f"Error: No timestamp/time column found in {service_name}")
            continue
        
        # Rename all columns except timestamp to include service prefix
        columns_to_rename = {col: col if col == timestamp_col else f"{service_name}_{col}" 
                            for col in df.columns if col != timestamp_col}
        
        # For columns that already have the service prefix, don't add it again
        columns_to_rename = {}
        for col in df.columns:
            if col == timestamp_col:
                columns_to_rename[col] = col
            elif col.startswith(f"{service_name}_"):
                # Already has prefix
                columns_to_rename[col] = col
            else:
                # Add prefix
                columns_to_rename[col] = f"{service_name}_{col}"
        
        df_renamed = df.rename(columns=columns_to_rename)
        
        if merged_df is None:
            merged_df = df_renamed
        else:
            # Merge on timestamp
            merged_df = pd.merge(merged_df, df_renamed, on=timestamp_col, how='outer')
    
    # Rename timestamp back to time for RCAEval format
    if timestamp_col == 'timestamp':
        merged_df.rename(columns={'timestamp': 'time'}, inplace=True)
    
    # Sort by time
    merged_df.sort_values('time', inplace=True)
    
    # Create output directory if needed
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    # Save merged file
    merged_df.to_csv(output_file, index=False)
    
    if verbose:
        print(f"  Merged {len(service_dataframes)} services into {output_file}")
        print(f"  Output shape: {merged_df.shape[0]} rows, {merged_df.shape[1]} columns")


def convert_metrics_file(input_file: Path, output_dir: Path, train_size: int = None, verbose: bool = False):
    """
    Convert a single metrics.csv file into per-service files with train/test split.
    
    Args:
        input_file: Path to input metrics.csv file
        output_dir: Base output directory for converted files
        train_size: Number of rows to use for training dataset. If None, no split is performed.
        verbose: Print detailed progress information
    """
    if not input_file.exists():
        print(f"Error: Input file does not exist: {input_file}")
        return
    
    if verbose:
        print(f"Processing: {input_file}")
    
    # Read the CSV file
    try:
        df = pd.read_csv(input_file)
    except Exception as e:
        print(f"Error reading {input_file}: {e}")
        return
    
    # Rename 'time' column to 'timestamp'
    if 'time' in df.columns:
        df.rename(columns={'time': 'timestamp'}, inplace=True)
    
    # Group columns by service
    service_columns = group_columns_by_service(df)
    
    # Remove 'timestamp' from service columns dict as it will be added to all services
    timestamp_col = service_columns.pop('timestamp', None)
    
    if verbose:
        print(f"  Found {len(service_columns)} services: {', '.join(sorted(service_columns.keys()))}")
        if train_size is not None:
            print(f"  Train size: {train_size} rows, Test size: {len(df) - train_size} rows")
    
    # Create output directory for each service and save data
    for service_name, columns in service_columns.items():
        # Create service directory
        service_dir = output_dir / service_name
        service_dir.mkdir(parents=True, exist_ok=True)
        
        # Select columns for this service (include timestamp column)
        service_df = df[['timestamp'] + columns].copy()
        
        # Split into train and test if train_size is specified
        if train_size is not None:
            if train_size > len(service_df):
                print(f"Warning: train_size ({train_size}) is larger than dataset size ({len(service_df)})")
                train_df = service_df
                test_df = pd.DataFrame(columns=service_df.columns)
            else:
                train_df = service_df.iloc[:train_size].copy()
                test_df = service_df.iloc[train_size:].copy()
            
            # Save train and test files
            train_file = service_dir / 'data_train.csv'
            test_file = service_dir / 'data_test.csv'
            
            train_df.to_csv(train_file, index=False)
            test_df.to_csv(test_file, index=False)
            
            if verbose:
                print(f"    {service_name}: {len(columns)} metrics -> {train_file} ({len(train_df)} rows), {test_file} ({len(test_df)} rows)")
        else:
            # Save single file without split
            output_file = service_dir / 'data.csv'
            service_df.to_csv(output_file, index=False)
            
            if verbose:
                print(f"    {service_name}: {len(columns)} metrics -> {output_file}")


def process_directory_tree(input_base: Path, output_base: Path, train_size: int = None, verbose: bool = False, reverse: bool = False):
    """
    Process entire directory tree of RCAEval data or uview data.
    
    Args:
        input_base: Base input directory
        output_base: Base output directory
        train_size: Number of rows to use for training dataset. If None, no split is performed.
        verbose: Print detailed progress information
        reverse: If True, convert from uview format to RCAEval format
    """
    if reverse:
        # Convert from uview format to RCAEval format
        # Find all directories that contain service subdirectories
        metrics_dirs = []
        
        # Look for directories containing service subdirectories with data files
        for root, dirs, files in os.walk(input_base):
            root_path = Path(root)
            # Check if this directory contains service directories with data files
            has_services = False
            for d in dirs:
                service_dir = root_path / d
                if (service_dir / 'data.csv').exists() or \
                   ((service_dir / 'data_train.csv').exists() and (service_dir / 'data_test.csv').exists()):
                    has_services = True
                    break
            
            if has_services:
                metrics_dirs.append(root_path)
        
        if len(metrics_dirs) == 0:
            print(f"No uview format directories found in {input_base}")
            return
        
        print(f"Found {len(metrics_dirs)} uview format directories to process")
        
        # Process each directory
        for metrics_dir in tqdm(metrics_dirs, desc="Processing directories"):
            # Get relative path from input base
            rel_path = metrics_dir.relative_to(input_base)
            
            # Create output directory
            output_dir = output_base / rel_path.parent
            output_dir.mkdir(parents=True, exist_ok=True)
            
            # Output file
            output_file = output_dir / 'metrics.csv'
            
            # Convert
            convert_uview_to_rcaeval(metrics_dir, output_file, verbose=verbose)
    else:
        # Convert from RCAEval format to uview format
        # Find all metrics.csv files
        metrics_files = list(input_base.rglob('metrics.csv'))
        
        if len(metrics_files) == 0:
            print(f"No metrics.csv files found in {input_base}")
            return
        
        print(f"Found {len(metrics_files)} metrics.csv files to process")
        
        # Process each file
        for metrics_file in tqdm(metrics_files, desc="Processing files"):
            # Get relative path from input base
            rel_path = metrics_file.relative_to(input_base)
            
            # Remove 'metrics.csv' from the path to get the directory structure
            rel_dir = rel_path.parent
            
            # Create output directory: add 'metrics' subdirectory
            output_dir = output_base / rel_dir / 'metrics'
            
            # Process the file
            convert_metrics_file(metrics_file, output_dir, train_size=train_size, verbose=verbose)


def main():
    parser = argparse.ArgumentParser(
        description='Convert between RCAEval and uview metric file formats',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Convert RCAEval to uview format with train/test split
  %(prog)s ~/RCAEval/data/RE2/RE2-OB ~/RCAEval/data_per_service/RE2/RE2-OB -s 100
  
  # Convert uview format back to RCAEval format
  %(prog)s --reverse ~/RCAEval/data_per_service/RE2/RE2-OB ~/RCAEval/data_reconstructed/RE2/RE2-OB
  
  # Process single file (RCAEval to uview)
  %(prog)s -f ~/RCAEval/data/RE2/RE2-OB/checkoutservice_mem/2/metrics.csv \\
           -o ~/RCAEval/data_per_service/RE2/RE2-OB/checkoutservice_mem/2/metrics \\
           -s 100
  
  # Process single directory (uview to RCAEval)
  %(prog)s --reverse \\
           -f ~/RCAEval/data_per_service/RE2/RE2-OB/checkoutservice_mem/2/metrics \\
           -o ~/RCAEval/data_reconstructed/RE2/RE2-OB/checkoutservice_mem/2/metrics.csv
        """
    )
    
    parser.add_argument(
        'input_path',
        type=str,
        nargs='?',
        help='Input directory or file path'
    )
    
    parser.add_argument(
        'output_path',
        type=str,
        nargs='?',
        help='Output directory or file path'
    )
    
    parser.add_argument(
        '-f', '--file',
        type=str,
        help='Process a single file/directory: metrics.csv file for forward conversion, or metrics directory for reverse conversion'
    )
    
    parser.add_argument(
        '-o', '--output',
        type=str,
        help='Output directory/file for single file mode'
    )
    
    parser.add_argument(
        '-s', '--train-size',
        type=int,
        default=None,
        help='Number of rows to use for training dataset. Remaining rows will be used for test dataset. Only used in forward conversion.'
    )
    
    parser.add_argument(
        '-r', '--reverse',
        action='store_true',
        help='Reverse mode: convert from uview format back to RCAEval format'
    )
    
    parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Print verbose output'
    )
    
    args = parser.parse_args()
    
    # Single file/directory mode
    if args.file:
        if not args.output:
            print("Error: --output is required when using --file")
            sys.exit(1)
        
        input_path = Path(args.file).expanduser()
        output_path = Path(args.output).expanduser()
        
        if args.reverse:
            # Convert from uview format to RCAEval format
            if not input_path.is_dir():
                print(f"Error: In reverse mode, input must be a directory containing service subdirectories")
                sys.exit(1)
            convert_uview_to_rcaeval(input_path, output_path, verbose=args.verbose)
        else:
            # Convert from RCAEval format to uview format
            if not input_path.is_file():
                print(f"Error: In forward mode, input must be a metrics.csv file")
                sys.exit(1)
            convert_metrics_file(input_path, output_path, train_size=args.train_size, verbose=args.verbose)
    
    # Directory mode
    elif args.input_path and args.output_path:
        input_base = Path(args.input_path).expanduser()
        output_base = Path(args.output_path).expanduser()
        
        if not input_base.exists():
            print(f"Error: Input path does not exist: {input_base}")
            sys.exit(1)
        
        process_directory_tree(input_base, output_base, train_size=args.train_size, verbose=args.verbose, reverse=args.reverse)
    
    else:
        parser.print_help()
        sys.exit(1)
    
    print("Done!")


if __name__ == '__main__':
    main()
