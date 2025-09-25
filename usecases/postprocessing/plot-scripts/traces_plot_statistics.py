#%%
from pathlib import Path
import os, sys; 
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import pandas as pd
import matplotlib.pyplot as plt
from utils import load_traces, mysavefig, preprocess_traces, filter_training_traces, compute_trace_statistics_on_training, filter_test_traces
import seaborn as sns

# from globals import *

experiment_id = "online-boutique"
experiment_folder = Path(os.getenv('HOME', '/home/cornaca') + f'/uview/usecases/experiments/{experiment_id}').absolute()
saveplot = True
download = False
################

def myplot(figname, save=True):
    if not save:
        plt.show()
    else:
        mysavefig(resdir + figname, bbox_inches='tight')




if download:    
    
    # download tarces now
    
    from datacollection.jaeger_traces import download
    from prometheus_api_client.utils import parse_datetime
    import datetime
    end_time = parse_datetime('2023-08-01 15:52:00 UTC+2')
    start_time = end_time - datetime.timedelta(minutes=2)
    query_params = {
        "service" : 'frontend',
        #"operation" : args.operation,
        "start" : int(start_time.timestamp() * 1000000),
        "end" : int(end_time.timestamp() * 1000000),
        "limit" : 10000
    }
    args = {'file': '/dev/null', 'debug': True, 'query': query_params}
    
    res = preprocess_traces(
        pd.DataFrame(download(args)).set_index('traceID')
    )
    # TODO manage if want to save somewhere
    
else:   

    # read from existing file

    frontend = os.getenv('FRONTEND_SVC_NAME', 'frontend')
    print(f"== Frontend service name: {frontend} ==")

    dir = f"{experiment_folder}/traces/"
    resdir = f'{experiment_folder}/results/'
    res = preprocess_traces(
        load_traces(f'{dir}/{frontend}.csv.gz')
    )
    
    trace_stats = compute_trace_statistics_on_training(f'{dir}/{frontend}.csv.gz', dir)

#%% 
# bar plot of statistics
# filter dataframe keep only column named 'pippo'

sns.set_style('whitegrid')
data = pd.concat([x for x in trace_stats.values()], axis=1)
data = data.reset_index().melt(id_vars='operation', value_vars=trace_stats.keys())
data = data.query('operation != "/_healthz"')
sns.barplot(data, hue='operation', x='variable', y='value')
plt.ylabel('duration [ms]')
plt.xlabel('')
#plt.title('cartservice CPU limit: 2000m')

myplot('traces_statistics_bar', save=saveplot)

import warnings
warnings.filterwarnings('ignore')

#%%
# plot trace durations vs time for each operation

# filter to get anomalous traces
resampled = res 
#res.resample('1s').max().dropna()

resampled = resampled[resampled['operation'] != '/_healthz']
resampled['rpcErrors'] = resampled['rpcErrors'].astype(bool)

static_threshold = None

if static_threshold is None:
    trace_sla_thresh = pd.read_csv(f'{dir}/traces_999th.csv', index_col='operation')
    ops = trace_sla_thresh.index.unique()
    
    resampled['faulty'] = resampled.apply(
            lambda x: (x['duration-ms'] > (trace_sla_thresh.loc[x['operation']].iloc[0]) if x['operation'] in ops else False) | x['rpcErrors'], 
            axis=1
        )
else:
    resampled['faulty'] = resampled.apply(
            lambda x: (x['duration-ms'] > static_threshold) | x['rpcErrors'], 
            axis=1
        )

# consider only traces with RPC errors
rpcErrors = resampled[resampled['rpcErrors']]
print("\n== Traces with rpcErrors (first 10) ===")
print(rpcErrors[['traceID', 'operation', 'rpcErrors', 'faulty']].head(10))
print("==========\n")

# only plot faulty traces over time
for op in resampled['operation'].unique():
    sns.lineplot(data=resampled[(resampled['faulty']) & (resampled['operation'] == op)], 
                 x='startTime', 
                 y='duration-ms',
                 # make line color gray
                 label=op)
    
    opstr = op.replace('/', '_').replace(' ', '_')
    myplot(f'faulty_{opstr}', save=saveplot)
#sns.lineplot(data=resampled, x='startTime', y='duration-ms')

#%% plot training set data distribution


sns.displot(
    data=res, 
    x='duration-ms', 
    hue='operation', 
    multiple='stack',
    kind='hist',
    stat='probability',
    fill=True, 
    log_scale=True)

myplot(f'traces_distribution', save=saveplot)

training = filter_training_traces(res, f'{dir}/..')

sns.displot(
    data=training, 
    x='duration-ms', 
    hue='operation', 
    multiple='stack',
    kind='hist',
    stat='probability',
    fill=True, 
    log_scale=True)

myplot(f'traces_train_distribution', save=saveplot)

test = filter_test_traces(res, f'{dir}/..')
sns.displot(
    data=test, 
    x='duration-ms', 
    hue='operation', 
    multiple='stack',
    kind='hist',
    stat='probability',
    fill=True, 
    log_scale=True)
myplot(f'traces_test_distribution', save=saveplot)

##
# print some statistics about faulty traces
print('')
print('')
print(f'==> Total number of traces: {len(res)}')
print(f'==> Number of traces per operation: {res.groupby("operation").count()}')

print('====== Training stats ============')
print(f'==> Total number of traces with rpcErrors: {training["rpcErrors"].sum()}')
print(f'==> Percentage of traces with rpcErrors: {training["rpcErrors"].mean()*100:.2f}%')
print(f'==> Traces with rpcErrors per operation in training data:')
rpc_per_op = training.groupby('operation')['rpcErrors'].agg(['sum', 'count'])
rpc_per_op['percentage'] = rpc_per_op['sum'] / rpc_per_op['count'] * 100
print(rpc_per_op.sort_values(by='percentage', ascending=False))

print('====== Test stats ============')
print(f'==> Total number of traces with rpcErrors: {test["rpcErrors"].sum()}')
print(f'==> Percentage of traces with rpcErrors: {test["rpcErrors"].mean()*100:.2f}%')
print(f'==> Traces with rpcErrors per operation in test data:')
rpc_per_op = test.groupby('operation')['rpcErrors'].agg(['sum', 'count'])
rpc_per_op['percentage'] = rpc_per_op['sum'] / rpc_per_op['count'] * 100
print(rpc_per_op.sort_values(by='percentage', ascending=False))
print('')
