"""
Given a service name and a the directory with the metrics csv files, plot all metrics
in timeseries format and save the plots to a visualize directory.
"""


import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import os
from timeit import default_timer as timer
import argparse


if __name__ == "__main__":
    
    args = argparse.ArgumentParser()
    args.add_argument("--service", "-s", type=str, help="Service name", required=True)
    args.add_argument("--dir", "-d", type=str, help="Working directory", default=".")
    args.add_argument("--debug", action='store_true', help="Debug mode")
    
    args = args.parse_args()

    SERVICE = args.service
    basedir = args.dir
    workdir = os.path.join(args.dir, 'metrics')
    save_to_disk = os.path.join(args.dir, 'results', 'fdsketch')
    debug = args.debug
    

# parameters
TRAIN_FILE = f'{workdir}/{SERVICE}/data_train.csv'
TEST_FILE = f"{workdir}/{SERVICE}/data_test_labeled.csv"

# load train dataset
df_train = pd.read_csv(TRAIN_FILE, index_col='timestamp', parse_dates=['timestamp'])
# load test dataset
df_test = pd.read_csv(TEST_FILE, index_col='timestamp', parse_dates=['timestamp'])


# Create visualize directory
visualize_dir = os.path.join(workdir, SERVICE, 'visualize')
if not os.path.exists(visualize_dir):
    os.makedirs(visualize_dir)

# Get all value columns
value_cols = [col for col in df_test.columns if col.startswith('value')]

print(f'Plotting {len(value_cols)} metrics to {visualize_dir}')

for col in value_cols:
    
    # Extract metric ID from column name (e.g., 'value_13' -> '13')
    if "_" not in col:
        metric_id = 0
    else:        
        metric_id = col.split('_')[1]
    
    # Plot test data
    fig = plt.figure(figsize=(12, 4))
    df_test.plot.line(
        y=col, 
        label=f'metric {metric_id}',
        style=':',
        ax=plt.gca())
    plt.legend()
    plt.xlabel('Timestamp')
    plt.ylabel('Value')
    plt.title(f'Test - Metric {metric_id}')
    output_path = os.path.join(visualize_dir, f'metric-{metric_id}-value-test.png')
    plt.savefig(output_path, bbox_inches='tight')
    plt.close()

    # Plot train data
    fig = plt.figure(figsize=(12, 4))
    df_train.plot.line(
        y=col, 
        label=f'metric {metric_id}',
        style='r:',
        ax=plt.gca())
    plt.legend()
    plt.xlabel('Timestamp')
    plt.ylabel('Value')
    plt.title(f'Train - Metric {metric_id}')
    output_path = os.path.join(visualize_dir, f'metric-{metric_id}-value-train.png')
    plt.savefig(output_path, bbox_inches='tight')
    plt.close()

