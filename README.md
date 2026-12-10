# Supply Chain KPI Analytics: ETL + PostgreSQL + Power BI

End-to-end delivery-performance analytics on **180k+ order lines**:
a tested **Python ETL pipeline** cleans and validates raw order data, loads it into a
**PostgreSQL star schema**, **SQL views** calculate supply chain KPIs, and a
**Power BI dashboard** shows where and why shipments run late.

![Python](https://img.shields.io/badge/Python-pandas-blue) ![SQL](https://img.shields.io/badge/SQL-PostgreSQL-blue) ![Power BI](https://img.shields.io/badge/Power%20BI-DAX%20%7C%20Power%20Query-yellow) ![Tests](https://img.shields.io/badge/tests-pytest-green)

---

## Business questions
1. How reliable is delivery? (**on-time rate**, late rate, cancel rate)
2. How far are actual shipping times from what was promised? (**lead time gap**)
3. Which **shipping modes, markets and regions** cause most late deliveries?
4. Is performance getting better or worse month to month?
5. Where should a distribution team act first?

## Architecture

```mermaid
flowchart LR
    A[Raw CSV<br/>DataCo, 180k rows] --> B[Extract<br/>keep 32 columns,<br/>drop personal data]
    B --> C[Transform<br/>types, dedupe]
    C --> D{Validate<br/>10 rules}
    D -- critical fail --> Q[(quarantine/<br/>rejected_rows.csv)]
    D -- ok --> E[Derive KPI flags<br/>build star schema]
    E --> F[(PostgreSQL<br/>star schema)]
    F --> G[SQL KPI views]
    G --> H[Power BI<br/>3-page dashboard]
    G --> I[analyze.py<br/>summary + charts]
```

## Tech stack
| Layer | Tools |
|---|---|
| ETL & data quality | Python 3, pandas, SQLAlchemy, psycopg2 (`COPY` bulk load), pytest |
| Storage & modelling | PostgreSQL 16 (Docker), star schema, indexes, constraints |
| KPI logic | SQL views: CTEs, `FILTER`, window functions (`LAG`, `RANK`, `ROW_NUMBER`, running `SUM`) |
| Reporting | Power BI (Power Query, DAX, time intelligence, drill-down, decomposition tree), matplotlib |

## Data model (star schema)

```mermaid
erDiagram
    fact_order_line }o--|| dim_date : "order_date_key"
    fact_order_line }o--|| dim_customer : customer_id
    fact_order_line }o--|| dim_product : product_id
    fact_order_line }o--|| dim_geography : geo_key
    fact_order_line }o--|| dim_shipping_mode : shipping_mode_key
    fact_order_line {
        int order_item_id PK
        int order_id
        numeric net_sales
        int days_shipping_real
        int days_shipping_scheduled
        bool is_late
        bool is_on_time
    }
```
**Grain:** one row per order line. `ship_date_key` is a second (inactive in Power BI) link to `dim_date`.

## KPI definitions
Same definitions in SQL (`sql/02_kpi_views.sql`) and DAX (`powerbi/DAX_measures.dax`):

| KPI | Definition |
|---|---|
| On-time rate | on-time lines ÷ delivered (non-cancelled) lines |
| Late rate | lines where real shipping days > scheduled ÷ delivered lines |
| Lead time gap | avg real shipping days − avg scheduled days (+ = slower than promised) |
| Cancel rate | cancelled lines ÷ all lines |
| Profit margin | profit ÷ net sales |

## Data quality
The pipeline checks every row before loading:
- **Critical** (row rejected → `data/quarantine/`): missing keys, unreadable dates, negative/missing shipping days, quantity ≤ 0, missing sales.
- **Warning** (row kept, counted): ship date before order date, source late flag disagrees with real vs scheduled days, unknown shipping mode/status, loss-making lines.
- The run **stops** if more than 1 % of rows fail critical rules, so bad data never reaches the dashboard silently.
- Duplicate order lines are removed; personal data (names, e-mail, password hash, street) is never loaded.
- Results go to `reports/data_quality_report.json`.

## Key findings
<!-- TODO (Jatin): replace this block after running on the REAL dataset.
     Take the numbers from reports/kpi_summary.md. Never use numbers from the synthetic sample. -->
_To be completed after analysing the full dataset._

## Recommendations
<!-- TODO (Jatin): write 3 short, actionable recommendations based on your findings.
     Pattern: [What you saw] -> [What to do] -> [Which KPI shows if it worked]. -->
_To be completed._

## Dashboard
<!-- TODO: add screenshots after building the report (see powerbi/POWERBI_BUILD_GUIDE.md) -->
| Executive overview | Delivery performance | Region drill-down |
|---|---|---|
| ![](powerbi/screenshots/page1_overview.png) | ![](powerbi/screenshots/page2_delivery.png) | ![](powerbi/screenshots/page3_drilldown.png) |

---

## Quickstart

**Requirements:** Python 3.10+, Docker Desktop, (Windows) Power BI Desktop.

```bash
git clone https://github.com/Jatin1Mathur/supply-chain-kpi-analytics.git
cd supply-chain-kpi-analytics
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env                                    # Windows: copy .env.example .env

docker compose up -d                                    # PostgreSQL on localhost:5432
```

**Get the data:** download *DataCo SMART SUPPLY CHAIN FOR BIG DATA ANALYSIS* from Kaggle
and put `DataCoSupplyChainDataset.csv` into `data/raw/`.

```bash
sc-kpi-etl --export-csv     # extract → validate → load (+ CSVs for Power BI)
sc-kpi-analyze              # reports/kpi_summary.md + charts in reports/figures/
pytest                      # unit tests
```

No dataset yet? Try everything with synthetic data (numbers are meaningless):
```bash
sc-kpi-sample --rows 20000
sc-kpi-etl --csv data/sample/DataCo_sample_synthetic.csv
```

Then build the dashboard: [`powerbi/POWERBI_BUILD_GUIDE.md`](powerbi/POWERBI_BUILD_GUIDE.md).

## Project structure
```
├── src/sc_kpi/
│   ├── extract.py      # read CSV, select & rename columns, drop personal data
│   ├── transform.py    # types, duplicates, KPI flags, star schema
│   ├── validate.py     # critical / warning data-quality rules
│   ├── load.py         # PostgreSQL load (COPY), views, row-count check
│   ├── pipeline.py     # CLI: sc-kpi-etl
│   ├── analyze.py      # CLI: sc-kpi-analyze (summary + charts)
│   └── sample.py       # CLI: sc-kpi-sample (synthetic test data)
├── sql/
│   ├── 01_schema.sql           # tables, keys, constraints, indexes
│   ├── 02_kpi_views.sql        # KPI views used by Power BI
│   └── 03_analysis_queries.sql # ad-hoc analysis queries
├── powerbi/            # DAX measures, build guide, .pbix, screenshots
├── reports/            # generated summary, charts, data-quality report
├── tests/              # pytest
└── docs/LEARNING_GUIDE.md
```

## Dataset & licence
Data: *DataCo SMART SUPPLY CHAIN FOR BIG DATA ANALYSIS* (Constante, Silva & Pereira, Mendeley Data, 2019),
available on Kaggle. The dataset is not included in this repository; download it from the source.
Code: MIT licence.
