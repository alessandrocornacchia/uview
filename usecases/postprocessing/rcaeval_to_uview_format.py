#!/usr/bin/env python3
"""
Script to decompose mixed metrics.csv files into per-service CSV files.

This script processes RCAEval dataset files: https://github.com/phamquiluan/RCAEval 
where all microservice metrics are mixed in a single metrics.csv file, 
and splits them into separate data.csv files for each service, 
creating a directory structure similar to uview artifacts.

Input structure:
  ~/RCAEval/data/RE2/RE2-OB/<service>_<failure>/2/metrics.csv

Output structure:
  ~/RCAEval/data_per_service/RE2/RE2-OB/<service>_<failure>/2/metrics/<service_name>/data.csv
"""

import os
import sys
import pandas as pd
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import argparse

try:
    from tqdm import tqdm
except ImportError:
    # Fallback if tqdm is not available
    def tqdm(iterable, desc=None):
        return iterable


# Environment variable for custom output filenames
# Format: "single,train,test" (e.g., "data.csv,data_train.csv,data_test_labeled.csv")
OUTPUT_FILES_ENV = 'RCAEVAL_OUTPUT_FILES'

def get_output_filenames() -> Tuple[str, str, str]:
    """
    Get output filenames from environment variable or use defaults.
    
    Returns:
        Tuple of (single_file, train_file, test_file)
    """
    env_value = os.environ.get(OUTPUT_FILES_ENV)
    
    if env_value:
        parts = env_value.split(',')
        if len(parts) == 3:
            return tuple(parts)
        else:
            print(f"Warning: {OUTPUT_FILES_ENV} should have format 'single,train,test'. Using defaults.")
    
    return ('data.csv', 'data_train.csv', 'data_test_labeled.csv')


def read_injection_time(metrics_file_dir: Path) -> Optional[float]:
    """
    Read fault injection timestamp from inject_time.txt in the same directory as metrics.csv.
    
    Args:
        metrics_file_dir: Directory containing metrics.csv
    
    Returns:
        Injection timestamp as float, or None if file not found
    """
    inject_time_file = metrics_file_dir / 'inject_time.txt'
    
    if not inject_time_file.exists():
        return None
    
    try:
        with open(inject_time_file, 'r') as f:
            content = f.read().strip()
            return float(content)
    except (ValueError, IOError) as e:
        print(f"Warning: Could not read injection time from {inject_time_file}: {e}")
        return None


def extract_service_name(column: str) -> str:
    """
    Extract service name from column name.
    Service name is everything before the first underscore.
    
    Args:
        column: Column name (e.g., 'adservice_container-cpu-system-seconds-total')
    
    Returns:
        Service name (e.g., 'adservice')
    """
    if column == 'time':
        return 'time'
    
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


def decompose_metrics_file(input_file: Path, output_dir: Path, train_size: int = None, verbose: bool = False):
    """
    Decompose a single metrics.csv file into per-service files.
    
    Args:
        input_file: Path to input metrics.csv file
        output_dir: Base output directory for decomposed files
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
    
    # Read injection time for labeling
    injection_time = read_injection_time(input_file.parent)
    if injection_time is not None and verbose:
        print(f"  Fault injection time: {injection_time}")
    
    # Group columns by service
    service_columns = group_columns_by_service(df)
    
    # Remove 'timestamp' from service columns dict as it will be added to all services
    timestamp_col = service_columns.pop('timestamp', None)
    
    if verbose:
        print(f"  Found {len(service_columns)} services: {', '.join(sorted(service_columns.keys()))}")
        if train_size is not None:
            print(f"  Train size: {train_size} rows, Test size: {len(df) - train_size} rows")
        else:
            print(f"  ⚠️ No train/test split will be performed")
    
    # Get filenames from environment or defaults
    single_file, train_file, test_file = get_output_filenames()
    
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
            
            # Add label column to test data if injection time is available
            if injection_time is not None:
                test_df['label'] = (test_df['timestamp'] >= injection_time).astype(int)
                if verbose:
                    anomaly_count = test_df['label'].sum()
                    print(f"    {service_name}: Added labels - {anomaly_count}/{len(test_df)} anomalous samples")
            
            # Save train and test files
            train_output = service_dir / train_file
            test_output = service_dir / test_file
            
            train_df.to_csv(train_output, index=False)
            test_df.to_csv(test_output, index=False)
            
            if verbose:
                print(f"    {service_name}: {len(columns)} metrics -> {train_output} ({len(train_df)} rows), {test_output} ({len(test_df)} rows)")
        else:
            # Save single file without split
            # Add label column if injection time is available
            if injection_time is not None:
                service_df['label'] = (service_df['timestamp'] >= injection_time).astype(int)
            
            output_file = service_dir / single_file
            service_df.to_csv(output_file, index=False)
            
            if verbose:
                print(f"    {service_name}: {len(columns)} metrics -> {output_file}")


def process_directory_tree(input_base: Path, output_base: Path, train_size: int = None, verbose: bool = False):
    """
    Process entire directory tree of RCAEval data.
    
    Args:
        input_base: Base input directory (e.g., ~/RCAEval/data/RE2/RE2-OB)
        output_base: Base output directory (e.g., ~/RCAEval/data_per_service/RE2/RE2-OB)
        train_size: Number of rows to use for training dataset. If None, no split is performed.
        verbose: Print detailed progress information
    """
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
        decompose_metrics_file(metrics_file, output_dir, train_size=train_size, verbose=verbose)


def main():
    parser = argparse.ArgumentParser(
        description='Convert RCAEval metrics.csv files to uview format with per-service split and automatic labeling',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Process single experiment with train/test split
  %(prog)s ~/RCAEval/data/RE2/RE2-OB ~/RCAEval/data_per_service/RE2/RE2-OB -s 100
  
  # Process specific failure case
  %(prog)s ~/RCAEval/data/RE2/RE2-OB/checkoutservice_mem ~/RCAEval/data_per_service/RE2/RE2-OB/checkoutservice_mem -s 100
  
  # Process single metrics file
  %(prog)s -f ~/RCAEval/data/RE2/RE2-OB/checkoutservice_mem/2/metrics.csv \\
           -o ~/RCAEval/data_per_service/RE2/RE2-OB/checkoutservice_mem/2/metrics \\
           -s 100

Environment Variables:
  RCAEVAL_OUTPUT_FILES  Custom output filenames (format: "single,train,test")
                        Default: "data.csv,data_train.csv,data_test_labeled.csv"
                        Example: export RCAEVAL_OUTPUT_FILES="full.csv,train.csv,test.csv"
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
        help='Output directory path'
    )
    
    parser.add_argument(
        '-f', '--file',
        type=str,
        help='Process a single metrics.csv file'
    )
    
    parser.add_argument(
        '-o', '--output',
        type=str,
        help='Output directory for single file mode'
    )
    
    parser.add_argument(
        '-s', '--train-size',
        type=int,
        default=None,
        help='Number of rows to use for training dataset. Remaining rows will be used for test dataset.'
    )
    
    parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Print verbose output'
    )
    
    args = parser.parse_args()
    
    # Single file mode
    if args.file:
        if not args.output:
            print("Error: --output is required when using --file")
            sys.exit(1)
        
        input_file = Path(args.file).expanduser()
        output_dir = Path(args.output).expanduser()
        
        decompose_metrics_file(input_file, output_dir, train_size=args.train_size, verbose=args.verbose)
    
    # Directory mode
    elif args.input_path and args.output_path:
        input_base = Path(args.input_path).expanduser()
        output_base = Path(args.output_path).expanduser()
        
        if not input_base.exists():
            print(f"Error: Input path does not exist: {input_base}")
            sys.exit(1)
        
        process_directory_tree(input_base, output_base, train_size=args.train_size, verbose=args.verbose)
    
    else:
        parser.print_help()
        sys.exit(1)
    
    print("Done!")


if __name__ == '__main__':
    main()
