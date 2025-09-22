# AWS VPC Cost Analysis - Segregated Workflow

## Overview

This segregated approach separates data analysis from report generation, allowing for:
- **One-time heavy processing** for data extraction
- **Multiple report generations** without re-processing
- **Flexible data usage** through Excel exports
- **Faster iteration** on report formatting

## Files Structure

```
📁 Project Directory
├── 📊 PART 1: DATA ANALYSIS
│   ├── vpc_data_analysis.py          # Main data processor → Excel
│   └── aws_vpc_cost_analysis_data.xlsx  # Generated Excel data
│
├── 📄 PART 2: PDF GENERATION  
│   ├── vpc_pdf_generator.py          # Excel → PDF converter
│   └── aws_vpc_cost_analysis_report.pdf # Generated PDF report
│
├── 🔧 UTILITIES
│   ├── workflow_demo.py              # Demonstration script
│   └── README_SEGREGATED_WORKFLOW.md # This documentation
│
└── 📋 LEGACY (for reference)
    ├── analyze_logs_comprehensive_cost.py # Original monolithic script
    └── vpc_detailed_cost_analysis_report.pdf # Original output
```

## Usage Workflow

### Step 1: Data Analysis (Run Once)
```bash
# Process all VPC Flow Logs and export to Excel
python vpc_data_analysis.py
```

**What it does:**
- Processes 1,811+ log files with 334M+ records
- Calculates costs with correct pricing ($0.01/GB inter-AZ)
- Exports structured data to Excel with multiple sheets
- Takes ~8-10 minutes for full dataset

**Output:** `aws_vpc_cost_analysis_data.xlsx`

### Step 2: PDF Generation (Run Anytime)
```bash
# Generate PDF report from Excel data
python vpc_pdf_generator.py
```

**What it does:**
- Reads Excel data (no log processing)
- Creates formatted PDF with charts and tables
- Generates cost optimization recommendations
- Takes ~10-30 seconds

**Output:** `aws_vpc_cost_analysis_report.pdf`

## Excel Data Structure

The generated Excel file contains these sheets:

### 📊 Executive Summary
| Metric | Value |
|--------|-------|
| Analysis Date | 2025-07-08 23:40:44 |
| Files Processed | 1,811 |
| Total Records | 334,952,472 |
| Total Data Volume (GB) | 13,381.91 |
| Internet Egress Cost (USD) | $150.51 |
| Inter-AZ Transfer Cost (USD) | $64.28 |
| Total Billable Cost (USD) | **$214.80** |

### 🌐 Internet Flows
Individual internet egress transactions with:
- Source/Destination IPs
- Data volumes and costs
- Instance and ECS service mapping

### 🔄 Inter-AZ Flows  
Cross-AZ transfer details with:
- Source/Destination AZs
- Transfer volumes and costs
- Service relationships

### 💻 Instance Costs
Per-instance cost breakdown:
- Internet egress costs
- Inter-AZ transfer costs  
- Total costs per instance
- ECS service associations

### 🐳 ECS Service Costs
Per-service cost analysis:
- Service-level cost aggregation
- Instance relationships
- Cost optimization targets

### 💰 Pricing Reference
Current AWS Mumbai region rates:
- Internet Egress: $0.109/GB (first 10TB)
- Inter-AZ Transfer: **$0.010/GB** (corrected)
- Intra-AZ/Ingress: $0.000/GB (free)

## Key Benefits

### 🚀 Performance
- **No re-processing**: PDF generation is instant
- **Cached data**: Excel file serves as data cache
- **Parallel processing**: Data analysis uses multiprocessing

### 🔧 Flexibility  
- **Custom reports**: Modify PDF layout without data re-processing
- **Excel analysis**: Use Excel for custom pivots and analysis
- **Multiple formats**: Easy to add other output formats

### 💰 Cost Accuracy
- **Corrected pricing**: $0.01/GB inter-AZ (not $0.02)
- **Tiered internet pricing**: Accurate AWS Mumbai rates
- **Real-time calculations**: Based on actual usage data

## Quick Start Example

```bash
# 1. Run demonstration (uses sample data)
python workflow_demo.py

# 2. For full analysis with your data:
python vpc_data_analysis.py    # Takes 8-10 minutes
python vpc_pdf_generator.py    # Takes 10-30 seconds

# 3. For report modifications:
# Edit vpc_pdf_generator.py as needed
python vpc_pdf_generator.py    # Quick regeneration
```

## Cost Summary (Based on Analysis)

| Transfer Type | Data (GB) | Cost (USD) | % of Total Cost |
|---------------|-----------|------------|-----------------|
| **Internet Egress** | 1,380.86 | $150.51 | 70.1% |
| **Inter-AZ Transfer** | 6,428.45 | $64.28 | 29.9% |
| **Intra-AZ (Free)** | 4,410.59 | $0.00 | - |
| **Internet Ingress (Free)** | 1,162.01 | $0.00 | - |
| **TOTAL** | 13,381.91 GB | **$214.80** | 100% |

## Optimization Recommendations

### 1. Internet Egress ($150.51 - 70% of costs)
- ✅ Implement CloudFront CDN
- ✅ Use VPC endpoints for AWS services  
- ✅ Optimize external API calls
- ✅ Enable data compression

### 2. Inter-AZ Transfer ($64.28 - 30% of costs)  
- ✅ Review cross-AZ communication patterns
- ✅ Consolidate services within single AZ
- ✅ Use placement groups for high-communication workloads
- ✅ Implement data locality strategies

## Technical Notes

### Pricing Correction
- **Old (incorrect)**: $0.02/GB for inter-AZ transfers
- **New (correct)**: $0.01/GB for inter-AZ transfers  
- **Impact**: 23% reduction in total costs ($64.28 savings)

### Data Processing
- **Records processed**: 334,952,472 flow records
- **Files processed**: 1,811 gzipped log files
- **Processing speed**: ~700k records/second
- **Memory optimization**: Uses counters and batching

### File Formats
- **Input**: Gzipped VPC Flow Logs (.log.gz)
- **Cache**: Excel format (.xlsx) with multiple sheets
- **Output**: PDF report with charts and tables