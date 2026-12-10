-- =====================================================================
-- 01_schema.sql - Star schema for supply chain delivery analytics
-- Grain of the fact table: ONE ROW PER ORDER LINE (order_item_id)
-- Full refresh: the ETL drops and recreates everything on each run.
-- =====================================================================

DROP TABLE IF EXISTS fact_order_line   CASCADE;
DROP TABLE IF EXISTS dim_date          CASCADE;
DROP TABLE IF EXISTS dim_customer      CASCADE;
DROP TABLE IF EXISTS dim_product       CASCADE;
DROP TABLE IF EXISTS dim_geography     CASCADE;
DROP TABLE IF EXISTS dim_shipping_mode CASCADE;

-- ---------- Dimensions: the "who / what / where / when / how" ----------

CREATE TABLE dim_date (
    date_key     INTEGER PRIMARY KEY,          -- YYYYMMDD, e.g. 20171231
    full_date    DATE    NOT NULL UNIQUE,
    year         SMALLINT NOT NULL,
    quarter      SMALLINT NOT NULL,
    month        SMALLINT NOT NULL,
    month_name   VARCHAR(3) NOT NULL,
    month_start  DATE    NOT NULL,
    iso_week     SMALLINT NOT NULL,
    day_of_week  SMALLINT NOT NULL,             -- 1 = Monday
    day_name     VARCHAR(3) NOT NULL,
    is_weekend   BOOLEAN NOT NULL
);

CREATE TABLE dim_customer (
    customer_id  INTEGER PRIMARY KEY,
    segment      VARCHAR(30),
    city         VARCHAR(80),
    state        VARCHAR(40),
    country      VARCHAR(40)
);

CREATE TABLE dim_product (
    product_id      INTEGER PRIMARY KEY,
    product_name    VARCHAR(120) NOT NULL,
    category_id     INTEGER,
    category_name   VARCHAR(60),
    department_name VARCHAR(60),
    product_price   NUMERIC(10,2)
);

CREATE TABLE dim_geography (
    geo_key       INTEGER PRIMARY KEY,
    market        VARCHAR(30) NOT NULL,
    order_region  VARCHAR(40) NOT NULL,
    order_country VARCHAR(60),
    order_state   VARCHAR(80),
    order_city    VARCHAR(80)
);

CREATE TABLE dim_shipping_mode (
    shipping_mode_key        INTEGER PRIMARY KEY,
    shipping_mode            VARCHAR(30) NOT NULL UNIQUE,
    scheduled_days_standard  NUMERIC(4,1)       -- promised shipping days for this mode
);

-- ---------- Fact: the measurable events ----------

CREATE TABLE fact_order_line (
    order_item_id           INTEGER PRIMARY KEY,
    order_id                INTEGER  NOT NULL,
    order_date_key          INTEGER  NOT NULL REFERENCES dim_date(date_key),
    ship_date_key           INTEGER  NOT NULL REFERENCES dim_date(date_key),
    customer_id             INTEGER  NOT NULL REFERENCES dim_customer(customer_id),
    product_id              INTEGER  NOT NULL REFERENCES dim_product(product_id),
    geo_key                 INTEGER  NOT NULL REFERENCES dim_geography(geo_key),
    shipping_mode_key       INTEGER  NOT NULL REFERENCES dim_shipping_mode(shipping_mode_key),
    order_ts                TIMESTAMP NOT NULL,
    ship_ts                 TIMESTAMP NOT NULL,
    order_status            VARCHAR(30),
    delivery_status         VARCHAR(30),
    payment_type            VARCHAR(20),
    quantity                SMALLINT NOT NULL CHECK (quantity > 0),
    sales                   NUMERIC(12,2) NOT NULL,     -- gross, before discount
    discount                NUMERIC(12,2),
    net_sales               NUMERIC(12,2) NOT NULL,     -- after discount
    profit                  NUMERIC(12,2),
    days_shipping_real      SMALLINT NOT NULL CHECK (days_shipping_real >= 0),
    days_shipping_scheduled SMALLINT NOT NULL CHECK (days_shipping_scheduled >= 0),
    lead_time_gap_days      SMALLINT NOT NULL,          -- real - scheduled (+ = late)
    is_late                 BOOLEAN  NOT NULL,
    is_on_time              BOOLEAN  NOT NULL,
    is_canceled             BOOLEAN  NOT NULL
);

-- Indexes on the foreign keys speed up the joins used by every KPI view.
CREATE INDEX ix_fact_order_date ON fact_order_line(order_date_key);
CREATE INDEX ix_fact_geo        ON fact_order_line(geo_key);
CREATE INDEX ix_fact_mode       ON fact_order_line(shipping_mode_key);
CREATE INDEX ix_fact_product    ON fact_order_line(product_id);
CREATE INDEX ix_fact_customer   ON fact_order_line(customer_id);
