-- =====================================================================
-- 02_kpi_views.sql - Reusable KPI views (Power BI and analyze.py read these)
--
-- KPI definitions (the same in SQL and in DAX):
--   Delivered lines   = order lines that were not cancelled
--   On-time rate %    = on-time lines / delivered lines * 100
--   Late rate %       = late lines / delivered lines * 100
--   Lead time gap     = avg real shipping days - avg scheduled shipping days
--   Profit margin %   = profit / net sales * 100
-- =====================================================================

-- 1) One-row executive summary ----------------------------------------
CREATE OR REPLACE VIEW vw_kpi_overall AS
SELECT
    COUNT(*)                                                    AS order_lines,
    COUNT(DISTINCT order_id)                                    AS orders,
    ROUND(SUM(net_sales), 2)                                    AS net_sales,
    ROUND(100.0 * SUM(profit) / NULLIF(SUM(net_sales), 0), 2)   AS profit_margin_pct,
    COUNT(*) FILTER (WHERE NOT is_canceled)                     AS delivered_lines,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_on_time)
          / NULLIF(COUNT(*) FILTER (WHERE NOT is_canceled), 0), 2) AS on_time_rate_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_late)
          / NULLIF(COUNT(*) FILTER (WHERE NOT is_canceled), 0), 2) AS late_rate_pct,
    ROUND(AVG(days_shipping_real)      FILTER (WHERE NOT is_canceled), 2) AS avg_real_days,
    ROUND(AVG(days_shipping_scheduled) FILTER (WHERE NOT is_canceled), 2) AS avg_scheduled_days,
    ROUND(AVG(lead_time_gap_days)      FILTER (WHERE NOT is_canceled), 2) AS avg_lead_time_gap_days,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_canceled) / COUNT(*), 2)      AS cancel_rate_pct
FROM fact_order_line;


-- 2) Monthly trend with month-over-month change (CTE + LAG window) -----
CREATE OR REPLACE VIEW vw_kpi_monthly AS
WITH monthly AS (
    SELECT
        d.month_start,
        COUNT(*)                                    AS order_lines,
        COUNT(DISTINCT f.order_id)                  AS orders,
        SUM(f.net_sales)                            AS net_sales,
        COUNT(*) FILTER (WHERE NOT f.is_canceled)   AS delivered_lines,
        COUNT(*) FILTER (WHERE f.is_on_time)        AS on_time_lines,
        AVG(f.lead_time_gap_days) FILTER (WHERE NOT f.is_canceled) AS avg_gap
    FROM fact_order_line f
    JOIN dim_date d ON d.date_key = f.order_date_key
    GROUP BY d.month_start
),
rated AS (
    SELECT *, 100.0 * on_time_lines / NULLIF(delivered_lines, 0) AS on_time_rate
    FROM monthly
)
SELECT
    month_start,
    orders,
    order_lines,
    ROUND(net_sales, 2)                                          AS net_sales,
    ROUND(on_time_rate, 2)                                       AS on_time_rate_pct,
    ROUND(on_time_rate - LAG(on_time_rate) OVER (ORDER BY month_start), 2)
                                                                 AS on_time_rate_mom_pp,
    ROUND(avg_gap, 2)                                            AS avg_lead_time_gap_days,
    ROUND(SUM(net_sales) OVER (PARTITION BY EXTRACT(YEAR FROM month_start)
                               ORDER BY month_start), 2)         AS net_sales_ytd
FROM rated;


-- 3) Delivery performance by shipping mode ----------------------------
CREATE OR REPLACE VIEW vw_kpi_shipping_mode AS
SELECT
    s.shipping_mode,
    s.scheduled_days_standard,
    COUNT(*) FILTER (WHERE NOT f.is_canceled)                    AS delivered_lines,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)           AS share_of_lines_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE f.is_late)
          / NULLIF(COUNT(*) FILTER (WHERE NOT f.is_canceled), 0), 2) AS late_rate_pct,
    ROUND(AVG(f.days_shipping_real) FILTER (WHERE NOT f.is_canceled), 2) AS avg_real_days,
    ROUND(AVG(f.lead_time_gap_days) FILTER (WHERE NOT f.is_canceled), 2) AS avg_lead_time_gap_days
FROM fact_order_line f
JOIN dim_shipping_mode s ON s.shipping_mode_key = f.shipping_mode_key
GROUP BY s.shipping_mode, s.scheduled_days_standard;


-- 4) Delivery performance by market / region, ranked (RANK window) ----
CREATE OR REPLACE VIEW vw_kpi_region AS
WITH region AS (
    SELECT
        g.market,
        g.order_region,
        COUNT(*) FILTER (WHERE NOT f.is_canceled)   AS delivered_lines,
        COUNT(*) FILTER (WHERE f.is_late)           AS late_lines,
        SUM(f.net_sales)                            AS net_sales
    FROM fact_order_line f
    JOIN dim_geography g ON g.geo_key = f.geo_key
    GROUP BY g.market, g.order_region
)
SELECT
    market,
    order_region,
    delivered_lines,
    late_lines,
    ROUND(100.0 * late_lines / NULLIF(delivered_lines, 0), 2)    AS late_rate_pct,
    ROUND(net_sales, 2)                                          AS net_sales,
    RANK() OVER (ORDER BY 1.0 * late_lines / NULLIF(delivered_lines, 0) DESC)
                                                                 AS late_rate_rank,
    RANK() OVER (PARTITION BY market
                 ORDER BY 1.0 * late_lines / NULLIF(delivered_lines, 0) DESC)
                                                                 AS late_rate_rank_in_market
FROM region;


-- 5) Late-rate matrix: market x shipping mode (for a heatmap) ---------
CREATE OR REPLACE VIEW vw_late_market_mode AS
SELECT
    g.market,
    s.shipping_mode,
    COUNT(*) FILTER (WHERE NOT f.is_canceled)                    AS delivered_lines,
    ROUND(100.0 * COUNT(*) FILTER (WHERE f.is_late)
          / NULLIF(COUNT(*) FILTER (WHERE NOT f.is_canceled), 0), 2) AS late_rate_pct
FROM fact_order_line f
JOIN dim_geography     g ON g.geo_key = f.geo_key
JOIN dim_shipping_mode s ON s.shipping_mode_key = f.shipping_mode_key
GROUP BY g.market, s.shipping_mode;


-- 6) Product categories with the most late order lines (Pareto) --------
CREATE OR REPLACE VIEW vw_late_by_category AS
WITH cat AS (
    SELECT
        p.category_name,
        COUNT(*) FILTER (WHERE f.is_late)          AS late_lines,
        COUNT(*) FILTER (WHERE NOT f.is_canceled)  AS delivered_lines
    FROM fact_order_line f
    JOIN dim_product p ON p.product_id = f.product_id
    GROUP BY p.category_name
)
SELECT
    category_name,
    late_lines,
    delivered_lines,
    ROUND(100.0 * late_lines / NULLIF(delivered_lines, 0), 2)      AS late_rate_pct,
    ROUND(100.0 * SUM(late_lines) OVER (ORDER BY late_lines DESC, category_name)
          / NULLIF(SUM(late_lines) OVER (), 0), 2)                  AS cumulative_share_of_late_pct
FROM cat;
