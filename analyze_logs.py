import pandas as pd
import matplotlib.pyplot as plt
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet
import graphviz
import os
import gzip

def find_log_files(root_dir):
    """Finds all gzipped log files in a directory and its subdirectories."""
    log_files = []
    for root, _, files in os.walk(root_dir):
        for file in files:
            if file.endswith('.log.gz'):
                log_files.append(os.path.join(root, file))
    return log_files

def parse_log_file(log_file):
    """Parses a single gzipped VPC flow log file and returns a pandas DataFrame."""
    with gzip.open(log_file, 'rt') as f:
        header = f.readline().strip().split()
        data = [line.strip().split() for line in f]
    df = pd.DataFrame(data, columns=header)
    df['bytes'] = pd.to_numeric(df['bytes'], errors='coerce')
    df.dropna(subset=['bytes'], inplace=True)
    return df

def analyze_data(df, existing_analysis=None):
    """Performs in-depth analysis of the flow log data."""
    if existing_analysis is None:
        analysis = {
            'top_src_ips_connections': pd.Series(dtype='int64'),
            'top_dst_ips_connections': pd.Series(dtype='int64'),
            'top_src_ips_volume': pd.Series(dtype='int64'),
            'top_dst_ips_volume': pd.Series(dtype='int64'),
            'top_dst_ports': pd.Series(dtype='int64'),
            'internet_traffic_df': pd.DataFrame(),
            'ecs_service_traffic': pd.Series(dtype='int64')
        }
    else:
        analysis = existing_analysis

    # Top talkers by connections
    analysis['top_src_ips_connections'] = analysis['top_src_ips_connections'].add(df['srcaddr'].value_counts(), fill_value=0)
    analysis['top_dst_ips_connections'] = analysis['top_dst_ips_connections'].add(df['dstaddr'].value_counts(), fill_value=0)

    # Top talkers by volume
    analysis['top_src_ips_volume'] = analysis['top_src_ips_volume'].add(df.groupby('srcaddr')['bytes'].sum(), fill_value=0)
    analysis['top_dst_ips_volume'] = analysis['top_dst_ips_volume'].add(df.groupby('dstaddr')['bytes'].sum(), fill_value=0)

    # Top services/ports
    analysis['top_dst_ports'] = analysis['top_dst_ports'].add(df['pkt-dstaddr'].apply(lambda x: x.split(':')[-1]).value_counts(), fill_value=0)

    # Internet traffic
    internet_traffic_df = df[~df['dstaddr'].str.startswith(('10.', '172.16.', '172.17.', '172.18.', '172.19.', '172.20.', '172.21.', '172.22.', '172.23.', '172.24.', '172.25.', '172.26.', '172.27.', '172.28.', '172.29.', '172.30.', '172.31.', '192.168.'))]
    analysis['internet_traffic_df'] = pd.concat([analysis['internet_traffic_df'], internet_traffic_df])

    # ECS traffic
    ecs_traffic = df[df['ecs-service-name'] != '-']
    if not ecs_traffic.empty:
        analysis['ecs_service_traffic'] = analysis['ecs_service_traffic'].add(ecs_traffic.groupby('ecs-service-name')['bytes'].sum(), fill_value=0)

    return analysis

def analyze_cost_trend(df):
    """Analyzes the daily cost trend."""
    df['date'] = pd.to_datetime(df['start-time'], unit='s').dt.date
    daily_bytes = df.groupby('date')['bytes'].sum()
    # Assuming a hypothetical cost of $0.05 per GB
    daily_cost = (daily_bytes / 1024**3) * 0.05
    
    plt.figure(figsize=(10, 5))
    daily_cost.plot(kind='line', marker='o', color='b')
    plt.title('Daily VPC Flow Log Cost Trend')
    plt.xlabel('Date')
    plt.ylabel('Estimated Cost (USD)')
    plt.grid(True)
    plt.savefig('cost_trend.png')
    plt.close()
    
    return 'cost_trend.png'

def create_flow_chart(df, filename):
    """Creates a traffic flow chart using graphviz."""
    dot = graphviz.Digraph(comment='VPC Flow Logs')
    
    # Limit to top 20 flows for readability
    top_flows = df.groupby(['srcaddr', 'dstaddr']).size().nlargest(20).reset_index(name='count')

    for index, row in top_flows.iterrows():
        dot.edge(row['srcaddr'], row['dstaddr'], label=str(row['count']))

    dot.render(filename, format='png', view=False)
    return f"{filename}.png"

def generate_report(analysis, df, output_file):
    """Generates a comprehensive PDF report."""
    doc = SimpleDocTemplate(output_file, pagesize=letter)
    styles = getSampleStyleSheet()
    story = []

    # Title
    story.append(Paragraph("VPC Flow Log Analysis Report", styles['Title']))
    story.append(Spacer(1, 0.25 * inch))

    # Introduction
    story.append(Paragraph("This report provides a detailed analysis of the VPC flow logs.", styles['h2']))
    story.append(Paragraph(f"Total flow records analyzed: {len(df)}", styles['Normal']))
    story.append(Spacer(1, 0.25 * inch))

    # Top Talkers
    story.append(Paragraph("Top Talkers", styles['h2']))
    story.append(Paragraph("<b>Top 10 Source IPs by Connections</b>", styles['h3']))
    story.append(Paragraph(analysis['top_src_ips_connections'].nlargest(10).to_string(), styles['Code']))
    story.append(Paragraph("<b>Top 10 Destination IPs by Connections</b>", styles['h3']))
    story.append(Paragraph(analysis['top_dst_ips_connections'].nlargest(10).to_string(), styles['Code']))
    story.append(Paragraph("<b>Top 10 Source IPs by Volume (Bytes)</b>", styles['h3']))
    story.append(Paragraph(analysis['top_src_ips_volume'].nlargest(10).to_string(), styles['Code']))
    story.append(Paragraph("<b>Top 10 Destination IPs by Volume (Bytes)</b>", styles['h3']))
    story.append(Paragraph(analysis['top_dst_ips_volume'].nlargest(10).to_string(), styles['Code']))
    story.append(Spacer(1, 0.25 * inch))

    # Port Analysis
    story.append(Paragraph("Port Analysis", styles['h2']))
    story.append(Paragraph("<b>Top 10 Destination Ports</b>", styles['h3']))
    story.append(Paragraph(analysis['top_dst_ports'].nlargest(10).to_string(), styles['Code']))
    story.append(Spacer(1, 0.25 * inch))

    # Internet Traffic
    story.append(Paragraph("Internet Traffic Analysis", styles['h2']))
    story.append(Paragraph(f"Total flows to the internet: {len(analysis['internet_traffic_df'])}", styles['Normal']))
    if not analysis['internet_traffic_df'].empty:
        top_internet_destinations = analysis['internet_traffic_df']['dstaddr'].value_counts().nlargest(10)
        story.append(Paragraph("<b>Top 10 Internet Destinations by Connections</b>", styles['h3']))
        story.append(Paragraph(top_internet_destinations.to_string(), styles['Code']))
    story.append(Spacer(1, 0.25 * inch))

    # ECS Traffic
    if not analysis['ecs_service_traffic'].empty:
        story.append(Paragraph("ECS Traffic Analysis", styles['h2']))
        story.append(Paragraph("<b>Top 10 ECS Services by Volume (Bytes)</b>", styles['h3']))
        story.append(Paragraph(analysis['ecs_service_traffic'].nlargest(10).to_string(), styles['Code']))
        story.append(Spacer(1, 0.25 * inch))

    # Cost Trend Analysis
    story.append(Paragraph("Cost Trend Analysis", styles['h2']))
    cost_trend_image = analyze_cost_trend(df)
    story.append(Image(cost_trend_image, width=6*inch, height=3*inch))
    story.append(Spacer(1, 0.25 * inch))

    # Traffic Flow Chart
    story.append(Paragraph("Traffic Flow Chart", styles['h2']))
    flow_chart_image = create_flow_chart(df, 'flow_chart')
    story.append(Image(flow_chart_image, width=6*inch, height=4*inch))

    doc.build(story)

if __name__ == "__main__":
    log_dir = "/Users/birendra/Desktop/subnet_vpc_analysis/downloaded_data"
    log_files = find_log_files(log_dir)
    
    if not log_files:
        print("No log files found.")
    else:
        analysis = None
        all_dfs = []
        for f in log_files:
            df = parse_log_file(f)
            analysis = analyze_data(df, analysis)
            all_dfs.append(df)
        
        combined_df = pd.concat(all_dfs, ignore_index=True)
        generate_report(analysis, combined_df, "vpc_flow_log_report_detailed.pdf")
        print("Successfully generated vpc_flow_log_report_detailed.pdf")
