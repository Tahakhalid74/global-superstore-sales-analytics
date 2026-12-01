

SELECT  * FROM `global-store-bi.superstore_analytics.orders_raw` LIMIT 1000; 


SELECT
  column_name,
  data_type
FROM `global-store-bi.superstore_analytics.INFORMATION_SCHEMA.COLUMNS`
WHERE table_name = 'orders_raw'
ORDER BY ordinal_position;


SELECT
  COUNT(*) AS total_rows,
  COUNTIF(`Order ID` IS NULL) AS missing_order_ids,
  COUNTIF(`Order Date` IS NULL) AS missing_order_dates,
  COUNTIF(Sales IS NULL) AS missing_sales,
  COUNTIF(Profit IS NULL) AS missing_profit,
  COUNTIF(Sales < 0) AS negative_sales,
  COUNTIF(Quantity <= 0) AS invalid_quantities
FROM `global-store-bi.superstore_analytics.orders_raw`;




-- 1. Standardized line-level view
CREATE OR REPLACE VIEW `global-store-bi.superstore_analytics.sales_cleaned` AS
SELECT
  `Row ID` AS row_id,
  TRIM(`Order ID`) AS order_id,
  `Order Date` AS order_date,
  `Ship Date` AS ship_date,
  TRIM(`Ship Mode`) AS ship_mode,
  TRIM(`Customer ID`) AS customer_id,
  TRIM(`Customer Name`) AS customer_name,
  TRIM(Segment) AS segment,
  TRIM(City) AS city,
  TRIM(State) AS state,
  TRIM(Country) AS country,
  `Postal Code` AS postal_code,
  TRIM(Market) AS market,
  TRIM(Region) AS region,
  TRIM(`Product ID`) AS product_id,
  TRIM(Category) AS category,
  TRIM(`Sub-Category`) AS sub_category,
  TRIM(`Product Name`) AS product_name,
  Sales AS sales,
  Quantity AS quantity,
  Discount AS discount,
  Profit AS profit,
  `Shipping Cost` AS shipping_cost,
  TRIM(`Order Priority`) AS order_priority,
  EXTRACT(YEAR FROM `Order Date`) AS order_year,
  DATE_TRUNC(`Order Date`, MONTH) AS order_month,
  EXTRACT(QUARTER FROM `Order Date`) AS order_quarter,
  DATE_DIFF(`Ship Date`, `Order Date`, DAY) AS shipping_days,
  ROUND(SAFE_DIVIDE(Profit, Sales) * 100, 2) AS line_profit_margin_pct,
  CASE
    WHEN Profit < 0 THEN 'Loss'
    WHEN Profit = 0 THEN 'Break-even'
    ELSE 'Profit'
  END AS profitability_status,
  CASE
    WHEN Discount IS NULL THEN 'Unknown'
    WHEN Discount = 0 THEN 'No discount'
    WHEN Discount <= 0.10 THEN '0–10%'
    WHEN Discount <= 0.20 THEN '10–20%'
    WHEN Discount <= 0.30 THEN '20–30%'
    ELSE 'Over 30%'
  END AS discount_band,
  CASE
    WHEN Discount IS NULL THEN NULL
    WHEN Discount = 0 THEN 0
    WHEN Discount <= 0.10 THEN 1
    WHEN Discount <= 0.20 THEN 2
    WHEN Discount <= 0.30 THEN 3
    ELSE 4
  END AS discount_band_order
FROM `global-store-bi.superstore_analytics.orders_raw`;


CREATE OR REPLACE VIEW `global-store-bi.superstore_analytics.sales_kpis` AS
SELECT
  COUNT(*) AS order_lines,
  COUNT(DISTINCT order_id) AS total_orders,
  COUNT(DISTINCT customer_id) AS total_customers,
  ROUND(SUM(sales), 2) AS total_sales,
  ROUND(SUM(profit), 2) AS total_profit,
  SUM(quantity) AS total_units,
  ROUND(SAFE_DIVIDE(SUM(sales), COUNT(DISTINCT order_id)), 2) AS average_order_value,
  ROUND(SAFE_DIVIDE(SUM(profit), SUM(sales)) * 100, 2) AS profit_margin_pct
FROM `global-store-bi.superstore_analytics.sales_cleaned`;


select * from `global-store-bi.superstore_analytics.sales_kpis`;

-- 3. Monthly trends
CREATE VIEW `global-store-bi.superstore_analytics.monthly_sales`
AS SELECT
  order_month,
  EXTRACT(YEAR FROM order_month) AS order_year,
  EXTRACT(QUARTER FROM order_month) AS order_quarter,
  ROUND(SUM(sales), 2) AS total_sales,
  ROUND(SUM(profit), 2) AS total_profit,
  COUNT(DISTINCT order_id) AS total_orders,
  SUM(quantity) AS units_sold,
  ROUND(SAFE_DIVIDE(SUM(profit), SUM(sales)) * 100, 2) AS profit_margin_pct
FROM `global-store-bi.superstore_analytics.sales_cleaned`
GROUP BY order_month;

select * from `global-store-bi.superstore_analytics.monthly_sales`;


-- 4. Category and subcategory performance
CREATE VIEW `global-store-bi.superstore_analytics.category_performance`
AS SELECT
  order_year,
  category,
  sub_category,
  ROUND(SUM(sales), 2) AS total_sales,
  ROUND(SUM(profit), 2) AS total_profit,
  COUNT(DISTINCT order_id) AS total_orders,
  SUM(quantity) AS units_sold,
  ROUND(SAFE_DIVIDE(SUM(profit), SUM(sales)) * 100, 2) AS profit_margin_pct
FROM `global-store-bi.superstore_analytics.sales_cleaned`
GROUP BY order_year, category, sub_category;


select * from `global-store-bi.superstore_analytics.category_performance`; 


-- 5. Product performance (product IDs prevent name collisions)
CREATE VIEW `global-store-bi.superstore_analytics.product_performance`
AS SELECT
  order_year,
  product_id,
  product_name,
  category,
  sub_category,
  ROUND(SUM(sales), 2) AS total_sales,
  ROUND(SUM(profit), 2) AS total_profit,
  SUM(quantity) AS units_sold,
  COUNT(DISTINCT order_id) AS total_orders,
  ROUND(SAFE_DIVIDE(SUM(profit), SUM(sales)) * 100, 2) AS profit_margin_pct
FROM `global-store-bi.superstore_analytics.sales_cleaned`
GROUP BY order_year, product_id, product_name, category, sub_category;

select * from `global-store-bi.superstore_analytics.product_performance`; 


-- 6. Geographic performance
CREATE VIEW `global-store-bi.superstore_analytics.regional_performance`
AS SELECT
  order_year,
  market,
  region,
  country,
  category,

  ROUND(SUM(sales), 2) AS total_sales,
  ROUND(SUM(profit), 2) AS total_profit,
  COUNT(DISTINCT order_id) AS total_orders,
  ROUND(SAFE_DIVIDE(SUM(profit), SUM(sales)) * 100, 2) AS profit_margin_pct
FROM `global-store-bi.superstore_analytics.sales_cleaned`
GROUP BY order_year, market, region, country, category;

select * from `global-store-bi.superstore_analytics.regional_performance` ;

-- 7. Customer performance
CREATE VIEW `global-store-bi.superstore_analytics.customer_performance`
AS SELECT
  order_year,
  customer_id,
  customer_name,
  segment,
  ROUND(SUM(sales), 2) AS total_sales,
  ROUND(SUM(profit), 2) AS total_profit,
  COUNT(DISTINCT order_id) AS total_orders,
  ROUND(SAFE_DIVIDE(SUM(sales), COUNT(DISTINCT order_id)), 2) AS average_order_value
FROM `global-store-bi.superstore_analytics.sales_cleaned`
GROUP BY order_year, customer_id, customer_name, segment;

select * from `global-store-bi.superstore_analytics.customer_performance`;


-- 8. Customer segment performance
CREATE VIEW `global-store-bi.superstore_analytics.segment_performance`
AS SELECT
  order_year,
  segment, 
  category,
  ROUND(SUM(sales), 2) AS total_sales,
  ROUND(SUM(profit), 2) AS total_profit,
  COUNT(DISTINCT order_id) AS total_orders,
  COUNT(DISTINCT customer_id) AS total_customers,
  ROUND(SAFE_DIVIDE(SUM(profit), SUM(sales)) * 100, 2) AS profit_margin_pct
FROM `global-store-bi.superstore_analytics.sales_cleaned`
GROUP BY order_year, segment , category
;

select * from `global-store-bi.superstore_analytics.segment_performance`; 


-- 9. Discount band analysis (association, not causation)
CREATE VIEW `global-store-bi.superstore_analytics.discount_analysis`
AS SELECT
  order_year,
  category,
  discount_band,
  discount_band_order,
  COUNT(*) AS order_lines,
  COUNTIF(profit < 0) AS loss_making_lines,
  ROUND(SAFE_DIVIDE(COUNTIF(profit < 0), COUNT(*)) * 100, 2) AS loss_line_rate_pct,
  ROUND(AVG(discount) * 100, 2) AS average_discount_pct,
  ROUND(SUM(sales), 2) AS total_sales,
  ROUND(SUM(profit), 2) AS total_profit,
  ROUND(SAFE_DIVIDE(SUM(profit), SUM(sales)) * 100, 2) AS profit_margin_pct
FROM `global-store-bi.superstore_analytics.sales_cleaned`
GROUP BY order_year, category, discount_band, discount_band_order;

select * from `global-store-bi.superstore_analytics.discount_analysis`;


-- 10. Shipping performance (valid nonnegative transit durations only)
CREATE VIEW `global-store-bi.superstore_analytics.shipping_performance`
AS SELECT
  order_year,
  ship_mode,
  discount_band,
  COUNT(*) AS order_lines,
  COUNT(DISTINCT order_id) AS total_orders,
  COUNTIF(shipping_days IS NULL OR shipping_days < 0) AS invalid_shipping_lines,
  ROUND(AVG(IF(shipping_days >= 0, shipping_days, NULL)), 2) AS avg_shipping_days,
  ROUND(SUM(shipping_cost), 2) AS total_shipping_cost,
  ROUND(SUM(sales), 2) AS total_sales
FROM `global-store-bi.superstore_analytics.sales_cleaned`
GROUP BY order_year, ship_mode,discount_band;

select * from `global-store-bi.superstore_analytics.shipping_performance`;


