import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image, PageBreak, KeepTogether
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
import os
import gzip
import multiprocessing as mp
import time
from collections import Counter, defaultdict
import ipaddress
import numpy as np

# AWS Mumbai (ap-south-1) Data Transfer Pricing (USD)
MUMBAI_PRICING = {
    'internet_out_first_10TB': 0.109,      # First 10 TB per month
    'internet_out_next_40TB': 0.085,       # Next 40 TB per month  
    'internet_out_next_100TB': 0.070,      # Next 100 TB per month
    'internet_out_over_150TB': 0.050,      # Over 150 TB per month
    'inter_az_transfer': 0.010,            # Per GB for inter-AZ transfer (CORRECTED)
    'intra_az_transfer': 0.000,            # Free within same AZ
    'internet_in': 0.000                   # Internet inbound is free
}

def calculate_internet_transfer_cost(bytes_transferred):
    """Calculate cost for internet data transfer using Mumbai pricing tiers."""
    gb_transferred = bytes_transferred / (1024**3)
    cost = 0.0
    
    if gb_transferred <= 10 * 1024:  # First 10 TB
        cost = gb_transferred * MUMBAI_PRICING['internet_out_first_10TB']
    elif gb_transferred <= 50 * 1024:  # Next 40 TB (10-50 TB)
        cost = (10 * 1024 * MUMBAI_PRICING['internet_out_first_10TB'] + 
                (gb_transferred - 10 * 1024) * MUMBAI_PRICING['internet_out_next_40TB'])
    elif gb_transferred <= 150 * 1024:  # Next 100 TB (50-150 TB)
        cost = (10 * 1024 * MUMBAI_PRICING['internet_out_first_10TB'] + 
                40 * 1024 * MUMBAI_PRICING['internet_out_next_40TB'] +
                (gb_transferred - 50 * 1024) * MUMBAI_PRICING['internet_out_next_100TB'])
    else:  # Over 150 TB
        cost = (10 * 1024 * MUMBAI_PRICING['internet_out_first_10TB'] + 
                40 * 1024 * MUMBAI_PRICING['internet_out_next_40TB'] +
                100 * 1024 * MUMBAI_PRICING['internet_out_next_100TB'] +
                (gb_transferred - 150 * 1024) * MUMBAI_PRICING['internet_out_over_150TB'])
    
    return cost, gb_transferred

def calculate_inter_az_cost(bytes_transferred):
    """Calculate cost for inter-AZ data transfer."""
    gb_transferred = bytes_transferred / (1024**3)
    cost = gb_transferred * MUMBAI_PRICING['inter_az_transfer']
    return cost, gb_transferred

def get_az_from_ip(ip_address):
    """Map IP address to AZ based on subnet patterns."""
    try:
        ip_obj = ipaddress.IPv4Address(ip_address)
        third_octet = int(str(ip_obj).split('.')[2])
        
        if third_octet < 85:
            return 'aps1-az1'
        elif third_octet < 170:
            return 'aps1-az2'
        else:
            return 'aps1-az3'
    except:
        return 'unknown'

def process_log_file_detailed(log_file):
    """Process a single log file with comprehensive cost analysis."""
    try:
        with gzip.open(log_file, 'rt') as f:
            header = f.readline().strip().split()
            
            data = {
                'total_records': 0,
                'total_bytes': 0,
                
                # Transfer Type Categories
                'internet_egress': {'bytes': 0, 'connections': 0, 'sources': set(), 'destinations': set()},
                'internet_ingress': {'bytes': 0, 'connections': 0, 'sources': set(), 'destinations': set()},
                'inter_az_transfer': {'bytes': 0, 'connections': 0, 'sources': set(), 'destinations': set()},
                'intra_az_transfer': {'bytes': 0, 'connections': 0, 'sources': set(), 'destinations': set()},
                'vpc_internal': {'bytes': 0, 'connections': 0, 'sources': set(), 'destinations': set()},
                
                # Detailed tracking
                'internet_flows': {},  # dest_ip -> {sources, bytes, connections, instances, ecs}
                'inter_az_flows': {},  # (src_az, dst_az) -> {bytes, connections, sources, destinations}
                'instance_costs': {},  # instance_id -> {internet_bytes, inter_az_bytes, connections}
                'ecs_costs': {},       # ecs_service -> {internet_bytes, inter_az_bytes, connections}
                
                # NEW: Detailed source-destination tracking
                'internet_source_details': {},  # src_ip -> {destinations: {dst_ip: {bytes, connections}}, total_bytes, instances, ecs}
                'inter_az_source_details': {},   # src_ip -> {destinations: {dst_ip: {bytes, connections, dst_az}}, total_bytes, instances, ecs}
                
                # AZ and instance mapping
                'instance_az_mapping': {},
                'az_distribution': Counter(),
                'flow_directions': Counter(),
            }
            
            for line in f:
                parts = line.strip().split()
                if len(parts) < len(header):
                    continue
                
                row = dict(zip(header, parts))
                data['total_records'] += 1
                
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
                
                data['total_bytes'] += bytes_val
                
                # Map instance to AZ
                if instance_id != '-' and az_id != '-':
                    data['instance_az_mapping'][instance_id] = az_id
                    data['az_distribution'][az_id] += 1
                
                if flow_direction != '-':
                    data['flow_directions'][flow_direction] += 1
                
                if srcaddr == '-' or dstaddr == '-':
                    continue
                
                # Categorize transfer types
                try:
                    src_ip_obj = ipaddress.IPv4Address(srcaddr)
                    dst_ip_obj = ipaddress.IPv4Address(dstaddr)
                    
                    # Internet Transfer Analysis
                    if not dst_ip_obj.is_private and flow_direction == 'egress':
                        # Internet Egress
                        data['internet_egress']['bytes'] += bytes_val
                        data['internet_egress']['connections'] += 1
                        data['internet_egress']['sources'].add(srcaddr)
                        data['internet_egress']['destinations'].add(dstaddr)
                        
                        # Track by destination
                        if dstaddr not in data['internet_flows']:
                            data['internet_flows'][dstaddr] = {
                                'sources': set(), 'bytes': 0, 'connections': 0,
                                'instances': set(), 'ecs_services': set()
                            }
                        data['internet_flows'][dstaddr]['bytes'] += bytes_val
                        data['internet_flows'][dstaddr]['connections'] += 1
                        data['internet_flows'][dstaddr]['sources'].add(srcaddr)
                        if instance_id != '-':
                            data['internet_flows'][dstaddr]['instances'].add(instance_id)
                        if ecs_service_name != '-':
                            data['internet_flows'][dstaddr]['ecs_services'].add(ecs_service_name)
                        
                        # NEW: Track detailed source-destination pairs for internet
                        if srcaddr not in data['internet_source_details']:
                            data['internet_source_details'][srcaddr] = {
                                'destinations': {}, 'total_bytes': 0, 'total_connections': 0,
                                'instances': set(), 'ecs_services': set()
                            }
                        if dstaddr not in data['internet_source_details'][srcaddr]['destinations']:
                            data['internet_source_details'][srcaddr]['destinations'][dstaddr] = {
                                'bytes': 0, 'connections': 0
                            }
                        data['internet_source_details'][srcaddr]['destinations'][dstaddr]['bytes'] += bytes_val
                        data['internet_source_details'][srcaddr]['destinations'][dstaddr]['connections'] += 1
                        data['internet_source_details'][srcaddr]['total_bytes'] += bytes_val
                        data['internet_source_details'][srcaddr]['total_connections'] += 1
                        if instance_id != '-':
                            data['internet_source_details'][srcaddr]['instances'].add(instance_id)
                        if ecs_service_name != '-':
                            data['internet_source_details'][srcaddr]['ecs_services'].add(ecs_service_name)
                        
                        # Track by instance
                        if instance_id != '-':
                            if instance_id not in data['instance_costs']:
                                data['instance_costs'][instance_id] = {
                                    'internet_bytes': 0, 'inter_az_bytes': 0, 'intra_az_bytes': 0,
                                    'internet_connections': 0, 'inter_az_connections': 0,
                                    'ecs_services': set(), 'az': az_id
                                }
                            data['instance_costs'][instance_id]['internet_bytes'] += bytes_val
                            data['instance_costs'][instance_id]['internet_connections'] += 1
                            if ecs_service_name != '-':
                                data['instance_costs'][instance_id]['ecs_services'].add(ecs_service_name)
                        
                        # Track by ECS service
                        if ecs_service_name != '-':
                            if ecs_service_name not in data['ecs_costs']:
                                data['ecs_costs'][ecs_service_name] = {
                                    'internet_bytes': 0, 'inter_az_bytes': 0, 'intra_az_bytes': 0,
                                    'internet_connections': 0, 'inter_az_connections': 0,
                                    'instances': set()
                                }
                            data['ecs_costs'][ecs_service_name]['internet_bytes'] += bytes_val
                            data['ecs_costs'][ecs_service_name]['internet_connections'] += 1
                            if instance_id != '-':
                                data['ecs_costs'][ecs_service_name]['instances'].add(instance_id)
                    
                    elif not src_ip_obj.is_private and flow_direction == 'ingress':
                        # Internet Ingress (Free)
                        data['internet_ingress']['bytes'] += bytes_val
                        data['internet_ingress']['connections'] += 1
                        data['internet_ingress']['sources'].add(srcaddr)
                        data['internet_ingress']['destinations'].add(dstaddr)
                    
                    elif src_ip_obj.is_private and dst_ip_obj.is_private:
                        # Internal VPC Traffic
                        src_az = get_az_from_ip(srcaddr)
                        dst_az = get_az_from_ip(dstaddr)
                        
                        # Use actual AZ from instance if available
                        if instance_id != '-' and instance_id in data['instance_az_mapping']:
                            if flow_direction == 'egress':
                                src_az = data['instance_az_mapping'][instance_id]
                            elif flow_direction == 'ingress':
                                dst_az = data['instance_az_mapping'][instance_id]
                        
                        if src_az != dst_az and src_az != 'unknown' and dst_az != 'unknown':
                            # Inter-AZ Transfer
                            data['inter_az_transfer']['bytes'] += bytes_val
                            data['inter_az_transfer']['connections'] += 1
                            data['inter_az_transfer']['sources'].add(srcaddr)
                            data['inter_az_transfer']['destinations'].add(dstaddr)
                            
                            # Track by AZ pair
                            az_pair = (src_az, dst_az)
                            if az_pair not in data['inter_az_flows']:
                                data['inter_az_flows'][az_pair] = {
                                    'bytes': 0, 'connections': 0, 'sources': set(), 
                                    'destinations': set(), 'instances': set(), 'ecs_services': set()
                                }
                            data['inter_az_flows'][az_pair]['bytes'] += bytes_val
                            data['inter_az_flows'][az_pair]['connections'] += 1
                            data['inter_az_flows'][az_pair]['sources'].add(srcaddr)
                            data['inter_az_flows'][az_pair]['destinations'].add(dstaddr)
                            if instance_id != '-':
                                data['inter_az_flows'][az_pair]['instances'].add(instance_id)
                            if ecs_service_name != '-':
                                data['inter_az_flows'][az_pair]['ecs_services'].add(ecs_service_name)
                            
                            # NEW: Track detailed source-destination pairs for inter-AZ
                            if srcaddr not in data['inter_az_source_details']:
                                data['inter_az_source_details'][srcaddr] = {
                                    'destinations': {}, 'total_bytes': 0, 'total_connections': 0,
                                    'instances': set(), 'ecs_services': set(), 'src_az': src_az
                                }
                            if dstaddr not in data['inter_az_source_details'][srcaddr]['destinations']:
                                data['inter_az_source_details'][srcaddr]['destinations'][dstaddr] = {
                                    'bytes': 0, 'connections': 0, 'dst_az': dst_az
                                }
                            data['inter_az_source_details'][srcaddr]['destinations'][dstaddr]['bytes'] += bytes_val
                            data['inter_az_source_details'][srcaddr]['destinations'][dstaddr]['connections'] += 1
                            data['inter_az_source_details'][srcaddr]['total_bytes'] += bytes_val
                            data['inter_az_source_details'][srcaddr]['total_connections'] += 1
                            if instance_id != '-':
                                data['inter_az_source_details'][srcaddr]['instances'].add(instance_id)
                            if ecs_service_name != '-':
                                data['inter_az_source_details'][srcaddr]['ecs_services'].add(ecs_service_name)
                            
                            # Track by instance
                            if instance_id != '-':
                                if instance_id not in data['instance_costs']:
                                    data['instance_costs'][instance_id] = {
                                        'internet_bytes': 0, 'inter_az_bytes': 0, 'intra_az_bytes': 0,
                                        'internet_connections': 0, 'inter_az_connections': 0,
                                        'ecs_services': set(), 'az': az_id
                                    }
                                data['instance_costs'][instance_id]['inter_az_bytes'] += bytes_val
                                data['instance_costs'][instance_id]['inter_az_connections'] += 1
                                if ecs_service_name != '-':
                                    data['instance_costs'][instance_id]['ecs_services'].add(ecs_service_name)
                            
                            # Track by ECS service
                            if ecs_service_name != '-':
                                if ecs_service_name not in data['ecs_costs']:
                                    data['ecs_costs'][ecs_service_name] = {
                                        'internet_bytes': 0, 'inter_az_bytes': 0, 'intra_az_bytes': 0,
                                        'internet_connections': 0, 'inter_az_connections': 0,
                                        'instances': set()
                                    }
                                data['ecs_costs'][ecs_service_name]['inter_az_bytes'] += bytes_val
                                data['ecs_costs'][ecs_service_name]['inter_az_connections'] += 1
                                if instance_id != '-':
                                    data['ecs_costs'][ecs_service_name]['instances'].add(instance_id)
                        
                        elif src_az == dst_az and src_az != 'unknown':
                            # Intra-AZ Transfer (Free)
                            data['intra_az_transfer']['bytes'] += bytes_val
                            data['intra_az_transfer']['connections'] += 1
                            data['intra_az_transfer']['sources'].add(srcaddr)
                            data['intra_az_transfer']['destinations'].add(dstaddr)
                            
                            # Track by instance for completeness
                            if instance_id != '-':
                                if instance_id not in data['instance_costs']:
                                    data['instance_costs'][instance_id] = {
                                        'internet_bytes': 0, 'inter_az_bytes': 0, 'intra_az_bytes': 0,
                                        'internet_connections': 0, 'inter_az_connections': 0,
                                        'ecs_services': set(), 'az': az_id
                                    }
                                data['instance_costs'][instance_id]['intra_az_bytes'] += bytes_val
                        
                        else:
                            # General VPC Internal
                            data['vpc_internal']['bytes'] += bytes_val
                            data['vpc_internal']['connections'] += 1
                            data['vpc_internal']['sources'].add(srcaddr)
                            data['vpc_internal']['destinations'].add(dstaddr)
                
                except Exception as e:
                    # Skip invalid IP addresses
                    pass
        
        return data
        
    except Exception as e:
        print(f"Error processing {log_file}: {e}")
        return None

def merge_comprehensive_cost_results(results):
    """Merge comprehensive cost results from multiple processes."""
    merged = {
        'total_records': 0,
        'total_bytes': 0,
        'total_files': 0,
        
        # Transfer Type Categories
        'internet_egress': {'bytes': 0, 'connections': 0, 'sources': set(), 'destinations': set()},
        'internet_ingress': {'bytes': 0, 'connections': 0, 'sources': set(), 'destinations': set()},
        'inter_az_transfer': {'bytes': 0, 'connections': 0, 'sources': set(), 'destinations': set()},
        'intra_az_transfer': {'bytes': 0, 'connections': 0, 'sources': set(), 'destinations': set()},
        'vpc_internal': {'bytes': 0, 'connections': 0, 'sources': set(), 'destinations': set()},
        
        # Detailed tracking
        'internet_flows': {},
        'inter_az_flows': {},
        'instance_costs': {},
        'ecs_costs': {},
        
        # NEW: Detailed source-destination tracking
        'internet_source_details': {},
        'inter_az_source_details': {},
        
        # AZ and instance mapping
        'instance_az_mapping': {},
        'az_distribution': Counter(),
        'flow_directions': Counter(),
    }
    
    for result in results:
        if result is None:
            continue
        
        merged['total_files'] += 1
        merged['total_records'] += result['total_records']
        merged['total_bytes'] += result['total_bytes']
        
        # Merge transfer categories
        for category in ['internet_egress', 'internet_ingress', 'inter_az_transfer', 'intra_az_transfer', 'vpc_internal']:
            merged[category]['bytes'] += result[category]['bytes']
            merged[category]['connections'] += result[category]['connections']
            merged[category]['sources'].update(result[category]['sources'])
            merged[category]['destinations'].update(result[category]['destinations'])
        
        # Merge detailed flows
        for dest_ip, data in result['internet_flows'].items():
            if dest_ip not in merged['internet_flows']:
                merged['internet_flows'][dest_ip] = {
                    'sources': set(), 'bytes': 0, 'connections': 0,
                    'instances': set(), 'ecs_services': set()
                }
            merged['internet_flows'][dest_ip]['bytes'] += data['bytes']
            merged['internet_flows'][dest_ip]['connections'] += data['connections']
            merged['internet_flows'][dest_ip]['sources'].update(data['sources'])
            merged['internet_flows'][dest_ip]['instances'].update(data['instances'])
            merged['internet_flows'][dest_ip]['ecs_services'].update(data['ecs_services'])
        
        for az_pair, data in result['inter_az_flows'].items():
            if az_pair not in merged['inter_az_flows']:
                merged['inter_az_flows'][az_pair] = {
                    'bytes': 0, 'connections': 0, 'sources': set(), 
                    'destinations': set(), 'instances': set(), 'ecs_services': set()
                }
            merged['inter_az_flows'][az_pair]['bytes'] += data['bytes']
            merged['inter_az_flows'][az_pair]['connections'] += data['connections']
            merged['inter_az_flows'][az_pair]['sources'].update(data['sources'])
            merged['inter_az_flows'][az_pair]['destinations'].update(data['destinations'])
            merged['inter_az_flows'][az_pair]['instances'].update(data['instances'])
            merged['inter_az_flows'][az_pair]['ecs_services'].update(data['ecs_services'])
        
        # Merge instance costs
        for instance_id, data in result['instance_costs'].items():
            if instance_id not in merged['instance_costs']:
                merged['instance_costs'][instance_id] = {
                    'internet_bytes': 0, 'inter_az_bytes': 0, 'intra_az_bytes': 0,
                    'internet_connections': 0, 'inter_az_connections': 0,
                    'ecs_services': set(), 'az': data.get('az', '')
                }
            merged['instance_costs'][instance_id]['internet_bytes'] += data['internet_bytes']
            merged['instance_costs'][instance_id]['inter_az_bytes'] += data['inter_az_bytes']
            merged['instance_costs'][instance_id]['intra_az_bytes'] += data['intra_az_bytes']
            merged['instance_costs'][instance_id]['internet_connections'] += data['internet_connections']
            merged['instance_costs'][instance_id]['inter_az_connections'] += data['inter_az_connections']
            merged['instance_costs'][instance_id]['ecs_services'].update(data['ecs_services'])
        
        # Merge ECS costs
        for ecs_service, data in result['ecs_costs'].items():
            if ecs_service not in merged['ecs_costs']:
                merged['ecs_costs'][ecs_service] = {
                    'internet_bytes': 0, 'inter_az_bytes': 0, 'intra_az_bytes': 0,
                    'internet_connections': 0, 'inter_az_connections': 0,
                    'instances': set()
                }
            merged['ecs_costs'][ecs_service]['internet_bytes'] += data['internet_bytes']
            merged['ecs_costs'][ecs_service]['inter_az_bytes'] += data['inter_az_bytes']
            merged['ecs_costs'][ecs_service]['intra_az_bytes'] += data['intra_az_bytes']
            merged['ecs_costs'][ecs_service]['internet_connections'] += data['internet_connections']
            merged['ecs_costs'][ecs_service]['inter_az_connections'] += data['inter_az_connections']
            merged['ecs_costs'][ecs_service]['instances'].update(data['instances'])
        
        # Merge detailed source tracking
        for src_ip, data in result['internet_source_details'].items():
            if src_ip not in merged['internet_source_details']:
                merged['internet_source_details'][src_ip] = {
                    'destinations': {}, 'total_bytes': 0, 'total_connections': 0,
                    'instances': set(), 'ecs_services': set()
                }
            merged['internet_source_details'][src_ip]['total_bytes'] += data['total_bytes']
            merged['internet_source_details'][src_ip]['total_connections'] += data['total_connections']
            merged['internet_source_details'][src_ip]['instances'].update(data['instances'])
            merged['internet_source_details'][src_ip]['ecs_services'].update(data['ecs_services'])
            for dst_ip, dst_data in data['destinations'].items():
                if dst_ip not in merged['internet_source_details'][src_ip]['destinations']:
                    merged['internet_source_details'][src_ip]['destinations'][dst_ip] = {
                        'bytes': 0, 'connections': 0
                    }
                merged['internet_source_details'][src_ip]['destinations'][dst_ip]['bytes'] += dst_data['bytes']
                merged['internet_source_details'][src_ip]['destinations'][dst_ip]['connections'] += dst_data['connections']
        
        for src_ip, data in result['inter_az_source_details'].items():
            if src_ip not in merged['inter_az_source_details']:
                merged['inter_az_source_details'][src_ip] = {
                    'destinations': {}, 'total_bytes': 0, 'total_connections': 0,
                    'instances': set(), 'ecs_services': set(), 'src_az': data.get('src_az', '')
                }
            merged['inter_az_source_details'][src_ip]['total_bytes'] += data['total_bytes']
            merged['inter_az_source_details'][src_ip]['total_connections'] += data['total_connections']
            merged['inter_az_source_details'][src_ip]['instances'].update(data['instances'])
            merged['inter_az_source_details'][src_ip]['ecs_services'].update(data['ecs_services'])
            for dst_ip, dst_data in data['destinations'].items():
                if dst_ip not in merged['inter_az_source_details'][src_ip]['destinations']:
                    merged['inter_az_source_details'][src_ip]['destinations'][dst_ip] = {
                        'bytes': 0, 'connections': 0, 'dst_az': dst_data.get('dst_az', '')
                    }
                merged['inter_az_source_details'][src_ip]['destinations'][dst_ip]['bytes'] += dst_data['bytes']
                merged['inter_az_source_details'][src_ip]['destinations'][dst_ip]['connections'] += dst_data['connections']
        
        # Merge other data
        merged['instance_az_mapping'].update(result['instance_az_mapping'])
        merged['az_distribution'].update(result['az_distribution'])
        merged['flow_directions'].update(result['flow_directions'])
    
    return merged

def create_comprehensive_cost_visualizations(analysis):
    """Create comprehensive cost visualizations."""
    charts = []
    
    # 1. Transfer Type Distribution
    categories = ['Internet Egress', 'Inter-AZ Transfer', 'Intra-AZ Transfer', 'Internet Ingress']
    bytes_data = [
        analysis['internet_egress']['bytes'],
        analysis['inter_az_transfer']['bytes'], 
        analysis['intra_az_transfer']['bytes'],
        analysis['internet_ingress']['bytes']
    ]
    
    costs = [
        calculate_internet_transfer_cost(analysis['internet_egress']['bytes'])[0],
        calculate_inter_az_cost(analysis['inter_az_transfer']['bytes'])[0],
        0,  # Intra-AZ is free
        0   # Internet ingress is free
    ]
    
    # Convert to GB
    gb_data = [b / (1024**3) for b in bytes_data]
    
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 8))
    
    # Data volume chart
    colors_bar = ['lightcoral', 'lightblue', 'lightgreen', 'gold']
    bars1 = ax1.bar(categories, gb_data, color=colors_bar, edgecolor='black')
    ax1.set_title('Data Transfer Volume by Type (GB)', fontsize=14, fontweight='bold')
    ax1.set_ylabel('Data Volume (GB)', fontsize=12)
    ax1.tick_params(axis='x', rotation=45)
    
    for bar, gb in zip(bars1, gb_data):
        ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + max(gb_data)*0.01,
                f'{gb:.1f}', ha='center', va='bottom', fontweight='bold')
    
    # Cost chart
    bars2 = ax2.bar(categories, costs, color=colors_bar, edgecolor='black')
    ax2.set_title('Data Transfer Costs by Type (USD)', fontsize=14, fontweight='bold')
    ax2.set_ylabel('Cost (USD)', fontsize=12)
    ax2.tick_params(axis='x', rotation=45)
    
    for bar, cost in zip(bars2, costs):
        ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + max(costs)*0.01,
                f'${cost:.2f}', ha='center', va='bottom', fontweight='bold')
    
    plt.tight_layout()
    plt.savefig('transfer_type_analysis.png', dpi=300, bbox_inches='tight')
    plt.close()
    charts.append('transfer_type_analysis.png')
    
    # 2. Top Instance Costs
    if analysis['instance_costs']:
        # Calculate total cost per instance
        instance_total_costs = {}
        for instance_id, data in analysis['instance_costs'].items():
            internet_cost = calculate_internet_transfer_cost(data['internet_bytes'])[0]
            inter_az_cost = calculate_inter_az_cost(data['inter_az_bytes'])[0]
            instance_total_costs[instance_id] = {
                'total_cost': internet_cost + inter_az_cost,
                'internet_cost': internet_cost,
                'inter_az_cost': inter_az_cost,
                'total_gb': (data['internet_bytes'] + data['inter_az_bytes']) / (1024**3)
            }
        
        # Top 10 instances by cost
        top_instances = sorted(instance_total_costs.items(), 
                              key=lambda x: x[1]['total_cost'], reverse=True)[:10]
        
        if top_instances:
            instances = [inst.replace('i-', '') for inst, _ in top_instances]
            internet_costs = [data['internet_cost'] for _, data in top_instances]
            inter_az_costs = [data['inter_az_cost'] for _, data in top_instances]
            
            x = np.arange(len(instances))
            width = 0.35
            
            fig, ax = plt.subplots(figsize=(15, 8))
            bars1 = ax.bar(x - width/2, internet_costs, width, label='Internet Transfer', 
                          color='lightcoral', edgecolor='darkred')
            bars2 = ax.bar(x + width/2, inter_az_costs, width, label='Inter-AZ Transfer', 
                          color='lightblue', edgecolor='navy')
            
            ax.set_title('Top 10 Instances by Data Transfer Costs', fontsize=16, fontweight='bold')
            ax.set_xlabel('Instance ID', fontsize=12)
            ax.set_ylabel('Cost (USD)', fontsize=12)
            ax.set_xticks(x)
            ax.set_xticklabels(instances, rotation=45, ha='right')
            ax.legend()
            ax.grid(axis='y', alpha=0.3)
            
            plt.tight_layout()
            plt.savefig('instance_costs.png', dpi=300, bbox_inches='tight')
            plt.close()
            charts.append('instance_costs.png')
    
    return charts

def generate_detailed_cost_report(analysis, output_file):
    """Generate comprehensive cost analysis report."""
    doc = SimpleDocTemplate(output_file, pagesize=A4, topMargin=0.3*inch, bottomMargin=0.3*inch, 
                           leftMargin=0.3*inch, rightMargin=0.3*inch)
    styles = getSampleStyleSheet()
    
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Title'],
        fontSize=18,
        textColor=colors.HexColor('#2E4057'),
        spaceAfter=15,
        alignment=TA_CENTER
    )
    
    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading1'],
        fontSize=14,
        textColor=colors.HexColor('#4472C4'),
        spaceBefore=10,
        spaceAfter=8
    )
    
    cell_style = ParagraphStyle(
        'CellStyle',
        parent=styles['Normal'],
        fontSize=8,
        leading=10,
        alignment=TA_CENTER
    )
    
    story = []
    
    # Title
    story.append(Paragraph("Comprehensive AWS VPC Data Transfer Cost Analysis", title_style))
    story.append(Paragraph("Mumbai Region (ap-south-1) - All Files Analysis", styles['h3']))
    story.append(Spacer(1, 0.2 * inch))
    
    # Executive Summary with all transfer types
    story.append(Paragraph("Executive Summary", heading_style))
    
    # Calculate costs for each category
    internet_cost, internet_gb = calculate_internet_transfer_cost(analysis['internet_egress']['bytes'])
    inter_az_cost, inter_az_gb = calculate_inter_az_cost(analysis['inter_az_transfer']['bytes'])
    intra_az_gb = analysis['intra_az_transfer']['bytes'] / (1024**3)
    internet_ingress_gb = analysis['internet_ingress']['bytes'] / (1024**3)
    total_cost = internet_cost + inter_az_cost
    total_gb = analysis['total_bytes'] / (1024**3)
    
    summary_data = [
        [Paragraph('<b>Transfer Type</b>', cell_style), 
         Paragraph('<b>Data Volume (GB)</b>', cell_style), 
         Paragraph('<b>Cost (USD)</b>', cell_style), 
         Paragraph('<b>% of Total Data</b>', cell_style), 
         Paragraph('<b>Rate (USD/GB)</b>', cell_style)],
        [Paragraph('Internet Egress (Billable)', cell_style), 
         Paragraph(f"{internet_gb:.2f}", cell_style), 
         Paragraph(f"${internet_cost:.2f}", cell_style), 
         Paragraph(f"{(internet_gb/total_gb*100):.1f}%", cell_style), 
         Paragraph(f"${internet_cost/internet_gb:.3f}" if internet_gb > 0 else "$0.000", cell_style)],
        [Paragraph('Inter-AZ Transfer (Billable)', cell_style), 
         Paragraph(f"{inter_az_gb:.2f}", cell_style), 
         Paragraph(f"${inter_az_cost:.2f}", cell_style), 
         Paragraph(f"{(inter_az_gb/total_gb*100):.1f}%", cell_style), 
         Paragraph(f"${MUMBAI_PRICING['inter_az_transfer']:.3f}", cell_style)],
        [Paragraph('Intra-AZ Transfer (Free)', cell_style), 
         Paragraph(f"{intra_az_gb:.2f}", cell_style), 
         Paragraph("$0.00", cell_style), 
         Paragraph(f"{(intra_az_gb/total_gb*100):.1f}%", cell_style), 
         Paragraph("$0.000", cell_style)],
        [Paragraph('Internet Ingress (Free)', cell_style), 
         Paragraph(f"{internet_ingress_gb:.2f}", cell_style), 
         Paragraph("$0.00", cell_style), 
         Paragraph(f"{(internet_ingress_gb/total_gb*100):.1f}%", cell_style), 
         Paragraph("$0.000", cell_style)],
        [Paragraph('<b>Total Data Volume</b>', cell_style), 
         Paragraph(f"<b>{total_gb:.2f}</b>", cell_style), 
         Paragraph(f"<b>${total_cost:.2f}</b>", cell_style), 
         Paragraph("<b>100.0%</b>", cell_style), 
         Paragraph(f"<b>${total_cost/total_gb:.3f}</b>", cell_style)]
    ]
    
    summary_table = Table(summary_data, colWidths=[1.8*inch, 1.1*inch, 1.1*inch, 1.1*inch, 1.1*inch], 
                         rowHeights=[20, 18, 18, 18, 18, 20])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4472C4')),
        ('BACKGROUND', (0, 1), (-1, -2), colors.HexColor('#F8F9FA')),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#E8F4FD')),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(summary_table)
    story.append(Spacer(1, 0.15 * inch))
    
    # Key insights
    total_files = analysis['total_files']
    total_records = analysis['total_records']
    
    insights_text = f"""
    <b>Key Insights:</b><br/>
    • Processed {total_files:,} log files with {total_records:,} flow records<br/>
    • Total billable cost: ${total_cost:.2f} ({((internet_gb + inter_az_gb)/total_gb*100):.1f}% of data volume)<br/>
    • Internet destinations: {len(analysis['internet_flows']):,}<br/>
    • Active instances: {len(analysis['instance_costs']):,}<br/>
    • ECS services: {len(analysis['ecs_costs']):,}
    """
    story.append(Paragraph(insights_text, styles['Normal']))
    story.append(PageBreak())
    
    # Add visualizations more compactly
    charts = create_comprehensive_cost_visualizations(analysis)
    chart_count = 0
    for chart in charts:
        if os.path.exists(chart):
            if chart_count % 2 == 0 and chart_count > 0:
                story.append(PageBreak())
            story.append(Paragraph(f"{chart.replace('_', ' ').replace('.png', '').title()}", 
                                  ParagraphStyle('ChartTitle', parent=styles['Normal'], fontSize=10, 
                                               fontName='Helvetica-Bold', alignment=TA_CENTER)))
            story.append(Image(chart, width=6*inch, height=3.5*inch))
            story.append(Spacer(1, 0.05 * inch))
            chart_count += 1
    
    if chart_count > 0:
        story.append(PageBreak())
    
    # Top instances by total cost
    if analysis['instance_costs']:
        story.append(Paragraph("Top EC2 Instances by Data Transfer Costs", heading_style))
        
        # Calculate total cost per instance
        instance_total_costs = {}
        for instance_id, data in analysis['instance_costs'].items():
            internet_cost = calculate_internet_transfer_cost(data['internet_bytes'])[0]
            inter_az_cost = calculate_inter_az_cost(data['inter_az_bytes'])[0]
            total_cost_inst = internet_cost + inter_az_cost
            instance_total_costs[instance_id] = {
                'total_cost': total_cost_inst,
                'internet_cost': internet_cost,
                'inter_az_cost': inter_az_cost,
                'internet_gb': data['internet_bytes'] / (1024**3),
                'inter_az_gb': data['inter_az_bytes'] / (1024**3),
                'intra_az_gb': data['intra_az_bytes'] / (1024**3),
                'ecs_services': data['ecs_services'],
                'az': data['az']
            }
        
        # Sort by total cost
        top_instances = sorted(instance_total_costs.items(), 
                              key=lambda x: x[1]['total_cost'], reverse=True)[:15]
        
        instance_data = [
            [Paragraph('<b>Rank</b>', cell_style), 
             Paragraph('<b>Instance ID</b>', cell_style), 
             Paragraph('<b>AZ</b>', cell_style),
             Paragraph('<b>Internet (GB)</b>', cell_style), 
             Paragraph('<b>Inter-AZ (GB)</b>', cell_style), 
             Paragraph('<b>Intra-AZ (GB)</b>', cell_style),
             Paragraph('<b>Total Cost (USD)</b>', cell_style), 
             Paragraph('<b>ECS Services</b>', cell_style)]
        ]
        
        for i, (instance_id, data) in enumerate(top_instances, 1):
            ecs_str = ', '.join(list(data['ecs_services'])[:2]) if data['ecs_services'] else 'None'
            if len(data['ecs_services']) > 2:
                ecs_str += f" (+{len(data['ecs_services'])-2})"
            
            instance_data.append([
                Paragraph(str(i), cell_style),
                Paragraph(instance_id.replace('i-', ''), cell_style),
                Paragraph(data['az'], cell_style),
                Paragraph(f"{data['internet_gb']:.2f}", cell_style),
                Paragraph(f"{data['inter_az_gb']:.2f}", cell_style),
                Paragraph(f"{data['intra_az_gb']:.2f}", cell_style),
                Paragraph(f"${data['total_cost']:.2f}", cell_style),
                Paragraph(ecs_str, cell_style)
            ])
        
        instance_table = Table(instance_data, colWidths=[0.3*inch, 1*inch, 0.6*inch, 0.8*inch, 0.8*inch, 0.8*inch, 0.8*inch, 1.5*inch], 
                              repeatRows=1)
        instance_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4472C4')),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#F8F9FA')),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8F9FA')])
        ]))
        story.append(instance_table)
    
    story.append(PageBreak())
    
    # DETAILED INTERNET EGRESS ANALYSIS
    story.append(Paragraph("DETAILED INTERNET EGRESS ANALYSIS", heading_style))
    
    if analysis['internet_source_details']:
        # Get top 5 sources by total bytes
        top_internet_sources = sorted(analysis['internet_source_details'].items(), 
                                     key=lambda x: x[1]['total_bytes'], reverse=True)[:5]
        
        story.append(Paragraph("Top 5 Source IPs for Internet Egress Traffic", 
                              ParagraphStyle('SubHeading', parent=styles['Normal'], fontSize=12, 
                                           textColor=colors.HexColor('#2E5984'), fontName='Helvetica-Bold')))
        story.append(Spacer(1, 0.1 * inch))
        
        # Summary table of top 5 sources
        internet_summary_data = [
            [Paragraph('<b>Rank</b>', cell_style), 
             Paragraph('<b>Source IP</b>', cell_style), 
             Paragraph('<b>Data (GB)</b>', cell_style), 
             Paragraph('<b>Cost (USD)</b>', cell_style), 
             Paragraph('<b>Connections</b>', cell_style), 
             Paragraph('<b>Destinations</b>', cell_style), 
             Paragraph('<b>Instances</b>', cell_style)]
        ]
        
        for i, (src_ip, data) in enumerate(top_internet_sources, 1):
            cost, gb = calculate_internet_transfer_cost(data['total_bytes'])
            instances_str = ', '.join(list(data['instances'])[:2]) if data['instances'] else 'None'
            if len(data['instances']) > 2:
                instances_str += f" (+{len(data['instances'])-2})"
            
            internet_summary_data.append([
                Paragraph(str(i), cell_style),
                Paragraph(src_ip, cell_style),
                Paragraph(f"{gb:.2f}", cell_style),
                Paragraph(f"${cost:.2f}", cell_style),
                Paragraph(f"{data['total_connections']:,}", cell_style),
                Paragraph(f"{len(data['destinations'])}", cell_style),
                Paragraph(instances_str, cell_style)
            ])
        
        internet_summary_table = Table(internet_summary_data, 
                                     colWidths=[0.4*inch, 1.4*inch, 0.8*inch, 0.8*inch, 0.8*inch, 0.8*inch, 1.2*inch])
        internet_summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#E74C3C')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#FADBD8')),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
        ]))
        story.append(internet_summary_table)
        story.append(PageBreak())
        
        # Detailed breakdown for each top source
        for i, (src_ip, src_data) in enumerate(top_internet_sources, 1):
            story.append(Paragraph(f"#{i}. INTERNET EGRESS: Source IP {src_ip}", 
                                  ParagraphStyle('SourceHeader', parent=styles['Normal'], fontSize=14, 
                                               textColor=colors.HexColor('#E74C3C'), fontName='Helvetica-Bold')))
            
            src_cost, src_gb = calculate_internet_transfer_cost(src_data['total_bytes'])
            instances_info = f"Instances: {', '.join(list(src_data['instances'])[:3])}" if src_data['instances'] else "No instances"
            if len(src_data['instances']) > 3:
                instances_info += f" (+{len(src_data['instances'])-3} more)"
            
            ecs_info = f"ECS Services: {', '.join(list(src_data['ecs_services'])[:3])}" if src_data['ecs_services'] else "No ECS services"
            if len(src_data['ecs_services']) > 3:
                ecs_info += f" (+{len(src_data['ecs_services'])-3} more)"
            
            summary_info = f"""
            <b>Summary:</b> {src_gb:.2f} GB, ${src_cost:.2f}, {src_data['total_connections']:,} connections to {len(src_data['destinations'])} destinations<br/>
            {instances_info}<br/>
            {ecs_info}
            """
            story.append(Paragraph(summary_info, styles['Normal']))
            story.append(Spacer(1, 0.1 * inch))
            
            # Top 10 destinations for this source
            top_destinations = sorted(src_data['destinations'].items(), 
                                    key=lambda x: x[1]['bytes'], reverse=True)[:10]
            
            dest_data = [
                [Paragraph('<b>Rank</b>', cell_style), 
                 Paragraph('<b>Destination IP</b>', cell_style), 
                 Paragraph('<b>Data (GB)</b>', cell_style), 
                 Paragraph('<b>Cost (USD)</b>', cell_style), 
                 Paragraph('<b>Connections</b>', cell_style), 
                 Paragraph('<b>% of Source</b>', cell_style)]
            ]
            
            for j, (dst_ip, dst_data) in enumerate(top_destinations, 1):
                dst_cost, dst_gb = calculate_internet_transfer_cost(dst_data['bytes'])
                percent_of_source = (dst_data['bytes'] / src_data['total_bytes']) * 100
                
                dest_data.append([
                    Paragraph(str(j), cell_style),
                    Paragraph(dst_ip, cell_style),
                    Paragraph(f"{dst_gb:.2f}", cell_style),
                    Paragraph(f"${dst_cost:.2f}", cell_style),
                    Paragraph(f"{dst_data['connections']:,}", cell_style),
                    Paragraph(f"{percent_of_source:.1f}%", cell_style)
                ])
            
            dest_table = Table(dest_data, colWidths=[0.4*inch, 1.8*inch, 0.8*inch, 0.8*inch, 0.8*inch, 0.8*inch])
            dest_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#F8C471')),
                ('BACKGROUND', (0, 1), (-1, -1), colors.white),
                ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#CCCCCC')),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
                ('FONTSIZE', (0, 0), (-1, -1), 8),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#FEF9E7')])
            ]))
            story.append(dest_table)
            
            if i < len(top_internet_sources):
                story.append(PageBreak())
    
    story.append(PageBreak())
    
    # DETAILED INTER-AZ TRANSFER ANALYSIS  
    story.append(Paragraph("DETAILED INTER-AZ TRANSFER ANALYSIS", heading_style))
    
    if analysis['inter_az_source_details']:
        # Get top 5 sources by total bytes
        top_inter_az_sources = sorted(analysis['inter_az_source_details'].items(), 
                                     key=lambda x: x[1]['total_bytes'], reverse=True)[:5]
        
        story.append(Paragraph("Top 5 Source IPs for Inter-AZ Transfer Traffic", 
                              ParagraphStyle('SubHeading', parent=styles['Normal'], fontSize=12, 
                                           textColor=colors.HexColor('#2E5984'), fontName='Helvetica-Bold')))
        story.append(Spacer(1, 0.1 * inch))
        
        # Summary table of top 5 sources
        inter_az_summary_data = [
            [Paragraph('<b>Rank</b>', cell_style), 
             Paragraph('<b>Source IP</b>', cell_style), 
             Paragraph('<b>Source AZ</b>', cell_style),
             Paragraph('<b>Data (GB)</b>', cell_style), 
             Paragraph('<b>Cost (USD)</b>', cell_style), 
             Paragraph('<b>Connections</b>', cell_style), 
             Paragraph('<b>Destinations</b>', cell_style)]
        ]
        
        for i, (src_ip, data) in enumerate(top_inter_az_sources, 1):
            cost, gb = calculate_inter_az_cost(data['total_bytes'])
            
            inter_az_summary_data.append([
                Paragraph(str(i), cell_style),
                Paragraph(src_ip, cell_style),
                Paragraph(data.get('src_az', 'Unknown'), cell_style),
                Paragraph(f"{gb:.2f}", cell_style),
                Paragraph(f"${cost:.2f}", cell_style),
                Paragraph(f"{data['total_connections']:,}", cell_style),
                Paragraph(f"{len(data['destinations'])}", cell_style)
            ])
        
        inter_az_summary_table = Table(inter_az_summary_data, 
                                     colWidths=[0.4*inch, 1.4*inch, 0.8*inch, 0.8*inch, 0.8*inch, 0.8*inch, 0.8*inch])
        inter_az_summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#3498DB')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#D6EAF8')),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
        ]))
        story.append(inter_az_summary_table)
        story.append(PageBreak())
        
        # Detailed breakdown for each top source
        for i, (src_ip, src_data) in enumerate(top_inter_az_sources, 1):
            story.append(Paragraph(f"#{i}. INTER-AZ TRANSFER: Source IP {src_ip}", 
                                  ParagraphStyle('SourceHeader', parent=styles['Normal'], fontSize=14, 
                                               textColor=colors.HexColor('#3498DB'), fontName='Helvetica-Bold')))
            
            src_cost, src_gb = calculate_inter_az_cost(src_data['total_bytes'])
            src_az = src_data.get('src_az', 'Unknown')
            instances_info = f"Instances: {', '.join(list(src_data['instances'])[:3])}" if src_data['instances'] else "No instances"
            if len(src_data['instances']) > 3:
                instances_info += f" (+{len(src_data['instances'])-3} more)"
            
            ecs_info = f"ECS Services: {', '.join(list(src_data['ecs_services'])[:3])}" if src_data['ecs_services'] else "No ECS services"
            if len(src_data['ecs_services']) > 3:
                ecs_info += f" (+{len(src_data['ecs_services'])-3} more)"
            
            summary_info = f"""
            <b>Summary:</b> {src_gb:.2f} GB, ${src_cost:.2f}, {src_data['total_connections']:,} connections from {src_az} to {len(src_data['destinations'])} destinations<br/>
            {instances_info}<br/>
            {ecs_info}
            """
            story.append(Paragraph(summary_info, styles['Normal']))
            story.append(Spacer(1, 0.1 * inch))
            
            # Top 10 destinations for this source
            top_destinations = sorted(src_data['destinations'].items(), 
                                    key=lambda x: x[1]['bytes'], reverse=True)[:10]
            
            dest_data = [
                [Paragraph('<b>Rank</b>', cell_style), 
                 Paragraph('<b>Destination IP</b>', cell_style), 
                 Paragraph('<b>Dest AZ</b>', cell_style),
                 Paragraph('<b>Data (GB)</b>', cell_style), 
                 Paragraph('<b>Cost (USD)</b>', cell_style), 
                 Paragraph('<b>Connections</b>', cell_style), 
                 Paragraph('<b>% of Source</b>', cell_style)]
            ]
            
            for j, (dst_ip, dst_data) in enumerate(top_destinations, 1):
                dst_cost, dst_gb = calculate_inter_az_cost(dst_data['bytes'])
                percent_of_source = (dst_data['bytes'] / src_data['total_bytes']) * 100
                dst_az = dst_data.get('dst_az', 'Unknown')
                
                dest_data.append([
                    Paragraph(str(j), cell_style),
                    Paragraph(dst_ip, cell_style),
                    Paragraph(dst_az, cell_style),
                    Paragraph(f"{dst_gb:.2f}", cell_style),
                    Paragraph(f"${dst_cost:.2f}", cell_style),
                    Paragraph(f"{dst_data['connections']:,}", cell_style),
                    Paragraph(f"{percent_of_source:.1f}%", cell_style)
                ])
            
            dest_table = Table(dest_data, colWidths=[0.4*inch, 1.4*inch, 0.7*inch, 0.7*inch, 0.7*inch, 0.7*inch, 0.7*inch])
            dest_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#85C1E9')),
                ('BACKGROUND', (0, 1), (-1, -1), colors.white),
                ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#CCCCCC')),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
                ('FONTSIZE', (0, 0), (-1, -1), 8),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#EBF5FB')])
            ]))
            story.append(dest_table)
            
            if i < len(top_inter_az_sources):
                story.append(PageBreak())
    
    story.append(PageBreak())
    
    # ECS Services cost analysis
    if analysis['ecs_costs']:
        story.append(Paragraph("ECS Services Data Transfer Cost Analysis", heading_style))
        
        # Calculate total cost per ECS service
        ecs_total_costs = {}
        for ecs_service, data in analysis['ecs_costs'].items():
            internet_cost = calculate_internet_transfer_cost(data['internet_bytes'])[0]
            inter_az_cost = calculate_inter_az_cost(data['inter_az_bytes'])[0]
            total_cost_ecs = internet_cost + inter_az_cost
            ecs_total_costs[ecs_service] = {
                'total_cost': total_cost_ecs,
                'internet_cost': internet_cost,
                'inter_az_cost': inter_az_cost,
                'internet_gb': data['internet_bytes'] / (1024**3),
                'inter_az_gb': data['inter_az_bytes'] / (1024**3),
                'intra_az_gb': data['intra_az_bytes'] / (1024**3),
                'instances': data['instances']
            }
        
        # Sort by total cost
        top_ecs = sorted(ecs_total_costs.items(), 
                        key=lambda x: x[1]['total_cost'], reverse=True)[:10]
        
        ecs_data = [
            [Paragraph('<b>Rank</b>', cell_style), 
             Paragraph('<b>ECS Service</b>', cell_style), 
             Paragraph('<b>Internet (GB)</b>', cell_style), 
             Paragraph('<b>Inter-AZ (GB)</b>', cell_style), 
             Paragraph('<b>Total Cost (USD)</b>', cell_style), 
             Paragraph('<b>Instances</b>', cell_style)]
        ]
        
        for i, (ecs_service, data) in enumerate(top_ecs, 1):
            instance_count = len(data['instances'])
            
            ecs_data.append([
                Paragraph(str(i), cell_style),
                Paragraph(ecs_service, cell_style),
                Paragraph(f"{data['internet_gb']:.2f}", cell_style),
                Paragraph(f"{data['inter_az_gb']:.2f}", cell_style),
                Paragraph(f"${data['total_cost']:.2f}", cell_style),
                Paragraph(f"{instance_count}", cell_style)
            ])
        
        ecs_table = Table(ecs_data, colWidths=[0.4*inch, 2*inch, 0.9*inch, 0.9*inch, 0.9*inch, 0.8*inch], 
                         repeatRows=1)
        ecs_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4472C4')),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#F8F9FA')),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8F9FA')])
        ]))
        story.append(ecs_table)
    
    doc.build(story)
    print(f"Comprehensive cost analysis report generated: {output_file}")

def find_log_files(root_dir):
    """Find all gzipped log files."""
    log_files = []
    for root, _, files in os.walk(root_dir):
        for file in files:
            if file.endswith('.log.gz'):
                log_files.append(os.path.join(root, file))
    return log_files

def main():
    print("Starting Comprehensive AWS Data Transfer Cost Analysis...")
    start_time = time.time()
    
    log_dir = "/Users/birendra/Desktop/subnet_vpc_analysis/downloaded_data"
    log_files = find_log_files(log_dir)
    
    if not log_files:
        print("No log files found.")
        return
    
    print(f"Found {len(log_files)} log files to process")
    
    # Use multiprocessing
    num_processes = min(mp.cpu_count(), len(log_files))
    print(f"Using {num_processes} processes for parallel processing")
    
    with mp.Pool(processes=num_processes) as pool:
        batch_size = 50
        all_results = []
        
        for i in range(0, len(log_files), batch_size):
            batch = log_files[i:i + batch_size]
            print(f"Processing batch {i//batch_size + 1}/{(len(log_files) + batch_size - 1)//batch_size} ({len(batch)} files)")
            
            batch_results = pool.map(process_log_file_detailed, batch)
            all_results.extend(batch_results)
            
            processed = min(i + batch_size, len(log_files))
            print(f"Progress: {processed}/{len(log_files)} files ({processed/len(log_files)*100:.1f}%)")
    
    print("Merging comprehensive results...")
    merged_results = merge_comprehensive_cost_results(all_results)
    
    print("Generating comprehensive cost report...")
    generate_detailed_cost_report(merged_results, "vpc_detailed_cost_analysis_report.pdf")
    
    end_time = time.time()
    print(f"Comprehensive cost analysis completed in {end_time - start_time:.2f} seconds")
    
    # Print detailed summary
    internet_cost, internet_gb = calculate_internet_transfer_cost(merged_results['internet_egress']['bytes'])
    inter_az_cost, inter_az_gb = calculate_inter_az_cost(merged_results['inter_az_transfer']['bytes'])
    intra_az_gb = merged_results['intra_az_transfer']['bytes'] / (1024**3)
    internet_ingress_gb = merged_results['internet_ingress']['bytes'] / (1024**3)
    total_cost = internet_cost + inter_az_cost
    total_gb = merged_results['total_bytes'] / (1024**3)
    
    print("\n" + "="*90)
    print("COMPREHENSIVE AWS DATA TRANSFER COST ANALYSIS SUMMARY")
    print("="*90)
    print(f"Files processed: {merged_results['total_files']:,}")
    print(f"Total flow records: {merged_results['total_records']:,}")
    print(f"Total data volume: {total_gb:.2f} GB")
    print(f"")
    print(f"TRANSFER TYPE BREAKDOWN:")
    print(f"  Internet Egress (Billable): {internet_gb:.2f} GB - ${internet_cost:.2f} ({(internet_gb/total_gb*100):.1f}%)")
    print(f"  Inter-AZ Transfer (Billable): {inter_az_gb:.2f} GB - ${inter_az_cost:.2f} ({(inter_az_gb/total_gb*100):.1f}%)")
    print(f"  Intra-AZ Transfer (Free): {intra_az_gb:.2f} GB - $0.00 ({(intra_az_gb/total_gb*100):.1f}%)")
    print(f"  Internet Ingress (Free): {internet_ingress_gb:.2f} GB - $0.00 ({(internet_ingress_gb/total_gb*100):.1f}%)")
    print(f"")
    print(f"COST SUMMARY:")
    print(f"  Total billable data: {internet_gb + inter_az_gb:.2f} GB ({((internet_gb + inter_az_gb)/total_gb*100):.1f}% of total)")
    print(f"  Total billable cost: ${total_cost:.2f}")
    print(f"  Average cost per GB: ${total_cost/total_gb:.3f}")
    print(f"  Cost efficiency: {((total_gb - internet_gb - inter_az_gb)/total_gb*100):.1f}% of data transfer is free")

if __name__ == "__main__":
    main()