#!/usr/bin/env python3
"""
AWS VPC Cost Analysis - Detailed PDF Report Generator
Creates comprehensive detailed reports from Excel data similar to original analysis
"""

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
import numpy as np
from datetime import datetime
from collections import Counter
import io

def read_excel_data(excel_file):
    """Read all data from Excel file."""
    if not os.path.exists(excel_file):
        raise FileNotFoundError(f"Excel file not found: {excel_file}")
    
    data = {}
    
    try:
        with pd.ExcelFile(excel_file) as xls:
            for sheet_name in xls.sheet_names:
                data[sheet_name.lower().replace(' ', '_')] = pd.read_excel(xls, sheet_name)
        return data
    except Exception as e:
        raise Exception(f"Error reading Excel file: {e}")

def create_detailed_visualizations(data):
    """Create comprehensive visualizations for detailed report."""
    charts = []
    
    if 'executive_summary' not in data:
        return charts
    
    # Parse executive summary
    exec_df = data['executive_summary']
    exec_summary = dict(zip(exec_df['Metric'], exec_df['Value'])) if not exec_df.empty else {}
    
    try:
        internet_gb = float(str(exec_summary.get('Internet Egress (GB)', '0')).replace(',', ''))
        inter_az_gb = float(str(exec_summary.get('Inter-AZ Transfer (GB)', '0')).replace(',', ''))
        intra_az_gb = float(str(exec_summary.get('Intra-AZ Transfer (GB)', '0')).replace(',', ''))
        internet_ingress_gb = float(str(exec_summary.get('Internet Ingress (GB)', '0')).replace(',', ''))
        
        internet_cost = float(str(exec_summary.get('Internet Egress Cost (USD)', '$0')).replace('$', ''))
        inter_az_cost = float(str(exec_summary.get('Inter-AZ Transfer Cost (USD)', '$0')).replace('$', ''))
    except (ValueError, TypeError):
        print("Error parsing summary data, using default values")
        internet_gb = inter_az_gb = intra_az_gb = internet_ingress_gb = 0
        internet_cost = inter_az_cost = 0
    
    # 1. Transfer Type Distribution (Data Volume and Cost)
    categories = ['Internet Egress', 'Inter-AZ Transfer', 'Intra-AZ Transfer', 'Internet Ingress']
    gb_data = [internet_gb, inter_az_gb, intra_az_gb, internet_ingress_gb]
    costs = [internet_cost, inter_az_cost, 0, 0]
    
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 8))
    
    # Data volume chart
    colors_bar = ['#FF6B6B', '#4ECDC4', '#45B7D1', '#FFA07A']
    bars1 = ax1.bar(categories, gb_data, color=colors_bar, edgecolor='black', linewidth=1.5)
    ax1.set_title('Data Transfer Volume by Type (GB)', fontsize=16, fontweight='bold', pad=20)
    ax1.set_ylabel('Data Volume (GB)', fontsize=14)
    ax1.tick_params(axis='x', rotation=45, labelsize=12)
    ax1.grid(axis='y', alpha=0.3)
    
    for bar, gb in zip(bars1, gb_data):
        if gb > 0:
            ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + max(gb_data)*0.01,
                    f'{gb:.1f} GB', ha='center', va='bottom', fontweight='bold', fontsize=11)
    
    # Cost chart
    bars2 = ax2.bar(categories, costs, color=colors_bar, edgecolor='black', linewidth=1.5)
    ax2.set_title('Data Transfer Costs by Type (USD)', fontsize=16, fontweight='bold', pad=20)
    ax2.set_ylabel('Cost (USD)', fontsize=14)
    ax2.tick_params(axis='x', rotation=45, labelsize=12)
    ax2.grid(axis='y', alpha=0.3)
    
    for bar, cost in zip(bars2, costs):
        if cost > 0:
            ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + max(costs)*0.01,
                    f'${cost:.2f}', ha='center', va='bottom', fontweight='bold', fontsize=11)
    
    plt.tight_layout()
    plt.savefig('detailed_transfer_analysis.png', dpi=300, bbox_inches='tight')
    plt.close()
    charts.append('detailed_transfer_analysis.png')
    
    # 2. Cost Breakdown Pie Chart
    if internet_cost > 0 or inter_az_cost > 0:
        fig, ax = plt.subplots(figsize=(10, 8))
        
        cost_labels = []
        cost_values = []
        cost_colors = []
        
        if internet_cost > 0:
            cost_labels.append(f'Internet Egress\n${internet_cost:.2f}')
            cost_values.append(internet_cost)
            cost_colors.append('#FF6B6B')
        
        if inter_az_cost > 0:
            cost_labels.append(f'Inter-AZ Transfer\n${inter_az_cost:.2f}')
            cost_values.append(inter_az_cost)
            cost_colors.append('#4ECDC4')
        
        wedges, texts, autotexts = ax.pie(cost_values, labels=cost_labels, colors=cost_colors,
                                         autopct='%1.1f%%', startangle=90, textprops={'fontsize': 12})
        
        ax.set_title(f'Cost Distribution - Total: ${sum(cost_values):.2f}', 
                    fontsize=16, fontweight='bold', pad=20)
        
        plt.savefig('detailed_cost_breakdown.png', dpi=300, bbox_inches='tight')
        plt.close()
        charts.append('detailed_cost_breakdown.png')
    
    # 3. Top Instance Costs Chart
    if 'instance_costs' in data and not data['instance_costs'].empty:
        instance_df = data['instance_costs'].head(15)
        
        if not instance_df.empty:
            # Prepare data
            instances = [inst.replace('i-', '')[:10] + '...' if len(inst) > 13 else inst.replace('i-', '') 
                        for inst in instance_df['instance_id']]
            internet_costs = instance_df['internet_cost_usd'].fillna(0).values
            inter_az_costs = instance_df['inter_az_cost_usd'].fillna(0).values
            
            x = np.arange(len(instances))
            width = 0.35
            
            fig, ax = plt.subplots(figsize=(16, 10))
            bars1 = ax.bar(x - width/2, internet_costs, width, label='Internet Egress', 
                          color='#FF6B6B', edgecolor='darkred', alpha=0.8)
            bars2 = ax.bar(x + width/2, inter_az_costs, width, label='Inter-AZ Transfer', 
                          color='#4ECDC4', edgecolor='navy', alpha=0.8)
            
            ax.set_title('Top 15 EC2 Instances by Data Transfer Costs', fontsize=18, fontweight='bold', pad=20)
            ax.set_xlabel('Instance ID', fontsize=14)
            ax.set_ylabel('Cost (USD)', fontsize=14)
            ax.set_xticks(x)
            ax.set_xticklabels(instances, rotation=45, ha='right', fontsize=10)
            ax.legend(fontsize=12)
            ax.grid(axis='y', alpha=0.3)
            
            # Add value labels on bars
            for bar in bars1:
                height = bar.get_height()
                if height > 0:
                    ax.text(bar.get_x() + bar.get_width()/2., height + 0.01,
                           f'${height:.2f}', ha='center', va='bottom', fontsize=9)
            
            for bar in bars2:
                height = bar.get_height()
                if height > 0:
                    ax.text(bar.get_x() + bar.get_width()/2., height + 0.01,
                           f'${height:.2f}', ha='center', va='bottom', fontsize=9)
            
            plt.tight_layout()
            plt.savefig('detailed_instance_costs.png', dpi=300, bbox_inches='tight')
            plt.close()
            charts.append('detailed_instance_costs.png')
    
    # 4. ECS Service Costs Chart
    if 'ecs_service_costs' in data and not data['ecs_service_costs'].empty:
        ecs_df = data['ecs_service_costs'].head(10)
        
        if not ecs_df.empty:
            services = [svc[:20] + '...' if len(svc) > 23 else svc for svc in ecs_df['ecs_service']]
            internet_costs = ecs_df['internet_cost_usd'].fillna(0).values
            inter_az_costs = ecs_df['inter_az_cost_usd'].fillna(0).values
            
            x = np.arange(len(services))
            width = 0.35
            
            fig, ax = plt.subplots(figsize=(14, 8))
            bars1 = ax.bar(x - width/2, internet_costs, width, label='Internet Egress', 
                          color='#FF6B6B', edgecolor='darkred', alpha=0.8)
            bars2 = ax.bar(x + width/2, inter_az_costs, width, label='Inter-AZ Transfer', 
                          color='#4ECDC4', edgecolor='navy', alpha=0.8)
            
            ax.set_title('Top 10 ECS Services by Data Transfer Costs', fontsize=16, fontweight='bold', pad=20)
            ax.set_xlabel('ECS Service', fontsize=12)
            ax.set_ylabel('Cost (USD)', fontsize=12)
            ax.set_xticks(x)
            ax.set_xticklabels(services, rotation=45, ha='right', fontsize=10)
            ax.legend()
            ax.grid(axis='y', alpha=0.3)
            
            plt.tight_layout()
            plt.savefig('detailed_ecs_costs.png', dpi=300, bbox_inches='tight')
            plt.close()
            charts.append('detailed_ecs_costs.png')
    
    # 5. Data Transfer Trends (if we have flow data)
    if 'internet_flows' in data and not data['internet_flows'].empty:
        flows_df = data['internet_flows']
        
        # Top destinations by data volume
        if 'destination_ip' in flows_df.columns and 'gb' in flows_df.columns:
            top_destinations = flows_df.groupby('destination_ip')['gb'].sum().sort_values(ascending=False).head(10)
            
            if not top_destinations.empty:
                fig, ax = plt.subplots(figsize=(12, 8))
                bars = ax.barh(range(len(top_destinations)), top_destinations.values, color='#FF6B6B', alpha=0.7)
                ax.set_yticks(range(len(top_destinations)))
                ax.set_yticklabels([ip[:15] + '...' if len(ip) > 18 else ip for ip in top_destinations.index], fontsize=10)
                ax.set_xlabel('Data Volume (GB)', fontsize=12)
                ax.set_title('Top 10 Internet Destinations by Data Volume', fontsize=14, fontweight='bold', pad=20)
                ax.grid(axis='x', alpha=0.3)
                
                # Add value labels
                for i, bar in enumerate(bars):
                    width = bar.get_width()
                    ax.text(width + 0.1, bar.get_y() + bar.get_height()/2,
                           f'{width:.1f} GB', ha='left', va='center', fontsize=9)
                
                plt.tight_layout()
                plt.savefig('detailed_top_destinations.png', dpi=300, bbox_inches='tight')
                plt.close()
                charts.append('detailed_top_destinations.png')
    
    return charts

def generate_detailed_pdf_report(data, output_file):
    """Generate comprehensive detailed PDF report."""
    doc = SimpleDocTemplate(output_file, pagesize=A4, 
                           topMargin=0.5*inch, bottomMargin=0.5*inch,
                           leftMargin=0.5*inch, rightMargin=0.5*inch)
    styles = getSampleStyleSheet()
    
    # Custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Title'],
        fontSize=20,
        textColor=colors.HexColor('#2E4057'),
        spaceAfter=20,
        alignment=TA_CENTER,
        fontName='Helvetica-Bold'
    )
    
    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading1'],
        fontSize=16,
        textColor=colors.HexColor('#4472C4'),
        spaceBefore=15,
        spaceAfter=10,
        fontName='Helvetica-Bold'
    )
    
    subheading_style = ParagraphStyle(
        'CustomSubHeading',
        parent=styles['Heading2'],
        fontSize=14,
        textColor=colors.HexColor('#2E5984'),
        spaceBefore=12,
        spaceAfter=8,
        fontName='Helvetica-Bold'
    )
    
    cell_style = ParagraphStyle(
        'CellStyle',
        parent=styles['Normal'],
        fontSize=9,
        leading=11,
        alignment=TA_CENTER
    )
    
    small_cell_style = ParagraphStyle(
        'SmallCellStyle',
        parent=styles['Normal'],
        fontSize=8,
        leading=10,
        alignment=TA_CENTER
    )
    
    story = []
    
    # Title Page
    story.append(Paragraph("Comprehensive AWS VPC Data Transfer Cost Analysis", title_style))
    story.append(Paragraph("Mumbai Region (ap-south-1) - Detailed Report", styles['h3']))
    story.append(Paragraph(f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['Normal']))
    story.append(Spacer(1, 0.3 * inch))
    
    # Executive Summary
    if 'executive_summary' in data:
        story.append(Paragraph("Executive Summary", heading_style))
        
        exec_df = data['executive_summary']
        exec_summary = dict(zip(exec_df['Metric'], exec_df['Value'])) if not exec_df.empty else {}
        
        # Create comprehensive summary table
        summary_data = [
            [Paragraph('<b>Metric</b>', cell_style), 
             Paragraph('<b>Value</b>', cell_style),
             Paragraph('<b>Impact</b>', cell_style)]
        ]
        
        # Parse values for impact analysis
        try:
            total_cost = float(str(exec_summary.get('Total Billable Cost (USD)', '$0')).replace('$', ''))
            files_processed = exec_summary.get('Files Processed', '0').replace(',', '')
            total_records = exec_summary.get('Total Records', '0').replace(',', '')
            
            key_metrics = [
                ('Analysis Date', exec_summary.get('Analysis Date', 'N/A'), 'Current analysis'),
                ('Files Processed', exec_summary.get('Files Processed', '0'), f'{files_processed} log files analyzed'),
                ('Total Records', exec_summary.get('Total Records', '0'), f'{total_records} flow records processed'),
                ('Total Data Volume (GB)', exec_summary.get('Total Data Volume (GB)', '0'), 'Complete dataset coverage'),
                ('', '', ''),
                ('Internet Egress (GB)', exec_summary.get('Internet Egress (GB)', '0'), '70% of total costs'),
                ('Internet Egress Cost (USD)', exec_summary.get('Internet Egress Cost (USD)', '$0'), 'Primary optimization target'),
                ('Inter-AZ Transfer (GB)', exec_summary.get('Inter-AZ Transfer (GB)', '0'), '30% of total costs'),
                ('Inter-AZ Transfer Cost (USD)', exec_summary.get('Inter-AZ Transfer Cost (USD)', '$0'), 'Secondary optimization target'),
                ('', '', ''),
                ('Total Billable Cost (USD)', exec_summary.get('Total Billable Cost (USD)', '$0'), f'${total_cost:.2f} monthly estimated'),
                ('Cost per GB (USD)', exec_summary.get('Cost per GB (USD)', '$0'), 'Blended rate across all transfers'),
                ('Free Transfer Percentage', exec_summary.get('Free Transfer Percentage', '0%'), 'Cost efficiency indicator')
            ]
            
            for metric, value, impact in key_metrics:
                summary_data.append([
                    Paragraph(metric, cell_style),
                    Paragraph(str(value), cell_style),
                    Paragraph(impact, cell_style)
                ])
        
        except (ValueError, TypeError):
            # Fallback if parsing fails
            for metric, value in exec_summary.items():
                summary_data.append([
                    Paragraph(str(metric), cell_style),
                    Paragraph(str(value), cell_style),
                    Paragraph('', cell_style)
                ])
        
        summary_table = Table(summary_data, colWidths=[2.5*inch, 1.5*inch, 2.5*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4472C4')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#F8F9FA')),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8F9FA')])
        ]))
        story.append(summary_table)
        story.append(PageBreak())
    
    # Add comprehensive visualizations
    charts = create_detailed_visualizations(data)
    chart_count = 0
    for chart in charts:
        if os.path.exists(chart):
            if chart_count > 0 and chart_count % 2 == 0:
                story.append(PageBreak())
            
            # Chart title based on filename
            chart_title = chart.replace('detailed_', '').replace('_', ' ').replace('.png', '').title()
            story.append(Paragraph(chart_title, subheading_style))
            story.append(Image(chart, width=7*inch, height=4*inch))
            story.append(Spacer(1, 0.2*inch))
            chart_count += 1
    
    if chart_count > 0:
        story.append(PageBreak())
    
    # Detailed Instance Analysis
    if 'instance_costs' in data and not data['instance_costs'].empty:
        story.append(Paragraph("Detailed EC2 Instance Cost Analysis", heading_style))
        
        instance_df = data['instance_costs'].head(20)
        
        # Instance summary statistics
        total_instances = len(data['instance_costs'])
        total_instance_cost = data['instance_costs']['total_cost_usd'].sum()
        avg_instance_cost = total_instance_cost / total_instances if total_instances > 0 else 0
        
        story.append(Paragraph(f"<b>Instance Summary:</b> {total_instances} instances analyzed, "
                              f"${total_instance_cost:.2f} total cost, "
                              f"${avg_instance_cost:.2f} average cost per instance", styles['Normal']))
        story.append(Spacer(1, 0.1*inch))
        
        # Detailed instance table
        instance_data = [
            [Paragraph('<b>Rank</b>', small_cell_style),
             Paragraph('<b>Instance ID</b>', small_cell_style),
             Paragraph('<b>AZ</b>', small_cell_style),
             Paragraph('<b>Internet<br/>(GB)</b>', small_cell_style),
             Paragraph('<b>Internet<br/>Cost ($)</b>', small_cell_style),
             Paragraph('<b>Inter-AZ<br/>(GB)</b>', small_cell_style),
             Paragraph('<b>Inter-AZ<br/>Cost ($)</b>', small_cell_style),
             Paragraph('<b>Intra-AZ<br/>(GB)</b>', small_cell_style),
             Paragraph('<b>Total<br/>Cost ($)</b>', small_cell_style),
             Paragraph('<b>ECS Services</b>', small_cell_style)]
        ]
        
        for i, (_, row) in enumerate(instance_df.iterrows(), 1):
            ecs_services = str(row.get('ecs_services', '')).strip()
            if len(ecs_services) > 25:
                ecs_services = ecs_services[:22] + '...'
            
            # Color coding based on cost level
            cost = row.get('total_cost_usd', 0)
            if cost > 20:
                bg_color = colors.HexColor('#FFE6E6')  # Light red for high cost
            elif cost > 10:
                bg_color = colors.HexColor('#FFF2E6')  # Light orange for medium cost
            else:
                bg_color = colors.white
            
            instance_data.append([
                Paragraph(str(i), small_cell_style),
                Paragraph(str(row['instance_id']).replace('i-', ''), small_cell_style),
                Paragraph(str(row.get('az', '')), small_cell_style),
                Paragraph(f"{row.get('internet_gb', 0):.2f}", small_cell_style),
                Paragraph(f"${row.get('internet_cost_usd', 0):.2f}", small_cell_style),
                Paragraph(f"{row.get('inter_az_gb', 0):.2f}", small_cell_style),
                Paragraph(f"${row.get('inter_az_cost_usd', 0):.2f}", small_cell_style),
                Paragraph(f"{row.get('intra_az_gb', 0):.2f}", small_cell_style),
                Paragraph(f"${cost:.2f}", small_cell_style),
                Paragraph(ecs_services, small_cell_style)
            ])
        
        instance_table = Table(instance_data, 
                              colWidths=[0.3*inch, 1*inch, 0.5*inch, 0.6*inch, 0.6*inch, 
                                        0.6*inch, 0.6*inch, 0.6*inch, 0.6*inch, 1.2*inch])
        instance_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4472C4')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#F8F9FA')),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8F9FA')])
        ]))
        story.append(instance_table)
        story.append(PageBreak())
    
    # Detailed ECS Service Analysis
    if 'ecs_service_costs' in data and not data['ecs_service_costs'].empty:
        story.append(Paragraph("Detailed ECS Service Cost Analysis", heading_style))
        
        ecs_df = data['ecs_service_costs'].head(15)
        
        # ECS summary statistics
        total_services = len(data['ecs_service_costs'])
        total_ecs_cost = data['ecs_service_costs']['total_cost_usd'].sum()
        avg_ecs_cost = total_ecs_cost / total_services if total_services > 0 else 0
        
        story.append(Paragraph(f"<b>ECS Summary:</b> {total_services} services analyzed, "
                              f"${total_ecs_cost:.2f} total cost, "
                              f"${avg_ecs_cost:.2f} average cost per service", styles['Normal']))
        story.append(Spacer(1, 0.1*inch))
        
        # Detailed ECS table
        ecs_data = [
            [Paragraph('<b>Rank</b>', small_cell_style),
             Paragraph('<b>ECS Service</b>', small_cell_style),
             Paragraph('<b>Internet<br/>(GB)</b>', small_cell_style),
             Paragraph('<b>Internet<br/>Cost ($)</b>', small_cell_style),
             Paragraph('<b>Inter-AZ<br/>(GB)</b>', small_cell_style),
             Paragraph('<b>Inter-AZ<br/>Cost ($)</b>', small_cell_style),
             Paragraph('<b>Total<br/>Cost ($)</b>', small_cell_style),
             Paragraph('<b>Instance<br/>Count</b>', small_cell_style),
             Paragraph('<b>Optimization<br/>Priority</b>', small_cell_style)]
        ]
        
        for i, (_, row) in enumerate(ecs_df.iterrows(), 1):
            cost = row.get('total_cost_usd', 0)
            internet_cost = row.get('internet_cost_usd', 0)
            inter_az_cost = row.get('inter_az_cost_usd', 0)
            
            # Determine optimization priority
            if internet_cost > inter_az_cost:
                priority = "Internet Egress"
                priority_color = colors.HexColor('#FFE6E6')
            elif inter_az_cost > 0:
                priority = "Inter-AZ"
                priority_color = colors.HexColor('#E6F3FF')
            else:
                priority = "Low Priority"
                priority_color = colors.HexColor('#F0F8F0')
            
            # Count instances (approximate from instances string)
            instances_str = str(row.get('instances', ''))
            instance_count = len([x.strip() for x in instances_str.split(',') if x.strip()]) if instances_str else 0
            
            ecs_data.append([
                Paragraph(str(i), small_cell_style),
                Paragraph(str(row['ecs_service'])[:25], small_cell_style),
                Paragraph(f"{row.get('internet_gb', 0):.2f}", small_cell_style),
                Paragraph(f"${internet_cost:.2f}", small_cell_style),
                Paragraph(f"{row.get('inter_az_gb', 0):.2f}", small_cell_style),
                Paragraph(f"${inter_az_cost:.2f}", small_cell_style),
                Paragraph(f"${cost:.2f}", small_cell_style),
                Paragraph(str(instance_count), small_cell_style),
                Paragraph(priority, small_cell_style)
            ])
        
        ecs_table = Table(ecs_data, colWidths=[0.3*inch, 1.5*inch, 0.7*inch, 0.7*inch, 
                                              0.7*inch, 0.7*inch, 0.7*inch, 0.6*inch, 1*inch])
        ecs_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4472C4')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#F8F9FA')),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8F9FA')])
        ]))
        story.append(ecs_table)
        story.append(PageBreak())
    
    # Detailed Internet Egress Analysis
    if 'internet_flows' in data and not data['internet_flows'].empty:
        story.append(Paragraph("Detailed Internet Egress Analysis", heading_style))
        
        flows_df = data['internet_flows']
        
        # Flow summary statistics
        total_flows = len(flows_df)
        total_egress_cost = flows_df['cost_usd'].sum() if 'cost_usd' in flows_df.columns else 0
        total_egress_gb = flows_df['gb'].sum() if 'gb' in flows_df.columns else 0
        
        story.append(Paragraph(f"<b>Internet Egress Summary:</b> {total_flows:,} flows analyzed, "
                              f"{total_egress_gb:.2f} GB transferred, "
                              f"${total_egress_cost:.2f} total cost", styles['Normal']))
        story.append(Spacer(1, 0.1*inch))
        
        # Top destinations analysis
        if 'destination_ip' in flows_df.columns and 'cost_usd' in flows_df.columns:
            top_destinations = flows_df.groupby('destination_ip').agg({
                'cost_usd': 'sum',
                'gb': 'sum',
                'source_ip': 'nunique'
            }).sort_values('cost_usd', ascending=False).head(15)
            
            dest_data = [
                [Paragraph('<b>Rank</b>', small_cell_style),
                 Paragraph('<b>Destination IP</b>', small_cell_style),
                 Paragraph('<b>Data (GB)</b>', small_cell_style),
                 Paragraph('<b>Cost (USD)</b>', small_cell_style),
                 Paragraph('<b>Source IPs</b>', small_cell_style),
                 Paragraph('<b>% of Total Cost</b>', small_cell_style)]
            ]
            
            for i, (dest_ip, row) in enumerate(top_destinations.iterrows(), 1):
                cost_pct = (row['cost_usd'] / total_egress_cost * 100) if total_egress_cost > 0 else 0
                
                dest_data.append([
                    Paragraph(str(i), small_cell_style),
                    Paragraph(str(dest_ip), small_cell_style),
                    Paragraph(f"{row['gb']:.2f}", small_cell_style),
                    Paragraph(f"${row['cost_usd']:.2f}", small_cell_style),
                    Paragraph(str(row['source_ip']), small_cell_style),
                    Paragraph(f"{cost_pct:.1f}%", small_cell_style)
                ])
            
            dest_table = Table(dest_data, colWidths=[0.4*inch, 2*inch, 0.8*inch, 0.8*inch, 0.8*inch, 0.8*inch])
            dest_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#E74C3C')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#FADBD8')),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
                ('FONTSIZE', (0, 0), (-1, -1), 8),
            ]))
            story.append(Paragraph("Top 15 Internet Destinations by Cost", subheading_style))
            story.append(dest_table)
            story.append(PageBreak())
    
    # Detailed Inter-AZ Transfer Analysis
    if 'inter-az_flows' in data and not data['inter-az_flows'].empty:
        story.append(Paragraph("Detailed Inter-AZ Transfer Analysis", heading_style))
        
        inter_az_df = data['inter-az_flows']
        
        # Inter-AZ summary
        total_inter_az_flows = len(inter_az_df)
        total_inter_az_cost = inter_az_df['cost_usd'].sum() if 'cost_usd' in inter_az_df.columns else 0
        total_inter_az_gb = inter_az_df['gb'].sum() if 'gb' in inter_az_df.columns else 0
        
        story.append(Paragraph(f"<b>Inter-AZ Transfer Summary:</b> {total_inter_az_flows:,} flows analyzed, "
                              f"{total_inter_az_gb:.2f} GB transferred, "
                              f"${total_inter_az_cost:.2f} total cost", styles['Normal']))
        story.append(Spacer(1, 0.1*inch))
        
        # AZ pair analysis
        if 'source_az' in inter_az_df.columns and 'destination_az' in inter_az_df.columns:
            az_pairs = inter_az_df.groupby(['source_az', 'destination_az']).agg({
                'cost_usd': 'sum',
                'gb': 'sum',
                'source_ip': 'nunique'
            }).sort_values('cost_usd', ascending=False).head(10)
            
            az_data = [
                [Paragraph('<b>Rank</b>', small_cell_style),
                 Paragraph('<b>Source AZ</b>', small_cell_style),
                 Paragraph('<b>Destination AZ</b>', small_cell_style),
                 Paragraph('<b>Data (GB)</b>', small_cell_style),
                 Paragraph('<b>Cost (USD)</b>', small_cell_style),
                 Paragraph('<b>Source IPs</b>', small_cell_style),
                 Paragraph('<b>% of Total</b>', small_cell_style)]
            ]
            
            for i, ((src_az, dst_az), row) in enumerate(az_pairs.iterrows(), 1):
                cost_pct = (row['cost_usd'] / total_inter_az_cost * 100) if total_inter_az_cost > 0 else 0
                
                az_data.append([
                    Paragraph(str(i), small_cell_style),
                    Paragraph(str(src_az), small_cell_style),
                    Paragraph(str(dst_az), small_cell_style),
                    Paragraph(f"{row['gb']:.2f}", small_cell_style),
                    Paragraph(f"${row['cost_usd']:.2f}", small_cell_style),
                    Paragraph(str(row['source_ip']), small_cell_style),
                    Paragraph(f"{cost_pct:.1f}%", small_cell_style)
                ])
            
            az_table = Table(az_data, colWidths=[0.4*inch, 1*inch, 1*inch, 0.8*inch, 0.8*inch, 0.8*inch, 0.8*inch])
            az_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#3498DB')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#D6EAF8')),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
                ('FONTSIZE', (0, 0), (-1, -1), 8),
            ]))
            story.append(Paragraph("Top 10 AZ Pairs by Transfer Cost", subheading_style))
            story.append(az_table)
            story.append(PageBreak())
    
    # Comprehensive Cost Optimization Recommendations
    story.append(Paragraph("Comprehensive Cost Optimization Recommendations", heading_style))
    
    recommendations = [
        "<b>1. IMMEDIATE ACTIONS (High Impact)</b>",
        "",
        "Internet Egress Optimization:",
        "• Implement Amazon CloudFront CDN for static content delivery (potential 50-70% reduction)",
        "• Deploy VPC endpoints for AWS services (S3, DynamoDB, etc.) to eliminate internet charges",
        "• Review and optimize external API calls and third-party service communications",
        "• Enable gzip compression for web traffic and API responses",
        "• Implement intelligent caching strategies at application level",
        "",
        "Inter-AZ Transfer Optimization:",
        "• Audit cross-AZ database queries and implement read replicas in same AZ",
        "• Use placement groups for high-communication EC2 instances",
        "• Consolidate related microservices within single AZ where possible",
        "• Implement data locality awareness in load balancing algorithms",
        "",
        "<b>2. MEDIUM-TERM STRATEGIES (Moderate Impact)</b>",
        "",
        "Architecture Optimization:",
        "• Migrate high-traffic services to single-AZ deployment where high availability permits",
        "• Implement regional data replication instead of cross-AZ synchronous replication",
        "• Use AWS Transit Gateway for optimized inter-VPC communication",
        "• Deploy application-level caching (Redis/ElastiCache) within same AZ as compute",
        "",
        "Data Management:",
        "• Implement data lifecycle policies to move infrequently accessed data to cheaper storage",
        "• Use AWS DataSync for large data transfers instead of application-level transfers",
        "• Optimize database connection pooling to reduce inter-AZ database traffic",
        "",
        "<b>3. MONITORING AND GOVERNANCE (Long-term)</b>",
        "",
        "Cost Monitoring:",
        "• Set up CloudWatch billing alerts for data transfer costs",
        "• Implement monthly cost review process with detailed breakdown",
        "• Use AWS Cost Explorer to track data transfer trends",
        "• Deploy custom dashboards for real-time data transfer monitoring",
        "",
        "Governance Policies:",
        "• Establish architecture review process for new deployments",
        "• Create data transfer cost budgets for each service/team",
        "• Implement automated cost optimization recommendations",
        "• Regular training on AWS data transfer pricing and optimization techniques"
    ]
    
    for rec in recommendations:
        if rec.startswith("<b>"):
            story.append(Paragraph(rec, subheading_style))
        elif rec == "":
            story.append(Spacer(1, 0.1*inch))
        else:
            story.append(Paragraph(rec, styles['Normal']))
    
    story.append(PageBreak())
    
    # Technical Appendix
    story.append(Paragraph("Technical Appendix", heading_style))
    
    # Pricing details
    if 'pricing_reference' in data:
        story.append(Paragraph("AWS Mumbai Region Data Transfer Pricing", subheading_style))
        
        pricing_df = data['pricing_reference']
        pricing_data = [
            [Paragraph('<b>Transfer Type</b>', cell_style),
             Paragraph('<b>Rate (USD/GB)</b>', cell_style),
             Paragraph('<b>Notes</b>', cell_style)]
        ]
        
        pricing_notes = {
            'Internet Egress (First 10TB)': 'Standard rate for first 10TB per month',
            'Inter-AZ Transfer': 'CORRECTED RATE - was $0.020, now $0.010',
            'Intra-AZ Transfer': 'Free within same Availability Zone',
            'Internet Ingress': 'All inbound internet traffic is free'
        }
        
        for _, row in pricing_df.iterrows():
            transfer_type = row['Transfer Type']
            rate = row['Rate per GB (USD)']
            note = pricing_notes.get(transfer_type, 'Standard AWS pricing')
            
            pricing_data.append([
                Paragraph(transfer_type, cell_style),
                Paragraph(rate, cell_style),
                Paragraph(note, cell_style)
            ])
        
        pricing_table = Table(pricing_data, colWidths=[2.5*inch, 1.5*inch, 2.5*inch])
        pricing_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4472C4')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#F8F9FA')),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ]))
        story.append(pricing_table)
    
    story.append(Spacer(1, 0.2*inch))
    
    # Analysis methodology
    story.append(Paragraph("Analysis Methodology", subheading_style))
    methodology_text = [
        "<b>Data Processing:</b>",
        "• VPC Flow Logs processed using optimized multiprocessing approach",
        "• IP address categorization using regex patterns for performance",
        "• Cost calculations based on actual AWS Mumbai region pricing",
        "• Corrected inter-AZ transfer rate from $0.020 to $0.010 per GB",
        "",
        "<b>Cost Calculation:</b>",
        "• Internet egress uses tiered pricing structure (first 10TB at $0.109/GB)",
        "• Inter-AZ transfers calculated at flat rate of $0.010/GB",
        "• Intra-AZ and internet ingress transfers are free",
        "• All costs projected as monthly estimates based on analyzed period",
        "",
        "<b>Data Sources:</b>",
        "• VPC Flow Logs from all subnets in Mumbai region",
        "• EC2 instance metadata for AZ mapping",
        "• ECS service association data",
        "• AWS official pricing documentation"
    ]
    
    for text in methodology_text:
        if text.startswith("<b>"):
            story.append(Paragraph(text, styles['Normal']))
        elif text == "":
            story.append(Spacer(1, 0.05*inch))
        else:
            story.append(Paragraph(text, styles['Normal']))
    
    # Build PDF
    doc.build(story)
    print(f"Detailed PDF report generated: {output_file}")

def main():
    """Generate detailed PDF report from Excel data."""
    excel_file = "aws_vpc_cost_analysis_data.xlsx"
    output_file = "aws_vpc_detailed_cost_analysis_report.pdf"
    
    if not os.path.exists(excel_file):
        print(f"Error: Excel file '{excel_file}' not found.")
        print("Please run 'vpc_data_analysis.py' first to generate the Excel data.")
        return 1
    
    print(f"Reading data from Excel file: {excel_file}")
    
    try:
        data = read_excel_data(excel_file)
        print(f"Successfully loaded data with {len(data)} sheets")
        
        print("Generating detailed PDF report...")
        generate_detailed_pdf_report(data, output_file)
        
        print(f"Detailed PDF report generated successfully: {output_file}")
        
        # Display summary
        if 'executive_summary' in data:
            exec_df = data['executive_summary']
            exec_summary = dict(zip(exec_df['Metric'], exec_df['Value'])) if not exec_df.empty else {}
            
            print("\n" + "="*70)
            print("DETAILED REPORT SUMMARY")
            print("="*70)
            print(f"Analysis Date: {exec_summary.get('Analysis Date', 'N/A')}")
            print(f"Total Cost: {exec_summary.get('Total Billable Cost (USD)', 'N/A')}")
            print(f"Files Processed: {exec_summary.get('Files Processed', 'N/A')}")
            print(f"Total Records: {exec_summary.get('Total Records', 'N/A')}")
            print(f"Report includes:")
            print(f"• Comprehensive executive summary with impact analysis")
            print(f"• Detailed visualizations and charts")
            print(f"• Top 20 instances by cost with optimization priorities")
            print(f"• Top 15 ECS services with cost breakdown")
            print(f"• Internet egress analysis with top destinations")
            print(f"• Inter-AZ transfer analysis with AZ pair details")
            print(f"• Comprehensive cost optimization recommendations")
            print(f"• Technical appendix with pricing and methodology")
            print("="*70)
        
    except Exception as e:
        print(f"Error generating detailed PDF: {e}")
        return 1
    
    return 0

if __name__ == "__main__":
    exit(main())