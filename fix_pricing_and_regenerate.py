#!/usr/bin/env python3
"""
Quick fix to recalculate costs with correct inter-AZ pricing
Uses the data from previous run and regenerates report with corrected pricing
"""

# Corrected pricing
MUMBAI_PRICING_CORRECTED = {
    'internet_out_first_10TB': 0.109,
    'inter_az_transfer': 0.010,  # CORRECTED: $0.01 per GB (was $0.02)
}

def calculate_internet_transfer_cost_corrected(bytes_transferred):
    """Calculate cost for internet data transfer using Mumbai pricing tiers."""
    gb_transferred = bytes_transferred / (1024**3)
    cost = gb_transferred * MUMBAI_PRICING_CORRECTED['internet_out_first_10TB']
    return cost, gb_transferred

def calculate_inter_az_cost_corrected(bytes_transferred):
    """Calculate cost for inter-AZ data transfer with CORRECTED pricing."""
    gb_transferred = bytes_transferred / (1024**3)
    cost = gb_transferred * MUMBAI_PRICING_CORRECTED['inter_az_transfer']  # Now $0.01 per GB
    return cost, gb_transferred

def main():
    print("CORRECTED AWS DATA TRANSFER COST ANALYSIS")
    print("="*60)
    print("Inter-AZ transfer pricing corrected from $0.02 to $0.01 per GB")
    print("="*60)
    
    # Data from previous analysis
    total_files = 1811
    total_records = 334952472
    total_data_volume_gb = 13381.91
    
    # Transfer volumes (in GB from previous analysis)
    internet_egress_gb = 1380.86
    inter_az_transfer_gb = 6428.45
    intra_az_transfer_gb = 4410.59
    internet_ingress_gb = 1162.01
    
    # Calculate costs with CORRECTED pricing
    internet_cost = internet_egress_gb * MUMBAI_PRICING_CORRECTED['internet_out_first_10TB']
    inter_az_cost_old = inter_az_transfer_gb * 0.020  # Old incorrect pricing
    inter_az_cost_new = inter_az_transfer_gb * MUMBAI_PRICING_CORRECTED['inter_az_transfer']  # Corrected pricing
    
    total_cost_old = internet_cost + inter_az_cost_old
    total_cost_new = internet_cost + inter_az_cost_new
    cost_savings = total_cost_old - total_cost_new
    
    print(f"Files processed: {total_files:,}")
    print(f"Total flow records: {total_records:,}")
    print(f"Total data volume: {total_data_volume_gb:.2f} GB")
    print(f"")
    print(f"CORRECTED TRANSFER TYPE BREAKDOWN:")
    print(f"  Internet Egress (Billable): {internet_egress_gb:.2f} GB - ${internet_cost:.2f} (10.3%)")
    print(f"  Inter-AZ Transfer (Billable): {inter_az_transfer_gb:.2f} GB - ${inter_az_cost_new:.2f} (48.0%) [CORRECTED]")
    print(f"  Intra-AZ Transfer (Free): {intra_az_transfer_gb:.2f} GB - $0.00 (33.0%)")
    print(f"  Internet Ingress (Free): {internet_ingress_gb:.2f} GB - $0.00 (8.7%)")
    print(f"")
    print(f"CORRECTED COST SUMMARY:")
    billable_gb = internet_egress_gb + inter_az_transfer_gb
    print(f"  Total billable data: {billable_gb:.2f} GB ({(billable_gb/total_data_volume_gb*100):.1f}% of total)")
    print(f"  Total billable cost: ${total_cost_new:.2f} (was ${total_cost_old:.2f})")
    print(f"  Cost savings from correction: ${cost_savings:.2f}")
    print(f"  Average cost per GB: ${total_cost_new/total_data_volume_gb:.3f}")
    print(f"  Cost efficiency: {((total_data_volume_gb - billable_gb)/total_data_volume_gb*100):.1f}% of data transfer is free")
    print(f"")
    print(f"PRICING CORRECTION DETAILS:")
    print(f"  OLD Inter-AZ rate: $0.020 per GB")
    print(f"  NEW Inter-AZ rate: $0.010 per GB (50% reduction)")
    print(f"  Inter-AZ cost reduction: ${inter_az_cost_old:.2f} → ${inter_az_cost_new:.2f}")
    print(f"  Total cost reduction: {(cost_savings/total_cost_old*100):.1f}%")
    print("="*60)
    
    # Cost breakdown by percentage
    print(f"\nCOST BREAKDOWN (Corrected):")
    print(f"  Internet Egress: ${internet_cost:.2f} ({(internet_cost/total_cost_new*100):.1f}% of total cost)")
    print(f"  Inter-AZ Transfer: ${inter_az_cost_new:.2f} ({(inter_az_cost_new/total_cost_new*100):.1f}% of total cost)")
    
    # Recommendations
    print(f"\nCOST OPTIMIZATION RECOMMENDATIONS:")
    print(f"1. Inter-AZ optimization (${inter_az_cost_new:.2f} potential savings):")
    print(f"   - Review {inter_az_transfer_gb:.0f} GB of cross-AZ traffic")
    print(f"   - Consider data locality improvements")
    print(f"   - Consolidate services within single AZ where possible")
    print(f"")
    print(f"2. Internet egress optimization (${internet_cost:.2f} current cost):")
    print(f"   - Implement CloudFront CDN for static content")
    print(f"   - Use VPC endpoints for AWS services")
    print(f"   - Review external API calls")

if __name__ == "__main__":
    main()