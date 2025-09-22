#!/usr/bin/env python3
"""
AWS VPC Flow Logs Data Analysis - Export to Excel
Processes log files and exports all data to Excel for flexible reporting
"""

import pandas as pd
import os
import gzip
import multiprocessing as mp
import time
from collections import Counter, defaultdict
import re
from datetime import datetime

# AWS Mumbai (ap-south-1) Data Transfer Pricing (USD)
MUMBAI_PRICING = {
    'internet_out_first_10TB': 0.109,
    'internet_out_next_40TB': 0.085,
    'internet_out_next_100TB': 0.070,
    'internet_out_over_150TB': 0.050,
    'inter_az_transfer': 0.010,  # Corrected: $0.01 per GB
    'intra_az_transfer': 0.000,
    'internet_in': 0.000
}

# Optimized IP validation
PRIVATE_IP_REGEX = re.compile(r'^(?:10\.|172\.(?:1[6-9]|2\d|3[01])\.|192\.168\.)')

def calculate_internet_transfer_cost(bytes_transferred):
    """Calculate tiered internet transfer cost."""
    gb_transferred = bytes_transferred / (1024**3)
    cost = 0.0
    
    if gb_transferred <= 10 * 1024:
        cost = gb_transferred * MUMBAI_PRICING['internet_out_first_10TB']
    elif gb_transferred <= 50 * 1024:
        cost = (10 * 1024 * MUMBAI_PRICING['internet_out_first_10TB'] + 
                (gb_transferred - 10 * 1024) * MUMBAI_PRICING['internet_out_next_40TB'])
    elif gb_transferred <= 150 * 1024:
        cost = (10 * 1024 * MUMBAI_PRICING['internet_out_first_10TB'] + 
                40 * 1024 * MUMBAI_PRICING['internet_out_next_40TB'] +
                (gb_transferred - 50 * 1024) * MUMBAI_PRICING['internet_out_next_100TB'])
    else:
        cost = (10 * 1024 * MUMBAI_PRICING['internet_out_first_10TB'] + 
                40 * 1024 * MUMBAI_PRICING['internet_out_next_40TB'] +
                100 * 1024 * MUMBAI_PRICING['internet_out_next_100TB'] +
                (gb_transferred - 150 * 1024) * MUMBAI_PRICING['internet_out_over_150TB'])
    
    return cost, gb_transferred

def calculate_inter_az_cost(bytes_transferred):
    """Calculate inter-AZ transfer cost."""
    gb_transferred = bytes_transferred / (1024**3)
    cost = gb_transferred * MUMBAI_PRICING['inter_az_transfer']
    return cost, gb_transferred

def get_az_from_ip(ip_address):
    """Map IP to AZ based on subnet patterns."""
    try:
        third_octet = int(ip_address.split('.')[2])
        if third_octet < 85:
            return 'aps1-az1'
        elif third_octet < 170:
            return 'aps1-az2'
        else:
            return 'aps1-az3'
    except:
        return 'unknown'

def is_private_ip(ip):
    """Fast private IP check."""
    return PRIVATE_IP_REGEX.match(ip) is not None

def process_log_file_for_excel(log_file):
    """Process log file and return structured data for Excel export."""
    try:
        with gzip.open(log_file, 'rt') as f:
            header = f.readline().strip().split()
            
            # Data collection structures
            data = {
                'summary': {
                    'file_name': os.path.basename(log_file),
                    'total_records': 0,
                    'total_bytes': 0,
                    'internet_egress_bytes': 0,
                    'inter_az_transfer_bytes': 0,
                    'intra_az_transfer_bytes': 0,
                    'internet_ingress_bytes': 0,
                    'internet_egress_connections': 0,
                    'inter_az_transfer_connections': 0,
                },
                'internet_flows': [],      # List of dicts for Excel
                'inter_az_flows': [],      # List of dicts for Excel
                'instance_details': [],    # List of dicts for Excel
                'ecs_details': [],         # List of dicts for Excel
                'top_sources': Counter(),
                'top_destinations': Counter(),
                'az_pairs': Counter(),
            }
            
            # Track aggregated data
            instance_data = defaultdict(lambda: {
                'internet_bytes': 0, 'inter_az_bytes': 0, 'intra_az_bytes': 0,
                'internet_connections': 0, 'inter_az_connections': 0,
                'az': '', 'ecs_services': set()
            })
            
            ecs_data = defaultdict(lambda: {
                'internet_bytes': 0, 'inter_az_bytes': 0, 'intra_az_bytes': 0,
                'internet_connections': 0, 'inter_az_connections': 0,
                'instances': set()
            })
            
            for line in f:
                parts = line.strip().split()
                if len(parts) < len(header):
                    continue
                
                row = dict(zip(header, parts))
                data['summary']['total_records'] += 1
                
                # Extract fields
                instance_id = row.get('instance-id', '')
                flow_direction = row.get('flow-direction', '')
                srcaddr = row.get('srcaddr', '')
                dstaddr = row.get('dstaddr', '')
                az_id = row.get('az-id', '')
                ecs_service_name = row.get('ecs-service-name', '')
                
                try:
                    bytes_val = int(row.get('bytes', '0')) if row.get('bytes', '0') != '-' else 0
                except ValueError:
                    bytes_val = 0
                
                if bytes_val == 0 or srcaddr == '-' or dstaddr == '-':
                    continue
                
                data['summary']['total_bytes'] += bytes_val
                
                # Categorize transfers
                src_is_private = is_private_ip(srcaddr)
                dst_is_private = is_private_ip(dstaddr)
                
                if not dst_is_private and flow_direction == 'egress':
                    # Internet Egress
                    data['summary']['internet_egress_bytes'] += bytes_val
                    data['summary']['internet_egress_connections'] += 1
                    
                    # Store detailed flow for Excel
                    cost, gb = calculate_internet_transfer_cost(bytes_val)
                    data['internet_flows'].append({
                        'source_ip': srcaddr,
                        'destination_ip': dstaddr,
                        'bytes': bytes_val,
                        'gb': gb,
                        'cost_usd': cost,
                        'instance_id': instance_id if instance_id != '-' else '',
                        'ecs_service': ecs_service_name if ecs_service_name != '-' else '',
                        'az_id': az_id if az_id != '-' else '',
                        'flow_direction': flow_direction
                    })
                    
                    data['top_sources'][srcaddr] += bytes_val
                    data['top_destinations'][dstaddr] += bytes_val
                    
                    # Update instance tracking
                    if instance_id != '-':
                        instance_data[instance_id]['internet_bytes'] += bytes_val
                        instance_data[instance_id]['internet_connections'] += 1
                        instance_data[instance_id]['az'] = az_id
                        if ecs_service_name != '-':
                            instance_data[instance_id]['ecs_services'].add(ecs_service_name)
                    
                    # Update ECS tracking
                    if ecs_service_name != '-':
                        ecs_data[ecs_service_name]['internet_bytes'] += bytes_val
                        ecs_data[ecs_service_name]['internet_connections'] += 1
                        if instance_id != '-':
                            ecs_data[ecs_service_name]['instances'].add(instance_id)
                
                elif not src_is_private and flow_direction == 'ingress':
                    # Internet Ingress (free)
                    data['summary']['internet_ingress_bytes'] += bytes_val
                
                elif src_is_private and dst_is_private:
                    # Internal VPC traffic
                    src_az = get_az_from_ip(srcaddr)
                    dst_az = get_az_from_ip(dstaddr)
                    
                    if src_az != dst_az and src_az != 'unknown' and dst_az != 'unknown':
                        # Inter-AZ Transfer
                        data['summary']['inter_az_transfer_bytes'] += bytes_val
                        data['summary']['inter_az_transfer_connections'] += 1
                        
                        # Store detailed flow for Excel
                        cost, gb = calculate_inter_az_cost(bytes_val)
                        data['inter_az_flows'].append({
                            'source_ip': srcaddr,
                            'destination_ip': dstaddr,
                            'source_az': src_az,
                            'destination_az': dst_az,
                            'bytes': bytes_val,
                            'gb': gb,
                            'cost_usd': cost,
                            'instance_id': instance_id if instance_id != '-' else '',
                            'ecs_service': ecs_service_name if ecs_service_name != '-' else '',
                            'flow_direction': flow_direction
                        })
                        
                        data['az_pairs'][(src_az, dst_az)] += bytes_val
                        
                        # Update instance tracking
                        if instance_id != '-':
                            instance_data[instance_id]['inter_az_bytes'] += bytes_val
                            instance_data[instance_id]['inter_az_connections'] += 1
                            instance_data[instance_id]['az'] = az_id
                            if ecs_service_name != '-':
                                instance_data[instance_id]['ecs_services'].add(ecs_service_name)
                        
                        # Update ECS tracking
                        if ecs_service_name != '-':
                            ecs_data[ecs_service_name]['inter_az_bytes'] += bytes_val
                            ecs_data[ecs_service_name]['inter_az_connections'] += 1
                            if instance_id != '-':
                                ecs_data[ecs_service_name]['instances'].add(instance_id)
                    
                    elif src_az == dst_az and src_az != 'unknown':
                        # Intra-AZ Transfer (free)
                        data['summary']['intra_az_transfer_bytes'] += bytes_val
                        
                        if instance_id != '-':
                            instance_data[instance_id]['intra_az_bytes'] += bytes_val
                            instance_data[instance_id]['az'] = az_id
            
            # Convert aggregated data to list format for Excel
            for instance_id, inst_data in instance_data.items():
                internet_cost, internet_gb = calculate_internet_transfer_cost(inst_data['internet_bytes'])
                inter_az_cost, inter_az_gb = calculate_inter_az_cost(inst_data['inter_az_bytes'])
                intra_az_gb = inst_data['intra_az_bytes'] / (1024**3)
                
                data['instance_details'].append({
                    'instance_id': instance_id,
                    'az': inst_data['az'],
                    'internet_bytes': inst_data['internet_bytes'],
                    'internet_gb': internet_gb,
                    'internet_cost_usd': internet_cost,
                    'inter_az_bytes': inst_data['inter_az_bytes'],
                    'inter_az_gb': inter_az_gb,
                    'inter_az_cost_usd': inter_az_cost,
                    'intra_az_bytes': inst_data['intra_az_bytes'],
                    'intra_az_gb': intra_az_gb,
                    'total_cost_usd': internet_cost + inter_az_cost,
                    'internet_connections': inst_data['internet_connections'],
                    'inter_az_connections': inst_data['inter_az_connections'],
                    'ecs_services': ', '.join(inst_data['ecs_services']) if inst_data['ecs_services'] else ''
                })
            
            for ecs_service, ecs_svc_data in ecs_data.items():
                internet_cost, internet_gb = calculate_internet_transfer_cost(ecs_svc_data['internet_bytes'])
                inter_az_cost, inter_az_gb = calculate_inter_az_cost(ecs_svc_data['inter_az_bytes'])
                intra_az_gb = ecs_svc_data['intra_az_bytes'] / (1024**3)
                
                data['ecs_details'].append({
                    'ecs_service': ecs_service,
                    'internet_bytes': ecs_svc_data['internet_bytes'],
                    'internet_gb': internet_gb,
                    'internet_cost_usd': internet_cost,
                    'inter_az_bytes': ecs_svc_data['inter_az_bytes'],
                    'inter_az_gb': inter_az_gb,
                    'inter_az_cost_usd': inter_az_cost,
                    'intra_az_bytes': ecs_svc_data['intra_az_bytes'],
                    'intra_az_gb': intra_az_gb,
                    'total_cost_usd': internet_cost + inter_az_cost,
                    'internet_connections': ecs_svc_data['internet_connections'],
                    'inter_az_connections': ecs_svc_data['inter_az_connections'],
                    'instances': ', '.join(ecs_svc_data['instances']) if ecs_svc_data['instances'] else ''
                })
        
        return data
        
    except Exception as e:
        print(f"Error processing {log_file}: {e}")
        return None

def merge_results_for_excel(results):
    """Merge all results for Excel export."""
    merged = {
        'summary': {
            'total_files': 0,
            'total_records': 0,
            'total_bytes': 0,
            'internet_egress_bytes': 0,
            'inter_az_transfer_bytes': 0,
            'intra_az_transfer_bytes': 0,
            'internet_ingress_bytes': 0,
            'internet_egress_connections': 0,
            'inter_az_transfer_connections': 0,
        },
        'internet_flows': [],
        'inter_az_flows': [],
        'instance_details': [],
        'ecs_details': [],
        'file_summaries': []
    }
    
    # Aggregate instance and ECS data
    instance_aggregated = defaultdict(lambda: {
        'internet_bytes': 0, 'inter_az_bytes': 0, 'intra_az_bytes': 0,
        'internet_connections': 0, 'inter_az_connections': 0,
        'az': '', 'ecs_services': set()
    })
    
    ecs_aggregated = defaultdict(lambda: {
        'internet_bytes': 0, 'inter_az_bytes': 0, 'intra_az_bytes': 0,
        'internet_connections': 0, 'inter_az_connections': 0,
        'instances': set()
    })
    
    for result in results:
        if result is None:
            continue
        
        merged['summary']['total_files'] += 1
        merged['summary']['total_records'] += result['summary']['total_records']
        merged['summary']['total_bytes'] += result['summary']['total_bytes']
        merged['summary']['internet_egress_bytes'] += result['summary']['internet_egress_bytes']
        merged['summary']['inter_az_transfer_bytes'] += result['summary']['inter_az_transfer_bytes']
        merged['summary']['intra_az_transfer_bytes'] += result['summary']['intra_az_transfer_bytes']
        merged['summary']['internet_ingress_bytes'] += result['summary']['internet_ingress_bytes']
        merged['summary']['internet_egress_connections'] += result['summary']['internet_egress_connections']
        merged['summary']['inter_az_transfer_connections'] += result['summary']['inter_az_transfer_connections']
        
        # Add file summary
        merged['file_summaries'].append(result['summary'])
        
        # Extend flow lists
        merged['internet_flows'].extend(result['internet_flows'])
        merged['inter_az_flows'].extend(result['inter_az_flows'])
        
        # Aggregate instance data
        for instance_detail in result['instance_details']:
            instance_id = instance_detail['instance_id']
            instance_aggregated[instance_id]['internet_bytes'] += instance_detail['internet_bytes']
            instance_aggregated[instance_id]['inter_az_bytes'] += instance_detail['inter_az_bytes']
            instance_aggregated[instance_id]['intra_az_bytes'] += instance_detail['intra_az_bytes']
            instance_aggregated[instance_id]['internet_connections'] += instance_detail['internet_connections']
            instance_aggregated[instance_id]['inter_az_connections'] += instance_detail['inter_az_connections']
            instance_aggregated[instance_id]['az'] = instance_detail['az']
            if instance_detail['ecs_services']:
                instance_aggregated[instance_id]['ecs_services'].update(instance_detail['ecs_services'].split(', '))
        
        # Aggregate ECS data
        for ecs_detail in result['ecs_details']:
            ecs_service = ecs_detail['ecs_service']
            ecs_aggregated[ecs_service]['internet_bytes'] += ecs_detail['internet_bytes']
            ecs_aggregated[ecs_service]['inter_az_bytes'] += ecs_detail['inter_az_bytes']
            ecs_aggregated[ecs_service]['intra_az_bytes'] += ecs_detail['intra_az_bytes']
            ecs_aggregated[ecs_service]['internet_connections'] += ecs_detail['internet_connections']
            ecs_aggregated[ecs_service]['inter_az_connections'] += ecs_detail['inter_az_connections']
            if ecs_detail['instances']:
                ecs_aggregated[ecs_service]['instances'].update(ecs_detail['instances'].split(', '))
    
    # Convert aggregated data to final format
    for instance_id, data in instance_aggregated.items():
        internet_cost, internet_gb = calculate_internet_transfer_cost(data['internet_bytes'])
        inter_az_cost, inter_az_gb = calculate_inter_az_cost(data['inter_az_bytes'])
        intra_az_gb = data['intra_az_bytes'] / (1024**3)
        
        merged['instance_details'].append({
            'instance_id': instance_id,
            'az': data['az'],
            'internet_bytes': data['internet_bytes'],
            'internet_gb': internet_gb,
            'internet_cost_usd': internet_cost,
            'inter_az_bytes': data['inter_az_bytes'],
            'inter_az_gb': inter_az_gb,
            'inter_az_cost_usd': inter_az_cost,
            'intra_az_bytes': data['intra_az_bytes'],
            'intra_az_gb': intra_az_gb,
            'total_cost_usd': internet_cost + inter_az_cost,
            'internet_connections': data['internet_connections'],
            'inter_az_connections': data['inter_az_connections'],
            'ecs_services': ', '.join(data['ecs_services']) if data['ecs_services'] else ''
        })
    
    for ecs_service, data in ecs_aggregated.items():
        internet_cost, internet_gb = calculate_internet_transfer_cost(data['internet_bytes'])
        inter_az_cost, inter_az_gb = calculate_inter_az_cost(data['inter_az_bytes'])
        intra_az_gb = data['intra_az_bytes'] / (1024**3)
        
        merged['ecs_details'].append({
            'ecs_service': ecs_service,
            'internet_bytes': data['internet_bytes'],
            'internet_gb': internet_gb,
            'internet_cost_usd': internet_cost,
            'inter_az_bytes': data['inter_az_bytes'],
            'inter_az_gb': inter_az_gb,
            'inter_az_cost_usd': inter_az_cost,
            'intra_az_bytes': data['intra_az_bytes'],
            'intra_az_gb': intra_az_gb,
            'total_cost_usd': internet_cost + inter_az_cost,
            'internet_connections': data['internet_connections'],
            'inter_az_connections': data['inter_az_connections'],
            'instances': ', '.join(data['instances']) if data['instances'] else ''
        })
    
    return merged

def export_to_excel(data, output_file):
    """Export all data to Excel with multiple sheets."""
    with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
        
        # 1. Executive Summary
        summary = data['summary']
        internet_cost, internet_gb = calculate_internet_transfer_cost(summary['internet_egress_bytes'])
        inter_az_cost, inter_az_gb = calculate_inter_az_cost(summary['inter_az_transfer_bytes'])
        intra_az_gb = summary['intra_az_transfer_bytes'] / (1024**3)
        internet_ingress_gb = summary['internet_ingress_bytes'] / (1024**3)
        total_cost = internet_cost + inter_az_cost
        total_gb = summary['total_bytes'] / (1024**3)
        
        exec_summary = pd.DataFrame([
            ['Analysis Date', datetime.now().strftime('%Y-%m-%d %H:%M:%S')],
            ['Files Processed', f"{summary['total_files']:,}"],
            ['Total Records', f"{summary['total_records']:,}"],
            ['Total Data Volume (GB)', f"{total_gb:.2f}"],
            ['', ''],
            ['Internet Egress (GB)', f"{internet_gb:.2f}"],
            ['Internet Egress Cost (USD)', f"${internet_cost:.2f}"],
            ['Inter-AZ Transfer (GB)', f"{inter_az_gb:.2f}"],
            ['Inter-AZ Transfer Cost (USD)', f"${inter_az_cost:.2f}"],
            ['Intra-AZ Transfer (GB)', f"{intra_az_gb:.2f}"],
            ['Internet Ingress (GB)', f"{internet_ingress_gb:.2f}"],
            ['', ''],
            ['Total Billable Cost (USD)', f"${total_cost:.2f}"],
            ['Cost per GB (USD)', f"${total_cost/total_gb:.3f}"],
            ['Free Transfer Percentage', f"{((total_gb - internet_gb - inter_az_gb)/total_gb*100):.1f}%"]
        ], columns=['Metric', 'Value'])
        exec_summary.to_excel(writer, sheet_name='Executive Summary', index=False)
        
        # 2. Internet Flows (Top 10000 to avoid Excel limits)
        if data['internet_flows']:
            internet_df = pd.DataFrame(data['internet_flows'][:10000])
            internet_df.to_excel(writer, sheet_name='Internet Flows', index=False)
        
        # 3. Inter-AZ Flows (Top 10000)
        if data['inter_az_flows']:
            inter_az_df = pd.DataFrame(data['inter_az_flows'][:10000])
            inter_az_df.to_excel(writer, sheet_name='Inter-AZ Flows', index=False)
        
        # 4. Instance Details
        if data['instance_details']:
            instance_df = pd.DataFrame(data['instance_details'])
            instance_df = instance_df.sort_values('total_cost_usd', ascending=False)
            instance_df.to_excel(writer, sheet_name='Instance Costs', index=False)
        
        # 5. ECS Service Details
        if data['ecs_details']:
            ecs_df = pd.DataFrame(data['ecs_details'])
            ecs_df = ecs_df.sort_values('total_cost_usd', ascending=False)
            ecs_df.to_excel(writer, sheet_name='ECS Service Costs', index=False)
        
        # 6. File Processing Summary
        if data['file_summaries']:
            file_df = pd.DataFrame(data['file_summaries'])
            file_df.to_excel(writer, sheet_name='File Summary', index=False)
        
        # 7. Pricing Reference
        pricing_df = pd.DataFrame([
            ['Internet Egress (First 10TB)', f"${MUMBAI_PRICING['internet_out_first_10TB']:.3f}"],
            ['Internet Egress (Next 40TB)', f"${MUMBAI_PRICING['internet_out_next_40TB']:.3f}"],
            ['Internet Egress (Next 100TB)', f"${MUMBAI_PRICING['internet_out_next_100TB']:.3f}"],
            ['Internet Egress (Over 150TB)', f"${MUMBAI_PRICING['internet_out_over_150TB']:.3f}"],
            ['Inter-AZ Transfer', f"${MUMBAI_PRICING['inter_az_transfer']:.3f}"],
            ['Intra-AZ Transfer', f"${MUMBAI_PRICING['intra_az_transfer']:.3f}"],
            ['Internet Ingress', f"${MUMBAI_PRICING['internet_in']:.3f}"]
        ], columns=['Transfer Type', 'Rate per GB (USD)'])
        pricing_df.to_excel(writer, sheet_name='Pricing Reference', index=False)
    
    print(f"Excel export completed: {output_file}")

def find_log_files(root_dir):
    """Find all gzipped log files."""
    log_files = []
    for root, _, files in os.walk(root_dir):
        for file in files:
            if file.endswith('.log.gz'):
                log_files.append(os.path.join(root, file))
    return log_files

def main():
    print("Starting AWS VPC Data Analysis for Excel Export...")
    start_time = time.time()
    
    log_dir = "/Users/birendra/Desktop/subnet_vpc_analysis/downloaded_data"
    log_files = find_log_files(log_dir)
    
    if not log_files:
        print("No log files found.")
        return
    
    print(f"Found {len(log_files)} log files to process")
    
    # Process with multiprocessing
    num_processes = min(8, len(log_files))
    batch_size = 100
    
    print(f"Using {num_processes} processes with batch size {batch_size}")
    
    with mp.Pool(processes=num_processes) as pool:
        all_results = []
        
        for i in range(0, len(log_files), batch_size):
            batch = log_files[i:i + batch_size]
            batch_num = i//batch_size + 1
            total_batches = (len(log_files) + batch_size - 1)//batch_size
            
            print(f"Processing batch {batch_num}/{total_batches} ({len(batch)} files)")
            
            batch_results = pool.map(process_log_file_for_excel, batch)
            all_results.extend(batch_results)
            
            processed = min(i + batch_size, len(log_files))
            print(f"Progress: {processed}/{len(log_files)} files ({processed/len(log_files)*100:.1f}%)")
    
    print("Merging results...")
    merged_data = merge_results_for_excel(all_results)
    
    print("Exporting to Excel...")
    export_to_excel(merged_data, "aws_vpc_cost_analysis_data.xlsx")
    
    end_time = time.time()
    processing_time = end_time - start_time
    
    # Summary
    summary = merged_data['summary']
    internet_cost, internet_gb = calculate_internet_transfer_cost(summary['internet_egress_bytes'])
    inter_az_cost, inter_az_gb = calculate_inter_az_cost(summary['inter_az_transfer_bytes'])
    total_cost = internet_cost + inter_az_cost
    total_gb = summary['total_bytes'] / (1024**3)
    
    print(f"\nData Analysis Complete in {processing_time:.2f} seconds")
    print("="*60)
    print(f"Excel file: aws_vpc_cost_analysis_data.xlsx")
    print(f"Files processed: {summary['total_files']:,}")
    print(f"Total records: {summary['total_records']:,}")
    print(f"Total data: {total_gb:.2f} GB")
    print(f"Total cost: ${total_cost:.2f}")
    print(f"Internet flows: {len(merged_data['internet_flows']):,}")
    print(f"Inter-AZ flows: {len(merged_data['inter_az_flows']):,}")
    print(f"Instances: {len(merged_data['instance_details']):,}")
    print(f"ECS services: {len(merged_data['ecs_details']):,}")
    print("="*60)

if __name__ == "__main__":
    main()