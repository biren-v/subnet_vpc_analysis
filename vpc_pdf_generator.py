#!/usr/bin/env python3
"""
AWS VPC Cost Analysis PDF Report Generator
Reads data from Excel and generates formatted PDF reports
No log file processing - purely Excel to PDF conversion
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

def read_excel_data(excel_file):
    """Read all data from Excel file."""
    if not os.path.exists(excel_file):
        raise FileNotFoundError(f"Excel file not found: {excel_file}")
    
    data = {}
    
    try:
        # Read all sheets
        with pd.ExcelFile(excel_file) as xls:
            if 'Executive Summary' in xls.sheet_names:
                exec_summary = pd.read_excel(xls, 'Executive Summary')
                data['executive_summary'] = dict(zip(exec_summary['Metric'], exec_summary['Value']))
            
            if 'Internet Flows' in xls.sheet_names:
                data['internet_flows'] = pd.read_excel(xls, 'Internet Flows')
            
            if 'Inter-AZ Flows' in xls.sheet_names:
                data['inter_az_flows'] = pd.read_excel(xls, 'Inter-AZ Flows')
            
            if 'Instance Costs' in xls.sheet_names:
                data['instance_costs'] = pd.read_excel(xls, 'Instance Costs')
            
            if 'ECS Service Costs' in xls.sheet_names:
                data['ecs_costs'] = pd.read_excel(xls, 'ECS Service Costs')
            
            if 'File Summary' in xls.sheet_names:
                data['file_summary'] = pd.read_excel(xls, 'File Summary')
            
            if 'Pricing Reference' in xls.sheet_names:
                data['pricing'] = pd.read_excel(xls, 'Pricing Reference')
        
        return data
    
    except Exception as e:
        raise Exception(f"Error reading Excel file: {e}")

def create_visualizations_from_excel(data):
    """Create charts from Excel data."""
    charts = []
    
    if 'executive_summary' not in data:
        return charts
    
    exec_summary = data['executive_summary']
    
    # Extract values with error handling
    try:
        internet_gb = float(exec_summary.get('Internet Egress (GB)', '0').replace(',', ''))
        inter_az_gb = float(exec_summary.get('Inter-AZ Transfer (GB)', '0').replace(',', ''))
        intra_az_gb = float(exec_summary.get('Intra-AZ Transfer (GB)', '0').replace(',', ''))
        internet_ingress_gb = float(exec_summary.get('Internet Ingress (GB)', '0').replace(',', ''))
        
        internet_cost = float(exec_summary.get('Internet Egress Cost (USD)', '$0').replace('$', ''))
        inter_az_cost = float(exec_summary.get('Inter-AZ Transfer Cost (USD)', '$0').replace('$', ''))
    except (ValueError, TypeError) as e:
        print(f"Error parsing summary data: {e}")
        return charts
    
    # 1. Transfer Type Distribution
    categories = ['Internet Egress', 'Inter-AZ Transfer', 'Intra-AZ Transfer', 'Internet Ingress']
    gb_data = [internet_gb, inter_az_gb, intra_az_gb, internet_ingress_gb]
    costs = [internet_cost, inter_az_cost, 0, 0]
    
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 8))
    
    # Data volume chart
    colors_bar = ['lightcoral', 'lightblue', 'lightgreen', 'gold']
    bars1 = ax1.bar(categories, gb_data, color=colors_bar, edgecolor='black')
    ax1.set_title('Data Transfer Volume by Type (GB)', fontsize=14, fontweight='bold')
    ax1.set_ylabel('Data Volume (GB)', fontsize=12)
    ax1.tick_params(axis='x', rotation=45)
    
    for bar, gb in zip(bars1, gb_data):
        if gb > 0:
            ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + max(gb_data)*0.01,
                    f'{gb:.1f}', ha='center', va='bottom', fontweight='bold')
    
    # Cost chart
    bars2 = ax2.bar(categories, costs, color=colors_bar, edgecolor='black')
    ax2.set_title('Data Transfer Costs by Type (USD)', fontsize=14, fontweight='bold')
    ax2.set_ylabel('Cost (USD)', fontsize=12)
    ax2.tick_params(axis='x', rotation=45)
    
    for bar, cost in zip(bars2, costs):
        if cost > 0:
            ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + max(costs)*0.01,
                    f'${cost:.2f}', ha='center', va='bottom', fontweight='bold')
    
    plt.tight_layout()
    plt.savefig('excel_transfer_analysis.png', dpi=300, bbox_inches='tight')
    plt.close()
    charts.append('excel_transfer_analysis.png')
    
    # 2. Top Instance Costs (if data available)
    if 'instance_costs' in data and not data['instance_costs'].empty:
        instance_df = data['instance_costs'].head(10)
        
        if not instance_df.empty:
            instances = [inst.replace('i-', '') for inst in instance_df['instance_id']]
            internet_costs = instance_df['internet_cost_usd'].values
            inter_az_costs = instance_df['inter_az_cost_usd'].values
            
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
            plt.savefig('excel_instance_costs.png', dpi=300, bbox_inches='tight')
            plt.close()
            charts.append('excel_instance_costs.png')
    
    return charts

def generate_pdf_from_excel(data, output_file):
    """Generate PDF report from Excel data."""
    doc = SimpleDocTemplate(output_file, pagesize=A4, topMargin=0.5*inch, bottomMargin=0.5*inch)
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
        fontSize=9,
        leading=11,
        alignment=TA_CENTER
    )
    
    story = []
    
    # Title
    story.append(Paragraph("AWS VPC Data Transfer Cost Analysis Report", title_style))
    story.append(Paragraph("Generated from Excel Data", styles['h3']))
    story.append(Spacer(1, 0.2 * inch))
    
    # Executive Summary
    if 'executive_summary' in data:
        story.append(Paragraph("Executive Summary", heading_style))
        
        exec_summary = data['executive_summary']
        
        # Create summary table
        summary_data = [
            [Paragraph('<b>Metric</b>', cell_style), Paragraph('<b>Value</b>', cell_style)]
        ]
        
        key_metrics = [
            'Analysis Date',
            'Files Processed',
            'Total Records',
            'Total Data Volume (GB)',
            'Internet Egress (GB)',
            'Internet Egress Cost (USD)',
            'Inter-AZ Transfer (GB)',
            'Inter-AZ Transfer Cost (USD)',
            'Total Billable Cost (USD)',
            'Cost per GB (USD)',
            'Free Transfer Percentage'
        ]
        
        for metric in key_metrics:
            if metric in exec_summary:
                if metric == '':
                    summary_data.append([Paragraph('', cell_style), Paragraph('', cell_style)])
                else:
                    summary_data.append([
                        Paragraph(metric, cell_style),
                        Paragraph(str(exec_summary[metric]), cell_style)
                    ])
        
        summary_table = Table(summary_data, colWidths=[3*inch, 2*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4472C4')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#F8F9FA')),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ]))
        story.append(summary_table)
        story.append(Spacer(1, 0.2 * inch))
    
    # Add visualizations
    charts = create_visualizations_from_excel(data)
    for chart in charts:
        if os.path.exists(chart):
            story.append(PageBreak())
            story.append(Paragraph(f"{chart.replace('_', ' ').replace('.png', '').replace('excel ', '').title()}", 
                                  ParagraphStyle('ChartTitle', parent=styles['Normal'], fontSize=12, 
                                               fontName='Helvetica-Bold', alignment=TA_CENTER)))
            story.append(Image(chart, width=7*inch, height=4*inch))
            story.append(Spacer(1, 0.2 * inch))
    
    story.append(PageBreak())
    
    # Top Instances by Cost
    if 'instance_costs' in data and not data['instance_costs'].empty:
        story.append(Paragraph("Top EC2 Instances by Data Transfer Cost", heading_style))
        
        instance_df = data['instance_costs'].head(15)
        
        instance_data = [
            [Paragraph('<b>Rank</b>', cell_style),
             Paragraph('<b>Instance ID</b>', cell_style),
             Paragraph('<b>AZ</b>', cell_style),
             Paragraph('<b>Internet (GB)</b>', cell_style),
             Paragraph('<b>Inter-AZ (GB)</b>', cell_style),
             Paragraph('<b>Total Cost (USD)</b>', cell_style),
             Paragraph('<b>ECS Services</b>', cell_style)]
        ]
        
        for i, (_, row) in enumerate(instance_df.iterrows(), 1):
            ecs_services = str(row.get('ecs_services', '')).strip()
            if len(ecs_services) > 30:
                ecs_services = ecs_services[:27] + '...'
            
            instance_data.append([
                Paragraph(str(i), cell_style),
                Paragraph(str(row['instance_id']).replace('i-', ''), cell_style),
                Paragraph(str(row.get('az', '')), cell_style),
                Paragraph(f"{row['internet_gb']:.2f}", cell_style),
                Paragraph(f"{row['inter_az_gb']:.2f}", cell_style),
                Paragraph(f"${row['total_cost_usd']:.2f}", cell_style),
                Paragraph(ecs_services, cell_style)
            ])
        
        instance_table = Table(instance_data, colWidths=[0.4*inch, 1.2*inch, 0.6*inch, 0.8*inch, 0.8*inch, 0.8*inch, 1.4*inch])
        instance_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4472C4')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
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
    
    # Top ECS Services by Cost
    if 'ecs_costs' in data and not data['ecs_costs'].empty:
        story.append(Paragraph("Top ECS Services by Data Transfer Cost", heading_style))
        
        ecs_df = data['ecs_costs'].head(10)
        
        ecs_data = [
            [Paragraph('<b>Rank</b>', cell_style),
             Paragraph('<b>ECS Service</b>', cell_style),
             Paragraph('<b>Internet (GB)</b>', cell_style),
             Paragraph('<b>Inter-AZ (GB)</b>', cell_style),
             Paragraph('<b>Total Cost (USD)</b>', cell_style),
             Paragraph('<b>Instances</b>', cell_style)]
        ]
        
        for i, (_, row) in enumerate(ecs_df.iterrows(), 1):
            instances = str(row.get('instances', '')).strip()
            if len(instances) > 20:
                instances = instances[:17] + '...'
            
            ecs_data.append([
                Paragraph(str(i), cell_style),
                Paragraph(str(row['ecs_service']), cell_style),
                Paragraph(f"{row['internet_gb']:.2f}", cell_style),
                Paragraph(f"{row['inter_az_gb']:.2f}", cell_style),
                Paragraph(f"${row['total_cost_usd']:.2f}", cell_style),
                Paragraph(instances, cell_style)
            ])
        
        ecs_table = Table(ecs_data, colWidths=[0.4*inch, 1.8*inch, 0.8*inch, 0.8*inch, 0.8*inch, 1.4*inch])
        ecs_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4472C4')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#F8F9FA')),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8F9FA')])
        ]))
        story.append(ecs_table)
        story.append(PageBreak())
    
    # Cost optimization recommendations
    story.append(Paragraph("Cost Optimization Recommendations", heading_style))
    
    if 'executive_summary' in data:
        exec_summary = data['executive_summary']
        try:
            internet_cost = float(exec_summary.get('Internet Egress Cost (USD)', '$0').replace('$', ''))
            inter_az_cost = float(exec_summary.get('Inter-AZ Transfer Cost (USD)', '$0').replace('$', ''))
            total_cost = internet_cost + inter_az_cost
            
            recommendations = []
            
            if internet_cost > inter_az_cost:
                recommendations.append(f"1. <b>Internet Egress Optimization</b> (${internet_cost:.2f} - {(internet_cost/total_cost*100):.1f}% of costs)")
                recommendations.append("   • Implement CloudFront CDN for static content delivery")
                recommendations.append("   • Use VPC endpoints for AWS services to avoid internet charges")
                recommendations.append("   • Review and optimize external API calls")
                recommendations.append("   • Consider data compression for outbound transfers")
                recommendations.append("")
                
                recommendations.append(f"2. <b>Inter-AZ Transfer Optimization</b> (${inter_az_cost:.2f} - {(inter_az_cost/total_cost*100):.1f}% of costs)")
                recommendations.append("   • Review cross-AZ communication patterns")
                recommendations.append("   • Consolidate related services within single AZ where possible")
                recommendations.append("   • Use placement groups for high-communication workloads")
                recommendations.append("   • Implement data locality strategies")
            else:
                recommendations.append(f"1. <b>Inter-AZ Transfer Optimization</b> (${inter_az_cost:.2f} - {(inter_az_cost/total_cost*100):.1f}% of costs)")
                recommendations.append("   • Review cross-AZ communication patterns")
                recommendations.append("   • Consolidate related services within single AZ where possible")
                recommendations.append("   • Use placement groups for high-communication workloads")
                recommendations.append("   • Implement data locality strategies")
                recommendations.append("")
                
                recommendations.append(f"2. <b>Internet Egress Optimization</b> (${internet_cost:.2f} - {(internet_cost/total_cost*100):.1f}% of costs)")
                recommendations.append("   • Implement CloudFront CDN for static content delivery")
                recommendations.append("   • Use VPC endpoints for AWS services to avoid internet charges")
                recommendations.append("   • Review and optimize external API calls")
                recommendations.append("   • Consider data compression for outbound transfers")
            
            for rec in recommendations:
                story.append(Paragraph(rec, styles['Normal']))
        
        except (ValueError, TypeError):
            story.append(Paragraph("Unable to generate specific recommendations due to data format issues.", styles['Normal']))
    
    # Build PDF
    doc.build(story)
    print(f"PDF report generated: {output_file}")

def main():
    """Main function to generate PDF from Excel data."""
    excel_file = "aws_vpc_cost_analysis_data.xlsx"
    output_file = "aws_vpc_cost_analysis_report.pdf"
    
    if not os.path.exists(excel_file):
        print(f"Error: Excel file '{excel_file}' not found.")
        print("Please run 'vpc_data_analysis.py' first to generate the Excel data.")
        return
    
    print(f"Reading data from Excel file: {excel_file}")
    
    try:
        data = read_excel_data(excel_file)
        print(f"Successfully loaded data with {len(data)} sheets")
        
        print("Generating PDF report...")
        generate_pdf_from_excel(data, output_file)
        
        print(f"PDF report generated successfully: {output_file}")
        
        # Display summary
        if 'executive_summary' in data:
            exec_summary = data['executive_summary']
            print("\n" + "="*50)
            print("REPORT SUMMARY")
            print("="*50)
            print(f"Analysis Date: {exec_summary.get('Analysis Date', 'N/A')}")
            print(f"Total Cost: {exec_summary.get('Total Billable Cost (USD)', 'N/A')}")
            print(f"Files Processed: {exec_summary.get('Files Processed', 'N/A')}")
            print(f"Total Records: {exec_summary.get('Total Records', 'N/A')}")
            print("="*50)
        
    except Exception as e:
        print(f"Error generating PDF: {e}")
        return 1
    
    return 0

if __name__ == "__main__":
    exit(main())