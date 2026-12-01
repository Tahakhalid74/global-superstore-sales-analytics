# Global Superstore Sales Analytics

**Group 3 | Cloud Computing | Laurentian University**

## Project Overview

This project implements an automated, cloud-based sales analytics pipeline using Google Cloud Platform (GCP). It helps small businesses analyze sales, profitability, customer behavior, product performance, and regional trends through interactive dashboards.

## Project Architecture

Cloud Storage → Cloud Function (Validation) → Cloud Function (Data Loading) → BigQuery → Looker Studio

Eventarc automatically triggers the Cloud Functions whenever relevant files are uploaded to Cloud Storage.

## Google Cloud Services Used

- **Cloud Storage:** Stores incoming, validated, and rejected CSV files.
- **Cloud Functions:** Automates data validation and loading.
- **Eventarc:** Enables event-driven pipeline execution.
- **BigQuery:** Performs data transformation, aggregation, and analytical queries.
- **Looker Studio:** Provides interactive business intelligence dashboards.
- **IAM:** Manages user permissions and service account access.
- **Cloud Billing:** Monitors cloud costs.

## Dataset

The project uses the Global Superstore dataset, containing approximately 51,000 sales records covering products, customers, orders, geographical regions, discounts, and shipping information.

## Cloud Functions

### 1. Validate Sales CSV

- Checks required columns, date formats, and numerical values.
- Separates validated and rejected files.
- Generates validation reports for invalid data.
- Preserves the original uploaded files.

### 2. Load Validated Sales

- Processes successfully validated CSV files.
- Appends new records to BigQuery without overwriting existing data.
- Prevents duplicate loading from repeated events for the same object generation.
- Generates execution logs for monitoring.

## BigQuery Views

The project implements ten SQL views:

1. sales_cleaned
2. sales_kpis
3. monthly_sales
4. category_performance
5. product_performance
6. regional_performance
7. customer_performance
8. segment_performance
9. discount_analysis
10. shipping_performance

## Interactive Dashboards

The Looker Studio dashboard consists of three pages:

- **Executive Sales Overview**
- **Product, Customer & Regional Performance**
- **Profitability & Operational Insights**

These dashboards provide interactive filters, key performance indicators, and visualizations to support business decision-making.

## Security and Cost Efficiency

The project uses IAM roles and service accounts to manage access to cloud resources. Project-specific configuration is managed through environment variables.

The serverless architecture reduces infrastructure management requirements. During November 2026, the billing overview reported zero cloud charges.

## Future Improvements

- Automated email notifications for rejected files.
- Advanced sales forecasting using machine learning.
- Enhanced data quality and duplicate-record detection.
- More granular IAM permissions.
- Integration with real-time business data sources.

## Conclusion

This project demonstrates how Google Cloud services can work together to deliver an automated, scalable, and cost-efficient sales analytics solution for small businesses.

## Academic Purpose

Developed by Group 3 as part of the Cloud Computing course at Laurentian University.
