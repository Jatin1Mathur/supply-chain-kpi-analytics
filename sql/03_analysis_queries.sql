-- =====================================================================
-- 03_analysis_queries.sql - Ad-hoc questions to practise and explore.
-- Run in psql, pgAdmin or DBeaver after the ETL has loaded the data.
-- =====================================================================

-- Q1. Headline KPIs
SELECT * FROM vw_kpi_overall;

-- Q2. Which shipping mode breaks its promise most often?
SELECT * FROM vw_kpi_shipping_mode ORDER BY late_rate_pct DESC;

-- Q3. Top 5 regions by late rate (only regions with enough volume)
SELECT market, order_region, delivered_lines, late_rate_pct, late_rate_rank
FROM vw_kpi_region
WHERE delivered_lines >= 1000
ORDER BY late_rate_pct DESC
LIMIT 5;

-- Q4. Is a late delivery linked to lower profit? (compare averages)
SELECT is_late,
       COUNT(*)                     AS lines,
       ROUND(AVG(net_sales), 2)     AS avg_net_sales,
       ROUND(AVG(profit), 2)        AS avg_profit
FROM fact_order_line
WHERE NOT is_canceled
GROUP BY is_late;

-- Q5. Months where on-time rate dropped by more than 2 percentage points
SELECT month_start, on_time_rate_pct, on_time_rate_mom_pp
FROM vw_kpi_monthly
WHERE on_time_rate_mom_pp < -2
ORDER BY month_start;

-- Q6. Late rate by weekday the order was placed
SELECT d.day_of_week, d.day_name,
       ROUND(100.0 * AVG(CASE WHEN f.is_late THEN 1 ELSE 0 END), 2) AS late_rate_pct
FROM fact_order_line f
JOIN dim_date d ON d.date_key = f.order_date_key
WHERE NOT f.is_canceled
GROUP BY d.day_of_week, d.day_name
ORDER BY d.day_of_week;

-- Q7. Each customer segment's share of net sales (window over the whole result)
SELECT c.segment,
       ROUND(SUM(f.net_sales), 2) AS net_sales,
       ROUND(100.0 * SUM(f.net_sales) / SUM(SUM(f.net_sales)) OVER (), 2) AS share_pct
FROM fact_order_line f
JOIN dim_customer c ON c.customer_id = f.customer_id
GROUP BY c.segment
ORDER BY net_sales DESC;

-- Q8. Top 3 products by net sales inside each market (ROW_NUMBER per partition)
WITH ranked AS (
    SELECT g.market, p.product_name, SUM(f.net_sales) AS net_sales,
           ROW_NUMBER() OVER (PARTITION BY g.market ORDER BY SUM(f.net_sales) DESC) AS rn
    FROM fact_order_line f
    JOIN dim_geography g ON g.geo_key = f.geo_key
    JOIN dim_product   p ON p.product_id = f.product_id
    GROUP BY g.market, p.product_name
)
SELECT market, rn AS rank, product_name, ROUND(net_sales, 2) AS net_sales
FROM ranked
WHERE rn <= 3
ORDER BY market, rn;
