import os
import gzip
from pyspark.sql import SparkSession
from pyspark.sql.functions import *
from pyspark.sql.types import *
import matplotlib.pyplot as plt
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet
import graphviz

def create_spark_session():
    """Creates and returns a Spark session."""
    return SparkSession.builder \
        .appName("VPC Flow Log Analysis") \
        .config("spark.sql.adaptive.enabled", "true") \
        .config("spark.sql.adaptive.coalescePartitions.enabled", "true") \
        .config("spark.serializer", "org.apache.spark.serializer.KryoSerializer") \
        .getOrCreate()

def get_vpc_flow_log_schema():
    """Returns the schema for VPC flow logs."""
    return StructType([
        StructField("version", StringType(), True),
        StructField("account-id", StringType(), True),
        StructField("interface-id", StringType(), True),
        StructField("srcaddr", StringType(), True),
        StructField("dstaddr", StringType(), True),
        StructField("srcport", StringType(), True),
        StructField("dstport", StringType(), True),
        StructField("protocol", StringType(), True),
        StructField("packets", LongType(), True),
        StructField("bytes", LongType(), True),
        StructField("windowstart", LongType(), True),
        StructField("windowend", LongType(), True),
        StructField("action", StringType(), True),
        StructField("flowlogstatus", StringType(), True),
        StructField("vpc-id", StringType(), True),
        StructField("subnet-id", StringType(), True),
        StructField("instance-id", StringType(), True),
        StructField("tcp-flags", StringType(), True),
        StructField("type", StringType(), True),
        StructField("pkt-srcaddr", StringType(), True),
        StructField("pkt-dstaddr", StringType(), True),
        StructField("region", StringType(), True),
        StructField("az-id", StringType(), True),
        StructField("sublocation-type", StringType(), True),
        StructField("sublocation-id", StringType(), True),
        StructField("pkt-src-aws-service", StringType(), True),
        StructField("pkt-dst-aws-service", StringType(), True),
        StructField("flow-direction", StringType(), True),
        StructField("traffic-path", StringType(), True),
        StructField("ecs-cluster-arn", StringType(), True),
        StructField("ecs-cluster-name", StringType(), True),
        StructField("ecs-container-instance-arn", StringType(), True),
        StructField("ecs-container-instance-id", StringType(), True),
        StructField("ecs-service-name", StringType(), True),
        StructField("ecs-task-arn", StringType(), True),
        StructField("ecs-task-definition-arn", StringType(), True),
        StructField("ecs-task-definition-family", StringType(), True),
        StructField("ecs-task-definition-revision", StringType(), True),
        StructField("ecs-task-definition-version", StringType(), True)
    ])

def read_gzipped_logs(spark, log_dir):
    """Reads all gzipped log files using Spark."""
    # Find all .gz files
    log_files = []
    for root, _, files in os.walk(log_dir):
        for file in files:
            if file.endswith('.log.gz'):
                log_files.append(os.path.join(root, file))
    
    print(f"Found {len(log_files)} log files to process")
    
    # Read first file to get header structure
    if not log_files:
        return None
    
    with gzip.open(log_files[0], 'rt') as f:
        header_line = f.readline().strip()
        header_columns = header_line.split()
    
    print(f"Detected {len(header_columns)} columns: {header_columns[:10]}...")
    
    # Create a simple schema based on detected columns
    fields = []
    for col in header_columns:
        if col in ['bytes', 'packets', 'windowstart', 'windowend']:
            fields.append(StructField(col, LongType(), True))
        else:
            fields.append(StructField(col, StringType(), True))
    
    schema = StructType(fields)
    
    # Read all files in batches to avoid memory issues
    batch_size = 100
    all_dataframes = []
    
    for i in range(0, len(log_files), batch_size):
        batch_files = log_files[i:i + batch_size]
        print(f"Processing batch {i//batch_size + 1}/{(len(log_files) + batch_size - 1)//batch_size}")
        
        batch_data = []
        for log_file in batch_files:
            try:
                with gzip.open(log_file, 'rt') as f:
                    # Skip header
                    f.readline()
                    for line in f:
                        parts = line.strip().split()
                        if len(parts) >= len(header_columns):
                            # Convert numeric fields
                            row_data = []
                            for j, part in enumerate(parts[:len(header_columns)]):
                                if j < len(header_columns) and header_columns[j] in ['bytes', 'packets', 'windowstart', 'windowend']:
                                    try:
                                        row_data.append(int(part) if part != '-' else 0)
                                    except ValueError:
                                        row_data.append(0)
                                else:
                                    row_data.append(part)
                            batch_data.append(row_data)
            except Exception as e:
                print(f"Error processing {log_file}: {e}")
                continue
        
        if batch_data:
            batch_df = spark.createDataFrame(batch_data, schema)
            all_dataframes.append(batch_df)
    
    if all_dataframes:
        return all_dataframes[0].unionAll(*all_dataframes[1:]) if len(all_dataframes) > 1 else all_dataframes[0]
    else:
        return None

def analyze_with_spark(df):
    """Performs analysis using Spark DataFrame operations."""
    print("Starting Spark analysis...")
    
    # Cache the dataframe for better performance
    df.cache()
    
    analysis_results = {}
    
    # Total records
    total_records = df.count()
    analysis_results['total_records'] = total_records
    print(f"Total records: {total_records}")
    
    # Top source IPs by connections
    print("Analyzing top source IPs by connections...")
    top_src_ips_conn = df.groupBy("srcaddr").count().orderBy(desc("count")).limit(20)
    analysis_results['top_src_ips_connections'] = top_src_ips_conn.collect()
    
    # Top destination IPs by connections
    print("Analyzing top destination IPs by connections...")
    top_dst_ips_conn = df.groupBy("dstaddr").count().orderBy(desc("count")).limit(20)
    analysis_results['top_dst_ips_connections'] = top_dst_ips_conn.collect()
    
    # Top source IPs by volume
    print("Analyzing top source IPs by volume...")
    top_src_ips_vol = df.groupBy("srcaddr").agg(sum("bytes").alias("total_bytes")).orderBy(desc("total_bytes")).limit(20)
    analysis_results['top_src_ips_volume'] = top_src_ips_vol.collect()
    
    # Top destination IPs by volume
    print("Analyzing top destination IPs by volume...")
    top_dst_ips_vol = df.groupBy("dstaddr").agg(sum("bytes").alias("total_bytes")).orderBy(desc("total_bytes")).limit(20)
    analysis_results['top_dst_ips_volume'] = top_dst_ips_vol.collect()
    
    # Top destination ports
    print("Analyzing top destination ports...")
    if "dstport" in df.columns:
        top_dst_ports = df.filter(col("dstport") != "-").groupBy("dstport").count().orderBy(desc("count")).limit(20)
        analysis_results['top_dst_ports'] = top_dst_ports.collect()
    
    # Internet traffic (non-RFC1918 addresses)
    print("Analyzing internet traffic...")
    internet_traffic = df.filter(
        ~(col("dstaddr").startswith("10.") | 
          col("dstaddr").startswith("172.16.") | col("dstaddr").startswith("172.17.") |
          col("dstaddr").startswith("172.18.") | col("dstaddr").startswith("172.19.") |
          col("dstaddr").startswith("172.20.") | col("dstaddr").startswith("172.21.") |
          col("dstaddr").startswith("172.22.") | col("dstaddr").startswith("172.23.") |
          col("dstaddr").startswith("172.24.") | col("dstaddr").startswith("172.25.") |
          col("dstaddr").startswith("172.26.") | col("dstaddr").startswith("172.27.") |
          col("dstaddr").startswith("172.28.") | col("dstaddr").startswith("172.29.") |
          col("dstaddr").startswith("172.30.") | col("dstaddr").startswith("172.31.") |
          col("dstaddr").startswith("192.168."))
    )
    
    internet_traffic_count = internet_traffic.count()
    analysis_results['internet_traffic_count'] = internet_traffic_count
    
    if internet_traffic_count > 0:
        top_internet_destinations = internet_traffic.groupBy("dstaddr").count().orderBy(desc("count")).limit(20)
        analysis_results['top_internet_destinations'] = top_internet_destinations.collect()
    
    # ECS traffic analysis
    print("Analyzing ECS traffic...")
    if "ecs-service-name" in df.columns:
        ecs_traffic = df.filter(col("ecs-service-name") != "-")
        if ecs_traffic.count() > 0:
            ecs_service_traffic = ecs_traffic.groupBy("ecs-service-name").agg(sum("bytes").alias("total_bytes")).orderBy(desc("total_bytes")).limit(20)
            analysis_results['ecs_service_traffic'] = ecs_service_traffic.collect()
    
    # Protocol analysis
    print("Analyzing protocols...")
    if "protocol" in df.columns:
        protocol_analysis = df.filter(col("protocol") != "-").groupBy("protocol").count().orderBy(desc("count")).limit(10)
        analysis_results['protocol_analysis'] = protocol_analysis.collect()
    
    # Daily traffic analysis
    print("Analyzing daily traffic...")
    if "windowstart" in df.columns:
        daily_traffic = df.withColumn("date", from_unixtime(col("windowstart")).cast("date")) \
                         .groupBy("date").agg(sum("bytes").alias("total_bytes"), count("*").alias("total_flows")) \
                         .orderBy("date").limit(30)
        analysis_results['daily_traffic'] = daily_traffic.collect()
    
    return analysis_results

def create_visualizations(analysis_results):
    """Creates visualization charts."""
    charts_created = []
    
    # Daily traffic trend
    if 'daily_traffic' in analysis_results and analysis_results['daily_traffic']:
        dates = [row['date'] for row in analysis_results['daily_traffic']]
        bytes_data = [row['total_bytes'] / (1024**3) for row in analysis_results['daily_traffic']]  # Convert to GB
        
        plt.figure(figsize=(12, 6))
        plt.plot(dates, bytes_data, marker='o', linewidth=2, markersize=8)
        plt.title('Daily Traffic Volume (GB)', fontsize=16, fontweight='bold')
        plt.xlabel('Date', fontsize=12)
        plt.ylabel('Volume (GB)', fontsize=12)
        plt.grid(True, alpha=0.3)
        plt.xticks(rotation=45)
        plt.tight_layout()
        plt.savefig('daily_traffic_trend.png', dpi=300, bbox_inches='tight')
        plt.close()
        charts_created.append('daily_traffic_trend.png')
    
    # Top protocols pie chart
    if 'protocol_analysis' in analysis_results and analysis_results['protocol_analysis']:
        protocols = [row['protocol'] for row in analysis_results['protocol_analysis'][:8]]
        counts = [row['count'] for row in analysis_results['protocol_analysis'][:8]]
        
        plt.figure(figsize=(10, 8))
        plt.pie(counts, labels=protocols, autopct='%1.1f%%', startangle=90)
        plt.title('Top Protocols Distribution', fontsize=16, fontweight='bold')
        plt.axis('equal')
        plt.tight_layout()
        plt.savefig('protocols_distribution.png', dpi=300, bbox_inches='tight')
        plt.close()
        charts_created.append('protocols_distribution.png')
    
    return charts_created

def generate_spark_report(analysis_results, output_file):
    """Generates a comprehensive PDF report from Spark analysis results."""
    doc = SimpleDocTemplate(output_file, pagesize=letter)
    styles = getSampleStyleSheet()
    story = []
    
    # Title
    story.append(Paragraph("VPC Flow Log Analysis Report (Spark Processing)", styles['Title']))
    story.append(Spacer(1, 0.25 * inch))
    
    # Summary
    story.append(Paragraph("Executive Summary", styles['h2']))
    story.append(Paragraph(f"Total flow records analyzed: {analysis_results.get('total_records', 0):,}", styles['Normal']))
    story.append(Paragraph(f"Internet-bound flows: {analysis_results.get('internet_traffic_count', 0):,}", styles['Normal']))
    story.append(Spacer(1, 0.25 * inch))
    
    # Top Talkers by Connections
    story.append(Paragraph("Top Source IPs by Connections", styles['h2']))
    if 'top_src_ips_connections' in analysis_results:
        data = [['Rank', 'Source IP', 'Connection Count']]
        for i, row in enumerate(analysis_results['top_src_ips_connections'][:10], 1):
            data.append([str(i), row['srcaddr'], f"{row['count']:,}"])
        
        table = Table(data, colWidths=[0.8*inch, 2.5*inch, 1.5*inch])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), '#4472C4'),
            ('TEXTCOLOR', (0, 0), (-1, 0), '#FFFFFF'),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), '#F2F2F2'),
            ('GRID', (0, 0), (-1, -1), 1, '#000000')
        ]))
        story.append(table)
    story.append(Spacer(1, 0.25 * inch))
    
    # Top Talkers by Volume
    story.append(Paragraph("Top Source IPs by Volume", styles['h2']))
    if 'top_src_ips_volume' in analysis_results:
        data = [['Rank', 'Source IP', 'Total Bytes', 'Total GB']]
        for i, row in enumerate(analysis_results['top_src_ips_volume'][:10], 1):
            gb_value = row['total_bytes'] / (1024**3)
            data.append([str(i), row['srcaddr'], f"{row['total_bytes']:,}", f"{gb_value:.2f}"])
        
        table = Table(data, colWidths=[0.8*inch, 2*inch, 1.5*inch, 1*inch])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), '#4472C4'),
            ('TEXTCOLOR', (0, 0), (-1, 0), '#FFFFFF'),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), '#F2F2F2'),
            ('GRID', (0, 0), (-1, -1), 1, '#000000')
        ]))
        story.append(table)
    story.append(Spacer(1, 0.25 * inch))
    
    # Top Destination Ports
    if 'top_dst_ports' in analysis_results:
        story.append(Paragraph("Top Destination Ports", styles['h2']))
        data = [['Rank', 'Port', 'Connection Count', 'Common Service']]
        
        # Common port mappings
        port_services = {
            '80': 'HTTP', '443': 'HTTPS', '22': 'SSH', '21': 'FTP',
            '25': 'SMTP', '53': 'DNS', '110': 'POP3', '143': 'IMAP',
            '993': 'IMAPS', '995': 'POP3S', '587': 'SMTP', '3389': 'RDP',
            '3306': 'MySQL', '5432': 'PostgreSQL', '6379': 'Redis',
            '27017': 'MongoDB', '8080': 'HTTP-Alt'
        }
        
        for i, row in enumerate(analysis_results['top_dst_ports'][:10], 1):
            port = row['dstport']
            service = port_services.get(port, 'Unknown')
            data.append([str(i), port, f"{row['count']:,}", service])
        
        table = Table(data, colWidths=[0.8*inch, 1*inch, 1.5*inch, 1.5*inch])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), '#4472C4'),
            ('TEXTCOLOR', (0, 0), (-1, 0), '#FFFFFF'),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), '#F2F2F2'),
            ('GRID', (0, 0), (-1, -1), 1, '#000000')
        ]))
        story.append(table)
        story.append(Spacer(1, 0.25 * inch))
    
    # Internet Traffic Analysis
    if 'top_internet_destinations' in analysis_results:
        story.append(Paragraph("Top Internet Destinations", styles['h2']))
        data = [['Rank', 'Destination IP', 'Connection Count']]
        for i, row in enumerate(analysis_results['top_internet_destinations'][:10], 1):
            data.append([str(i), row['dstaddr'], f"{row['count']:,}"])
        
        table = Table(data, colWidths=[0.8*inch, 2.5*inch, 1.5*inch])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), '#4472C4'),
            ('TEXTCOLOR', (0, 0), (-1, 0), '#FFFFFF'),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), '#F2F2F2'),
            ('GRID', (0, 0), (-1, -1), 1, '#000000')
        ]))
        story.append(table)
        story.append(Spacer(1, 0.25 * inch))
    
    # Add visualizations
    charts = create_visualizations(analysis_results)
    for chart in charts:
        if os.path.exists(chart):
            story.append(Paragraph(f"Visualization: {chart.replace('_', ' ').replace('.png', '').title()}", styles['h2']))
            story.append(Image(chart, width=6*inch, height=4*inch))
            story.append(Spacer(1, 0.25 * inch))
    
    doc.build(story)
    print(f"Report generated: {output_file}")

def main():
    # Set Java environment
    os.environ['JAVA_HOME'] = '/opt/homebrew/opt/openjdk@11'
    
    # Create Spark session
    spark = create_spark_session()
    spark.sparkContext.setLogLevel("WARN")  # Reduce log verbosity
    
    try:
        log_dir = "/Users/birendra/Desktop/subnet_vpc_analysis/downloaded_data"
        
        print("Reading VPC flow logs with Spark...")
        df = read_gzipped_logs(spark, log_dir)
        
        if df is None:
            print("No data could be loaded.")
            return
        
        print("Performing analysis...")
        analysis_results = analyze_with_spark(df)
        
        print("Generating report...")
        generate_spark_report(analysis_results, "vpc_flow_log_spark_report.pdf")
        
        print("Analysis complete!")
        
    finally:
        spark.stop()

if __name__ == "__main__":
    main()