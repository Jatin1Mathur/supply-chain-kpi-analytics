# Power BI build guide

Builds `powerbi/supply_chain_kpi.pbix`: 3 report pages on top of the PostgreSQL star schema.
Time needed: about 3–4 hours the first time.

> **Power BI Desktop only runs on Windows** (free, from the Microsoft Store).
> On a Mac, use a Windows virtual machine (e.g. UTM/Parallels) or a university Windows PC.

---

## 1. Connect to the data

**Option A: PostgreSQL (recommended, matches the CV)**
1. Start the database and run the ETL first (see README Quickstart).
2. Power BI Desktop → **Home → Get data → PostgreSQL database**.
3. Server: `localhost:5432`, Database: `supply_chain`, Data connectivity mode: **Import**.
4. Credentials: choose **Database**, user `sc_user`, password `sc_pass`.
5. Tick the 6 tables: `dim_date`, `dim_customer`, `dim_product`, `dim_geography`,
   `dim_shipping_mode`, `fact_order_line` → **Transform Data** (opens Power Query).

**Option B: CSV fallback.** Run `sc-kpi-etl --export-csv`, then use
**Get data → Folder** on `data/processed/` or load the 6 CSV files one by one.

## 2. Power Query (light cleaning, so you can talk about it)
In Power Query Editor:
- Check every column's type (`full_date` = Date, `order_ts` = Date/Time, money = Fixed decimal number, flags = True/False).
- `dim_geography`: add a column **Region Label** = `[market] & " – " & [order_region]` (Add Column → Custom Column).
- `fact_order_line`: remove `order_ts` and `ship_ts` if you don't need hour-level detail (smaller model).
- **Close & Apply**.

## 3. Model view (the star schema)
1. Power BI usually detects relationships; check them in **Model view** and fix if needed:

| From (many) | To (one) | Active |
|---|---|---|
| fact_order_line[order_date_key] | dim_date[date_key] | ✅ yes |
| fact_order_line[ship_date_key] | dim_date[date_key] | ❌ no (inactive, used by `USERELATIONSHIP`) |
| fact_order_line[customer_id] | dim_customer[customer_id] | ✅ |
| fact_order_line[product_id] | dim_product[product_id] | ✅ |
| fact_order_line[geo_key] | dim_geography[geo_key] | ✅ |
| fact_order_line[shipping_mode_key] | dim_shipping_mode[shipping_mode_key] | ✅ |

2. All relationships: cardinality **Many-to-one**, cross-filter direction **Single**.
3. Select `dim_date` → **Table tools → Mark as date table** → column `full_date`.
4. `dim_date[month_name]` → **Sort by column** → `month`.
5. Hierarchies: in `dim_geography` create **Geography** = market → order_region → order_country;
   in `dim_date` create **Calendar** = year → quarter → month_name.
6. Hide the key columns (`*_key`, `*_id`) from report view so users only see readable fields.

## 4. Measures
**Home → Enter data** → name the table `_Measures` → Load.
Create each measure from [`DAX_measures.dax`](DAX_measures.dax) with **New measure** on `_Measures`.
Formatting: rates as **Percentage, 1 decimal**; days as **Decimal, 2**; money as **Currency, 0**.

## 5. Report pages

Use one theme colour for data (e.g. blue `#257de0`) and grey for everything else.
Put slicers in one row at the top of every page: **Year**, **Market**, **Shipping mode**
(View → Sync slicers, so a filter on one page applies to all).

### Page 1 – Executive overview
| Visual | Fields |
|---|---|
| 5 Card visuals | Net Sales · Orders · On-Time Rate % · Late Rate % · Lead Time Gap (days) |
| Line chart | X: dim_date[month_start] · Y: On-Time Rate % · add a constant line at On-Time Target |
| Bar chart | Y: dim_shipping_mode[shipping_mode] · X: Late Rate % (sorted descending) |
| Bar chart | Y: dim_geography[market] · X: Late Rate % |
| Text box | 2–3 sentence summary of the main finding (write it after you see real numbers) |

### Page 2 – Delivery performance
| Visual | Fields |
|---|---|
| Matrix (heatmap) | Rows: market · Columns: shipping_mode · Values: Late Rate % → **Conditional formatting → Background colour** (white → blue) |
| Clustered bar | Y: shipping_mode · X: Avg Scheduled Days **and** Avg Real Days (same unit, one axis) |
| Table (Pareto) | category_name · Late Lines · Late Rate % · Share of Late Lines % (sort by Late Lines) |
| Line chart | X: month_start · Y: On-Time Rate MoM (pp) |

### Page 3 – Region drill-down & root cause
| Visual | Fields |
|---|---|
| Bar chart with drill-down | Y: **Geography** hierarchy · X: Late Rate % (turn on drill mode to go market → region → country) |
| Decomposition tree | Analyze: Late Lines · Explain by: market, order_region, shipping_mode, category_name, segment |
| Table | Region Label · Delivered Lines · Late Rate % · Net Sales, with **conditional formatting icons** on Late Rate % |

**Tooltip page (nice extra):** new page → Page information → *Allow use as tooltip*, size *Tooltip*;
add a small card with Late Rate % and Avg Real Days. Then on page 1 bar charts → Format → Tooltip → Page → your tooltip page.

## 6. Finish
- **File → Save as** `powerbi/supply_chain_kpi.pbix`.
- Take one screenshot per page (Windows: `Win + Shift + S`), save as
  `powerbi/screenshots/page1_overview.png`, `page2_delivery.png`, `page3_drilldown.png`.
- Optional: **File → Export → Export to PDF** → `powerbi/supply_chain_kpi.pdf` (recruiters can open it without Power BI).
- Check the cards match `reports/kpi_summary.md`. Same numbers in SQL and DAX = your definitions are consistent.
  This is a good thing to mention in the interview.
