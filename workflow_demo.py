#!/usr/bin/env python3
"""
Workflow Demonstration Script
Shows how to use the segregated approach with sample data
"""

import pandas as pd
import os
from datetime import datetime

# AWS Mumbai (ap-south-1) Data Transfer Pricing (USD)
MUMBAI_PRICING = {
    'internet_out_first_10TB': 0.109,
    'inter_az_transfer': 0.010,  # Corrected: $0.01 per GB
}

def create_sample_excel_data():
    """Create sample Excel data to demonstrate the workflow."""
    
    # Sample data based on previous analysis
    sample_data = {
        'executive_summary': {
            'Analysis Date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'Files Processed': '1,811',
            'Total Records': '334,952,472',
            'Total Data Volume (GB)': '13,381.91',
            'Internet Egress (GB)': '1,380.86',
            'Internet Egress Cost (USD)': '$150.51',
            'Inter-AZ Transfer (GB)': '6,428.45',
            'Inter-AZ Transfer Cost (USD)': '$64.28',
            'Intra-AZ Transfer (GB)': '4,410.59',
            'Internet Ingress (GB)': '1,162.01',
            'Total Billable Cost (USD)': '$214.80',
            'Cost per GB (USD)': '$0.016',
            'Free Transfer Percentage': '41.6%'
        },
        
        'instance_costs': [
            {'instance_id': 'i-1234567890abcdef0', 'az': 'aps1-az1', 'internet_gb': 145.32, 'internet_cost_usd': 15.84, 'inter_az_gb': 523.21, 'inter_az_cost_usd': 5.23, 'intra_az_gb': 234.11, 'total_cost_usd': 21.07, 'ecs_services': 'web-service'},
            {'instance_id': 'i-2345678901bcdef12', 'az': 'aps1-az2', 'internet_gb': 98.45, 'internet_cost_usd': 10.73, 'inter_az_gb': 456.78, 'inter_az_cost_usd': 4.57, 'intra_az_gb': 189.23, 'total_cost_usd': 15.30, 'ecs_services': 'api-service'},
            {'instance_id': 'i-3456789012cdef123', 'az': 'aps1-az1', 'internet_gb': 67.89, 'internet_cost_usd': 7.40, 'inter_az_gb': 345.67, 'inter_az_cost_usd': 3.46, 'intra_az_gb': 156.78, 'total_cost_usd': 10.86, 'ecs_services': 'db-service'},
            {'instance_id': 'i-4567890123def1234', 'az': 'aps1-az3', 'internet_gb': 123.45, 'internet_cost_usd': 13.46, 'inter_az_gb': 234.56, 'inter_az_cost_usd': 2.35, 'intra_az_gb': 298.12, 'total_cost_usd': 15.81, 'ecs_services': 'worker-service'},
            {'instance_id': 'i-5678901234ef12345', 'az': 'aps1-az2', 'internet_gb': 45.67, 'internet_cost_usd': 4.98, 'inter_az_gb': 167.89, 'inter_az_cost_usd': 1.68, 'intra_az_gb': 89.34, 'total_cost_usd': 6.66, 'ecs_services': 'cache-service'}
        ],
        
        'ecs_costs': [
            {'ecs_service': 'web-service', 'internet_gb': 245.67, 'internet_cost_usd': 26.78, 'inter_az_gb': 789.34, 'inter_az_cost_usd': 7.89, 'intra_az_gb': 456.78, 'total_cost_usd': 34.67, 'instances': 'i-1234567890abcdef0, i-2345678901bcdef12'},
            {'ecs_service': 'api-service', 'internet_gb': 189.23, 'internet_cost_usd': 20.63, 'inter_az_gb': 567.89, 'inter_az_cost_usd': 5.68, 'intra_az_gb': 234.56, 'total_cost_usd': 26.31, 'instances': 'i-2345678901bcdef12, i-3456789012cdef123'},
            {'ecs_service': 'db-service', 'internet_gb': 98.45, 'internet_cost_usd': 10.73, 'inter_az_gb': 345.67, 'inter_az_cost_usd': 3.46, 'intra_az_gb': 678.90, 'total_cost_usd': 14.19, 'instances': 'i-3456789012cdef123'},
            {'ecs_service': 'worker-service', 'internet_gb': 67.89, 'internet_cost_usd': 7.40, 'inter_az_gb': 234.56, 'inter_az_cost_usd': 2.35, 'intra_az_gb': 123.45, 'total_cost_usd': 9.75, 'instances': 'i-4567890123def1234'}
        ]
    }
    
    # Create Excel file
    with pd.ExcelWriter('demo_aws_vpc_cost_analysis_data.xlsx', engine='openpyxl') as writer:
        
        # Executive Summary
        exec_summary = pd.DataFrame(list(sample_data['executive_summary'].items()), 
                                   columns=['Metric', 'Value'])
        exec_summary.to_excel(writer, sheet_name='Executive Summary', index=False)
        
        # Instance Costs
        instance_df = pd.DataFrame(sample_data['instance_costs'])
        instance_df = instance_df.sort_values('total_cost_usd', ascending=False)
        instance_df.to_excel(writer, sheet_name='Instance Costs', index=False)
        
        # ECS Service Costs
        ecs_df = pd.DataFrame(sample_data['ecs_costs'])
        ecs_df = ecs_df.sort_values('total_cost_usd', ascending=False)
        ecs_df.to_excel(writer, sheet_name='ECS Service Costs', index=False)
        
        # Pricing Reference
        pricing_df = pd.DataFrame([
            ['Internet Egress (First 10TB)', f"${MUMBAI_PRICING['internet_out_first_10TB']:.3f}"],
            ['Inter-AZ Transfer', f"${MUMBAI_PRICING['inter_az_transfer']:.3f}"],
            ['Intra-AZ Transfer', '$0.000'],
            ['Internet Ingress', '$0.000']
        ], columns=['Transfer Type', 'Rate per GB (USD)'])
        pricing_df.to_excel(writer, sheet_name='Pricing Reference', index=False)
    
    print("Sample Excel data created: demo_aws_vpc_cost_analysis_data.xlsx")
    return 'demo_aws_vpc_cost_analysis_data.xlsx'

def main():
    """Demonstrate the segregated workflow."""
    print("="*60)
    print("AWS VPC COST ANALYSIS - SEGREGATED WORKFLOW DEMO")
    print("="*60)
    
    # Step 1: Create sample Excel data (simulates vpc_data_analysis.py)
    print("\nStep 1: Creating sample Excel data...")
    excel_file = create_sample_excel_data()
    
    # Step 2: Generate PDF from Excel (simulates vpc_pdf_generator.py)
    print("\nStep 2: Generating PDF report from Excel data...")
    
    # Import and run the PDF generator
    import subprocess
    import sys
    
    # Modify the PDF generator to use the demo file
    temp_pdf_gen = '''
import pandas as pd
import sys
sys.path.append('.')
from vpc_pdf_generator import read_excel_data, generate_pdf_from_excel

try:
    data = read_excel_data('demo_aws_vpc_cost_analysis_data.xlsx')
    generate_pdf_from_excel(data, 'demo_aws_vpc_cost_analysis_report.pdf')
    print("Demo PDF report generated successfully!")
except Exception as e:
    print(f"Error: {e}")
'''
    
    with open('temp_demo_pdf.py', 'w') as f:
        f.write(temp_pdf_gen)
    
    try:
        result = subprocess.run([sys.executable, 'temp_demo_pdf.py'], 
                              capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            print("✓ Demo PDF generated successfully!")
        else:
            print(f"PDF generation failed: {result.stderr}")
    except subprocess.TimeoutExpired:
        print("PDF generation timed out")
    except Exception as e:
        print(f"Error running PDF generator: {e}")
    finally:
        # Clean up
        if os.path.exists('temp_demo_pdf.py'):
            os.remove('temp_demo_pdf.py')
    
    print("\n" + "="*60)
    print("WORKFLOW SUMMARY")
    print("="*60)
    print("✓ Part 1: Data Analysis → Excel Export")
    print("  - Script: vpc_data_analysis.py")
    print("  - Output: aws_vpc_cost_analysis_data.xlsx")
    print("  - Run once: Heavy processing, all log files")
    print()
    print("✓ Part 2: PDF Generation → Reads Excel")
    print("  - Script: vpc_pdf_generator.py")
    print("  - Input: Excel file from Part 1")
    print("  - Output: Formatted PDF report")
    print("  - Run anytime: No log processing, just formatting")
    print()
    print("BENEFITS:")
    print("• Separate data analysis from report formatting")
    print("• No need to re-run analysis for report changes")
    print("• Excel data can be used for custom analysis")
    print("• Faster iteration on PDF formatting")
    print("• Data is cached and reusable")
    print("="*60)

if __name__ == "__main__":
    main()