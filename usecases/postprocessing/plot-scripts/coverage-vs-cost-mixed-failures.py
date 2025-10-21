### NOTE This script was used to plot
# data for the NSDI 25 submission for death start bench workload with mixed failure type

""" 
    Reads file frontend_detector_sampled.csv.gz which contains sampled traces after sampling
    the test dataset with uView.
    frontend_detector_sampled.csv.gz is created by sketch_tracer.py script. It contains a column for each
    detector with True/False if the trace was sampled when uView is run with that detector. 
    Assume that sketch_tracer.py has been run before this script.
    
"""

#%%
import os, sys; 
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
from utils import load_traces, mysavefig, preprocess_traces
from utils import compute_trace_statistics_on_training
import platform
import numpy as np
from pathlib import Path
from dotenv import load_dotenv
import argparse

# from globals import *

def extract_param_from_file_name(label, param):
        " Reads filename where parameters are separated by _ and returns values"
        l = label.split('_')
        for li in l:
            if li.startswith(param):
                return li.split(param)[1]
        return None


def parse_args():
    parser = argparse.ArgumentParser(description='Compute coverage and overhead for multiple detectors')
    parser.add_argument('-d', '--detectors', type=str, nargs='+', 
                       default=['fdsketch'],
                       help='List of detectors to analyze (e.g., fdsketch pca knn)')
    parser.add_argument('--savefig', action='store_true', default=False,
                       help='Save figures to disk')
    parser.add_argument('--exp-id', '-e', type=str, required=True,
                        help='Experiment ID (folder name under experiments/)')
    return parser.parse_args()


args = parse_args()
DETECTORS = args.detectors
savefig = args.savefig

per_operation_thresh = '3-sigma' #, '95th'  # change to None to use static threshold of 200ms
legend = False

# path to the artifacts folders we want to analyze
experiments = {
    # 'all' : '14Sept0950',
    # 'DSBHotel' : Path(os.getenv('HOME', '/home/cornaca') + '/uview/usecases/experiments/DSBHotel').absolute(),
    'OnlineBoutique' : Path(os.getenv('HOME', '/home/cornaca') + f'/uview/usecases/experiments/{args.exp_id}').absolute(),
    # 'OnlineBoutiqueCPU' : Path(os.getenv('HOME', '/home/cornaca') + '/uview/usecases/experiments/online-boutique-cpu-det-validation').absolute()
    # 'all' : Path(os.getenv('HOME', '/home/cornaca') + '/uview/usecases/experiments/NSDI26').absolute()
    # 'all' : Path(os.getenv('HOME', '/home/cornaca') + '/uview/usecases/experiments/NSDI26').absolute()
    # 'cpu' :         'VAE-SockShop-CPU',
    # 'memory' :      'VAE-SockShop-memory',
    # 'redis' :       'VAE-SockShop-redis',
}

# was "best_config"
SKETCH_NAME = 'fdsketch'
SKETCH_NAME = "best_config" 

# was "_sketch_sampled.csv.gz"
SAMPLED_TRACE_SUFFIX = '_detector_sampled.csv.gz'
# SAMPLED_TRACE_SUFFIX = "_sketch_sampled.csv.gz"

# filter who to plot (will be extended with DETECTORS)
PLOT_ONLY = ['head_5', 'head_20', 'oracle'] + DETECTORS

print(f"\n{'='*60}")
print(f"Coverage vs Cost Analysis")
print(f"{'='*60}")
print(f"Detectors: {', '.join(DETECTORS)}")
print(f"Plot only: {', '.join(PLOT_ONLY)}")
print(f"{'='*60}\n")

#else:
#    experiments = {
#        'generic' : 'EXPERIMENT_ID'
#    }

#%% Plot cost vs coverage scatterplot for all parameters

all_exp_df = []
for exp, EXPERIMENT_ID in experiments.items():
    
    # TODO after computing trace thresholds and GT should go loop for different classification algorithms, only thing that changes is the dataset with sampled traces
    # also the pat specific to the sketch must be ran only if sketch is used.
    print('\n===============================')
    print(f'Using dataset {EXPERIMENT_ID}')
    
    # load environment variables from the experiment folder
    dotenv_path = Path(f'{EXPERIMENT_ID}/.env')
    if not dotenv_path.exists():
        print(f"⚠️ .env file not found at {dotenv_path}. Trying continue with default values.")
    else:
        print(f'Loading environment variables from {dotenv_path}')
        load_dotenv(str(dotenv_path), override=True)

    frontend =  os.getenv('FRONTEND_SVC_NAME', 'frontend')
    
    print(f'Assuming frontend service is called {frontend}')

    # frontend = "frontend" if "sockshop" in EXPERIMENT_ID.lower() else os.getenv('FRONTEND_SVC_NAME', 'frontend')

    resdir = f'{EXPERIMENT_ID}/results/'
    tracedir = f'{EXPERIMENT_ID}/traces/'
    
    print(f'Loading traces from {tracedir}/{frontend}{SAMPLED_TRACE_SUFFIX}')

    res = pd.read_csv(f'{tracedir}/{frontend}{SAMPLED_TRACE_SUFFIX}', 
                        compression='gzip', 
                        parse_dates=['startTime', 'endTime'],
                        index_col='startTime')
    
    if res.empty:
        print("⚠️ No traces sampled by the sketch!")

    # oracle is if we hold sampling when we have introduced anomalies 
    res.rename(columns={'label': 'oracle'}, inplace=True)   
    res['oracle'] = res['oracle'].astype('bool')

    # remove /_healthz
    res = res[res['operation'] != '/_healthz']
    

    if per_operation_thresh is not None:
        
        print('Computing thresholds for anomalous traces')
        compute_trace_statistics_on_training(f'{tracedir}/{frontend}.csv.gz', tracedir)

        # use 3-sigma to classify ground truth traces
        thresholds = pd.read_csv(os.path.join(tracedir, f'traces_{per_operation_thresh}.csv')).set_index('operation')
        
        # drop row with index /_healthz
        if '/_healthz' in thresholds.index:
            thresholds = thresholds.drop(index='/_healthz')
        
        
        print(f"Using per-operation thresholds for faulty traces: {per_operation_thresh}")
        print("Thresholds (s)")
        print(thresholds)
        print("Operations in traces:", set(thresholds.index))

        # exclude from res operations for which we do not have thresholds
        operations_without_threshold = set(res['operation']) - set(thresholds.index)
                
        if len(operations_without_threshold) > 0:
            print("Operations not in training set:", operations_without_threshold, "skipping them.")
        
        res = res[res['operation'].isin(thresholds.index)]
        
        # determine faulty traces: those violating SLOs defined as 3-sigma above mean per operation or with rpc errors
        res['faulty'] = res.apply(
            lambda x: (x['duration-ms'] > thresholds.loc[x['operation']].iloc[0]) | x['rpcErrors'], 
            axis=1
        )
        
        print(f"Number of faulty traces: {res['faulty'].sum()} out of {len(res)}")
        
    else:
        th = 200
        res['faulty'] = (res['duration-ms'] > th) | res['rpcErrors']



    Nfaulty = res['faulty'].sum()
    Nerr = res['rpcErrors'].sum()

    # Dynamically detect columns: head_*, oracle, and detector columns
    available_cols = res.columns.tolist()
    
    # Filter columns based on what's available in the dataframe
    cols = []
    for col in available_cols:
        if (col.startswith('head') or 
            col.startswith('k') or 
            col == 'oracle' or 
            col in DETECTORS):
            cols.append(col)
    
    print(f"{len(cols)} configurations to plot")

    # faultydf = res.where(res['faulty'])
    # normaldf = res.where(res['faulty'] == False)
    
    # coverage (num faulty collected)
    coverage = res[res['faulty']][cols].sum()
    # coverage = faultydf[cols].sum()
    # overhead (num collected)
    num_sampled = res[cols].sum()
    #res[cols].sum()
    overhead = res.query("faulty == False")[cols].sum()
    data = pd.DataFrame({'coverage': coverage, 'overhead': overhead}).reset_index()
    data['type'] = data['index'].apply(lambda x: x.split('_')[0])

    # normalize in absolute terms
    data['overhead_norm'] = 100 * data['overhead'] / len(res)
    data['coverage_norm'] = 100 * data['coverage'] / Nfaulty
    data['fp_2_sampled_ratio'] = data['overhead'] / num_sampled

    data['k'] = data['index'].apply(lambda x: extract_param_from_file_name(x, 'k'))
    data['l'] = data['index'].apply(lambda x: extract_param_from_file_name(x, 'l'))
    data['eta'] = data['index'].apply(lambda x: extract_param_from_file_name(x, 'eta'))
    data['t'] = data['index'].apply(lambda x: extract_param_from_file_name(x, 't'))
    data['legend'] = data['index'].apply(lambda x: '_'.join(x.split('_')[:-1]))
    #data['t'] = data['t']

    etas = data['eta'].dropna().unique()
    if len(etas) > 0:
        etas_num = np.array([float(e) / (10 ** (len(e)-1)) for e in etas])
    else:
        print("⚠️  No eta values found in data, defaulting to ['0.1', '0.01', '0.0']")
        etas = np.array(['0.1', '0.01', '0.0'])
        etas_num = np.array([0.1, 0.01, 0])

    
    # etas = np.array(['0.01', '0.0'])
    # etas_num = np.array([0.01, 0])

    # idx = np.argsort(etas_num)
    # etas = etas[idx]
    # etas_num = etas_num[idx]
    # sizes = np.arange(len(etas), 0, -1) * 100
    eta_colors = sns.color_palette("viridis", len(etas))
    # reverse eta colors list
    eta_colors = eta_colors[::-1]

    # ----- plot
    fig = plt.figure(dpi=300, figsize=(2,1.5))

    # plot all etas configurations (only for FDSketch)
    for i in range(len(etas)):

        print(f"Plotting eta={etas[i]} ({eta_colors[i]})")
        eta_data = data[data['eta'] == etas[i]]
        
        if not eta_data.empty:

            ax = sns.scatterplot(
                data=eta_data, 
                x='coverage_norm', 
                y='overhead_norm', 
                #hue='legend',
                #style='k',
                alpha=0.4,
                color=eta_colors[i],
                edgecolor='none',
                markers=True, 
                ax=plt.gca(),
                legend=i==0,
                s=40,
                )

    # plot the oracle
    if 'oracle' in PLOT_ONLY:
        sns.scatterplot(
            data=data[data['index'] == 'oracle'],
            x='coverage_norm',
            y='overhead_norm',
            color='black',
            label='use ground truth',
            markers=True,
            # empty marker
            marker='d',
            edgecolor='black',
            facecolor='black',
            linewidth=1.5,
            ax=plt.gca(),
            s=20)

    
    # Plot all detectors with different markers
    detector_markers = ['o', '*', 'x', '^', 'v', '<', '>', 'p', 'h', 'D']
    detector_colors = ['red', 'orange', 'purple', 'pink', 'orange', 'brown', 'pink', 'gray', 'olive', 'cyan']
    
    for idx, detector in enumerate(DETECTORS):
        if detector in data['index'].values:
            marker = detector_markers[idx % len(detector_markers)]
            color = detector_colors[idx % len(detector_colors)]
            
            sns.scatterplot(
                data=data[data['index'] == detector],
                x='coverage_norm',
                y='overhead_norm',
                markers=True,
                marker=marker,
                edgecolor='none',
                color=color,
                linewidth=1.5,
                ax=plt.gca(),
                s=20,
                label=detector)

    plt.legend(loc='upper left', fontsize=8, ncol=1, frameon=False)

    #plt.legend(bbox_to_anchor=(1.05, 1.05), loc=2, fontsize=8, ncol=1)
    if legend:
        plt.legend([f'$\\eta={e:g}$' for e in etas_num], loc='upper left', fontsize=6)

    #plt.ylabel('False Positive [%]')
    plt.ylabel("Sampled [%]")
    plt.xlabel("Fault Coverage [%]")
    plt.grid(ls="-", alpha=0.4)
    plt.xlim([0,100])
    plt.ylim([0,100])

    ax = plt.gca()

    # reduce axis line thickness
    # reduce thickness of the axis
    for axis in ['top','bottom','left','right']:
        ax.spines[axis].set_linewidth(0.5)

    # reduce thickness of the ticks
    ax.xaxis.set_tick_params(width=0.7)
    ax.yaxis.set_tick_params(width=0.7)
    
    ax.tick_params(axis='y', direction='in')
    ax.tick_params(axis='x', direction='in')

    if savefig:
        name = f'cost_vs_coverage_all_detectors-{exp}-uview_vs_fixed'
        if not per_operation_thresh:
            name = name + f'_fth{th}'
        mysavefig(resdir + name, bbox_inches='tight', pad_inches=0)
    else:
        plt.show()

    #plt.title(f'# faulty={Nfaulty}, # error={Nerr}')
    
    
    
    # here we filter only the algorithms we want to plot, for all experiments
    idx = PLOT_ONLY
    dff = []
    for i in idx:
        matching_data = data.query(f'index == "{i}"')
        if not matching_data.empty:
            dff.append(matching_data)
    
    if dff:
        all_exp_df.append(pd.concat(dff))
        all_exp_df[-1]['experiment'] = exp


# Aggregate results across all experiments
if all_exp_df:
    res = pd.concat(all_exp_df)

    #res.legend = 2* ['head-1%', 'head-20%', 'w/microview']
    res['legend'] = res[['index', 'experiment']].apply(lambda x: x['index'].replace('_', '-') + ', ' + x['experiment'], axis=1)

    res['algorithm'] = res['index'].apply(lambda x: x.replace('_', '-'))
    
    # Map detector names to display names
    detector_display_names = {
        'fdsketch': '$\mu$View',
        'best-config': '$\mu$View',
        'pca': 'PCA',
        'knn': '1-NN',
        'lof': 'LOF',
        'ocsvm': 'One-Class SVM',
        'gmm': 'GMM',
        'vae': 'VAE'
    }
    
    res['algorithm'] = res['algorithm'].apply(
        lambda x: detector_display_names.get(x, x.upper() if len(x) <= 4 else x.title())
    )

    # dump to csv
    columns = ['experiment', 'algorithm', 'coverage_norm', 'overhead_norm', 'coverage', 'overhead', 'fp_2_sampled_ratio']
    output_file = resdir + 'coverage-overhead.csv'
    print(f'\n{"="*60}')
    print(f'Saving coverage/overhead statistics to {output_file}')
    print(f'{"="*60}')
    res[columns].to_csv(output_file, index=False)
    
    # Print summary statistics
    print("\nSummary Statistics:")
    print(res[columns].to_string(index=False))
    print(f'\n{"="*60}\n')
else:
    print("⚠️ No data collected for any detector")


sys.exit(0)




#%%

################### Can run interactively avoiding re-computing above  #################

# Below is debug only code 
# - quickly plots coverage and overhead barplots with seaborn (different style than NSDI paper)
# - plots intersections of collected traces sets (debug only)

savefig = False

pal = sns.color_palette("muted")
fig, ax = plt.subplots(1,2, dpi=1200, figsize=(5,2))

# plot histograms of coverage and overhead with seaborn (not NSDI paper style)
sns.barplot(res, 
            x='experiment', 
            y='coverage_norm', 
            hue='algorithm', 
            ax=ax[0],
            palette=pal,
            edgecolor='black',
            width=0.5)
ax[0].legend([], [], frameon=False)
ax[0].set_ylim([0,100])
ax[0].grid(linestyle=':', c='black', alpha=0.4)
ax[0].set_xlabel('')
ax[0].set_ylabel('Coverage [%]')
# put legend on top
plt.figlegend(bbox_to_anchor=(0.05, 1.12), loc=2, ncol=4)
#plt.show()
#mysavefig('./coverage', bbox_inches='tight')

#plt.figure(dpi=300, figsize=(4,2.5))
sns.barplot(res, x='experiment', 
            y='overhead_norm', hue='algorithm', ax=ax[1],
            edgecolor='black', palette=pal, width=0.5)

ax[1].set_ylim([0,100])
ax[1].legend([], [], frameon=False)
ax[1].set_xlabel('')
ax[1].set_ylabel('Overhead [%]')
ax[1].grid(linestyle=':', c='black', alpha=0.4)
#plt.legend(bbox_to_anchor=(-0.05, 1.15), loc=2, fontsize=7, ncol=4)
fig.tight_layout()
if savefig:
    mysavefig(plotdir + 'coverage-overhead', bbox_inches='tight')
plt.show()

#%% Plot intersections vs operation (debug only)

SKETCH_NAME = 'fdsketch' # was best_config

plt.figure(figsize=(6,3))
available_plot_cols = [col for col in ['faulty', SKETCH_NAME, 'oracle'] if col in res.columns]
res.groupby(by='operation')[available_plot_cols].sum().plot.bar(ax=plt.gca(),rot=10)
plt.ylabel('# collected')
if savefig:
    name = f'collected-traces-by-op'
    if not per_operation_thresh:
        name = name + f'_fth{th}'
    mysavefig(resdir + name, bbox_inches='tight')
else:
    plt.show()

Normalizer = faultydf[['traceID', 'operation']].dropna().groupby(by='operation').count()
oracle_and_faulty = res.query('(faulty == True) & (oracle == True)').groupby(by='operation')[['traceID']].count().rename(columns={'traceID': 'oracle & gt'})

if SKETCH_NAME in res.columns:
    optimal_and_faulty = res.query(f'(faulty == True) & ({SKETCH_NAME} == True)').groupby(by='operation')[['traceID']].count().rename(columns={'traceID': f'{SKETCH_NAME} & gt'})
    oracle_and_optimal = res.query(f'(oracle == True) & ({SKETCH_NAME} == True)').groupby(by='operation')[['traceID']].count().rename(columns={'traceID': f'{SKETCH_NAME} & oracle'})

    # normalization
    oracle_and_faulty = oracle_and_faulty.div(Normalizer.traceID, axis=0)
    optimal_and_faulty = optimal_and_faulty.div(Normalizer.traceID, axis=0)
    Normalizer = res.where(res['oracle'])[['traceID', 'operation']]\
                    .dropna()\
                    .groupby(by='operation')\
                    .count()
    oracle_and_optimal = oracle_and_optimal.div(Normalizer.traceID, axis=0)

    joined = oracle_and_faulty.join(optimal_and_faulty, how='left')\
                     .join(oracle_and_optimal, how='left')
    plt.figure(figsize=(6,3))
    joined.plot.bar(rot=10,ax=plt.gca())
    plt.title('Intersection of collected trace sets')
    plt.legend(ncols=3)
    plt.ylim(0,1.2)
    plt.ylabel('| intersection | / | 2nd set |')
    if savefig:
        name = f'intersections-by-op'
        if not per_operation_thresh:
            name = name + f'_fth{th}'
        mysavefig(resdir + name, bbox_inches='tight')
    else:
        plt.show()

