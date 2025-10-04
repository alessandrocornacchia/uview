import os
import pickle
import ijson
import gzip
import requests
import csv
import json
import random
import copy
import pandas as pd
from prometheus_api_client import MetricRangeDataFrame
from prometheus_api_client.utils import parse_datetime
import sys
import datetime
import click


def parse_timeframe(start, end, duration=None):
    if duration:
            if start:
                start_time = parse_datetime(start)
                end_time = start_time + datetime.timedelta(minutes=duration)
            else:
                start_time = None
            
            if end:
                end_time = parse_datetime(end)
                start_time = end_time - datetime.timedelta(minutes=duration)
            else:
                end_time = None
    else:
        try:
            start_time = parse_datetime(start)
            end_time = parse_datetime(end)
        except:
            print("Either duration or <start and end time> must be provided")
            sys.exit(1)
    if (start_time is None or end_time is None) or start_time >= end_time:
        print("Invalid time frame")
        sys.exit(1)

    print(f'==> Timeframe: {start_time} - {end_time}')
    return start_time, end_time

# define available formats with an enum
class TraceFormat:
    OTEL = 'otel'
    X_TRACE = 'x-trace'
    CSV = 'csv'

def stream_traces(f, out, compression=True, debug=False, overwrite=False, format=TraceFormat.CSV):
    """
    Stream traces from Jaeger API and write to CSV file. If debug is true, also return 
    list of traces. It implements a caching mechanism. For a given directory, it keeps
    track of which traceIDs have already been collected from previous services and
    skips them.

        f : file descriptor pointing to socket to Jaeger endpoint or file with json
        out : output file to write on disk
    """
    
    def openf(f, compression):
        if compression:
            return gzip.open(f, 'wt', compresslevel=9, newline='')
        return open(f, 'w', newline='')
    
    row = {}
    row["traceID"] = None #["traceID", "duration-ms", "startTime", "endTime", "rpcErrors", "operation"]
    row["duration-ms"] = None
    row["startTime"] = None
    row["endTime"] = None
    row["rpcErrors"] = None
    row["operation"] = None
    row["processes"] = None

    if not overwrite and os.path.exists(out):
        if not click.confirm(f'File {out} already exists. Overwrite?', default = True, show_default=True):
            print(f'\r==> 0 new written traces to {out}', end='', flush=True)
            return
        
    jsondir = os.path.dirname(out) + f'/individual/{format}'
    
    o = None
    if format != TraceFormat.CSV:
        # create directory "individual" in folder of out file
        if not os.path.exists(jsondir):
            os.makedirs(jsondir)
    else:
        # when is CSV we want single file for all traces, eventually compressed. Open file with openf
        o = openf(out, compression)
    

    # stream traces from f using ijson and iterate over them
    traces = ijson.items(f, 'data.item')
    i = 0
    tot = 0
    ret = []
    
    for t in traces:
        tot += 1
        i += 1
        if i%100==0:
            # update progress bar
            print(f'\r==> {i} written traces to {out}', end='', flush=True)
        
        if format == TraceFormat.CSV and o is not None:
            # open a csv row writer 
            try:
                w = csv.writer(o)
            except Exception as e:
                print(f'Error opening csv writer: {e}')
                o.close()
                sys.exit(1)
            
            # parse the json trace object
            spans = t['spans']
            endTrace = max([s['startTime'] + s['duration'] for s in spans])
            startTrace = min([s['startTime'] for s in spans])
            traceDuration = endTrace -startTrace
            hasErrors = False
            for si in range(len(spans)):
                if si == 0:
                    operationName = spans[si]['operationName']
                for tag in spans[si]['tags']:
                    if tag['key'] == 'error':
                        hasErrors = tag['value']
                        break
            
            processes = []
            for p in t['processes']:
                processes.append(t['processes'][p]['serviceName'])

            row["traceID"] = t["traceID"]
            row["duration-ms"] = traceDuration/1000 
            row["startTime"] = startTrace
            row["endTime"] = endTrace
            row["rpcErrors"] = hasErrors
            row["operation"] = operationName
            row['processes'] = ';'.join(set(processes)) # processes involved in this trace
            
            w.writerow(row.values())
            if debug:
                ret.append(copy.copy(row))
        else:

            # in this case we want json traces
            if format == TraceFormat.X_TRACE:
                # convert to x-trace format
                formatted_trace = convert_otel_to_xtrace(t)
            else:
                formatted_trace = t
            
            # create json of this trace
            with open(f"{jsondir}/{t['traceID']}.json", "w") as of:
                json.dump(formatted_trace, of, indent=2)

            if debug:
                ret.append(t)
        
    print(f'\r==> {i}/{tot} written traces to {out}', end='', flush=True)

    if format == TraceFormat.CSV:
        o.close()
        with open(os.path.dirname(out) + '/header.csv', 'w') as ff:
            w = csv.writer(ff)
            w.writerow(row.keys())
    
    if debug:
       return ret



def find_root_span(trace_data):
    """
    Find the root span in an OpenTelemetry trace.
    
    A root span is identified by:
    1. No references array or empty references
    2. Warning about invalid parent span IDs
    3. References a parent span ID that doesn't exist in the trace
    
    Args:
        trace_data (dict): The trace JSON data
        
    Returns:
        dict: The root span, or None if not found
    """
    spans = trace_data.get('spans', [])

    root_spans = []
    
    # Create a set of all span IDs in the trace for quick lookup
    existing_span_ids = {span['spanID'] for span in spans}
    
    for span in spans:
        # Method 1: No references at all
        references = span.get('references', [])
        if not references:
            root_spans.append(span)
        
        # Method 2: Has warnings about invalid parent span IDs
        warnings = span.get('warnings', [])
        if warnings:
            for warning in warnings:
                if 'invalid parent span' in warning.lower():
                    root_spans.append(span)
        
        # Method 3: References a parent span that doesn't exist in the trace
        parent_span_ids = [
            ref['spanID'] for ref in references 
            if ref.get('refType') == 'CHILD_OF'
        ]
        
        for parent_id in parent_span_ids:
            if parent_id not in existing_span_ids:
                root_spans.append(span)
    
    return root_spans



def convert_otel_to_xtrace(otel_trace):
    """
    Convert OTEL Jaeger trace format to X-Trace format for graph construction.
    Extracts span relationships and essential timing information.
    
    Args:
        otel_trace: Dictionary containing OTEL trace data
        
    Returns:
        Dictionary in X-Trace format with reports list
    """
    
    # Create mapping from spanID to span data
    span_map = {}
    for span in otel_trace['spans']:
        span_map[span['spanID']] = span
    

    # these are root events
    root_spans = find_root_span(otel_trace)
    if len(root_spans)==0:
        raise ValueError("No root span found in the trace")
    
    # Convert spans to X-Trace reports
    reports = []
    
    for span in otel_trace['spans']:
        report = {
            "TaskID": otel_trace['traceID'],
            "EventID": span['spanID'],
            "Label": span['operationName'],
            "Agent": span["processID"],  # Use processID as Agent (this is the microservice name in OTEL format)
# Source": "",  # Optional: could be filled with more detailed info if available from Otel. In X-Trace this is typically the source code location            
            "Title": "X-Trace Task",
            "Timestamp": span['startTime'] // 1000000,  # Convert microseconds to milliseconds
            "HRT": span['startTime'],  # High resolution timestamp
            "duration": span['duration']  # Add duration for convenience
        }
        
        # Extract service name from processID
        if span['processID'] in otel_trace['processes']:
            # this is the microservice name
            report["Host"] = otel_trace['processes'][span['processID']]['serviceName']
            report["ProcessName"] = otel_trace['processes'][span['processID']]['serviceName']
        
        # if this is one of the root spans, set ParentEventID to 0 to identify (this is expected format by X-Trace)
        if span in root_spans:
            report["ParentEventID"] = ["0"]
        else:
            # Extract parent-child relationships
            parent_event_ids = []
            if 'references' in span and span['references']:
                for ref in span['references']:
                    if ref['refType'] == 'CHILD_OF':
                        parent_event_ids.append(ref['spanID'])
        
            if parent_event_ids:
                report["ParentEventID"] = parent_event_ids

        # Extract error information from tags
        hasErrors = False
        for tag in span.get('tags', []):
            if tag['key'] == 'error' and bool(tag['value']):
                hasErrors = True
                break
        if hasErrors:
            if "Tag" in report:
                if "Error" not in report["Tag"]:
                    report["Tag"].append("Error")
            else:
                report["Tag"] = ["Error"]

        reports.append(report)
    
    # Sort reports by timestamp to maintain chronological order
    reports.sort(key=lambda x: x['HRT'])
    
    return [{
        "id": otel_trace['traceID'],
        "reports": reports
    }]


def get_available_services(jaeger_endpoint):
    """ use jaeger service endpoint to collect """
    raise NotImplementedError('Not implemented yet')

def get_traces(query_params, endpoint):
    """
    Returns list of all traces for a service
    Could be memory intensive
    """
    try:
        # Send the API request and extract the trace data
        if query_params["operation"]=="":
            query_params.pop("operation")
        print('==> Requesting traces to Jaeger API')
        response = requests.get(endpoint, params=query_params)
        response.raise_for_status()
    except requests.exceptions.HTTPError as err:
        raise err

    response = json.loads(response.text)
    traces = response["data"]
    return traces


def head_sampling(f, p, chunksize=10000):
    """
    Reads a (potentially large) CSV file and samples traces with probability p
    """
    print(f'==> Sampling traces in {f} with p={p}')
    header = True
    outfile = f'{f.split(".")[0]}_sampling_{p*100}x.csv.gz'
    
    for chunk in pd.read_csv(f, compression='gzip', chunksize=chunksize):
        sampled = []
        for i in range(len(chunk)):
            if random.random() <= p:
                sampled.append(chunk.index[i])
        chunk.loc[sampled].to_csv(outfile, 
                    mode='w' if header else 'a', 
                    header=header, 
                    index=False,
                    compression='gzip')
        
        header = False


def write_metrics_dataset(path, dataset, columndesc, filetail=''):
    """
    Write metric dataset and its description locally to files
    """
    file = os.path.join(path, f'data{filetail}.csv')
    print("Writing metrics dataset to", file)
    dataset.to_csv(file, mode='w')
    # write metric description (same order as columns) to json file
    file = os.path.join(path, f'column_desc{filetail}.json')
    with open(file, 'w') as f:
        json.dump(columndesc, f)
    

def build_metrics_dataframe(prometheus_client, start_time, end_time, step, queries, verbose=True):
    """
    Queries prometheus API and constructs dataframe object and 
    associated metrics descriptions
    """
    metric_descs = []
    features = 0
    if len(queries) == 0:
        raise ValueError('No queries provided')
    
    for i in range(len(queries)):
        if verbose:
            print(queries[i])
        metric_query_range = prometheus_client.custom_query_range(
            queries[i],
            start_time=start_time,
            end_time=end_time,
            step=step
        )
        if verbose and len(metric_query_range) == 0:
            print('Empty query result for:', queries[i])
        for j in range(len(metric_query_range)):
            df = MetricRangeDataFrame(metric_query_range[j])
            if df['value'].isna().sum():
                print('Has NaNs:', j)
            if features >= 1:
                res = res.join(df[['value']], rsuffix=f'_{features}', how='outer')
            else:
                res = df[['value']]
            metric_query_range[j]['metric']['query'] = queries[i]
            metric_query_range[j]['metric']['key'] = features
            metric_descs.append(metric_query_range[j]['metric'])
            features = features + 1  
    return res, metric_descs


def make_path(directory, service=None):
    """
    Make path for storing metrics dataset: use environment 
    variable EXPERIMENT_ID, else create according to timerange
    """
    
    if service:
        directory = os.path.join(directory, service)
    if not os.path.exists(directory):
        os.makedirs(directory)
    return directory
