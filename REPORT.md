# Public Health Service Capacity Dashboard - Project Report

## 1. Objective
Build a lightweight, database-backed capacity planning dashboard using aggregate monthly facility data (no individual patient or clinical records). The main problem addressed is combining separate monthly files that use inconsistent facility identifiers and spotting periods where service demand exceeds available capacity.

## 2. Steps Performed

1. **Input Sources Prepared (`data/raw/` and `data/mock_region_benchmarks.json`)**
   - `facility_capacity.csv`: room counts and monthly slot capacity using codes like `FAC-01`.
   - `staffing_visits.csv`: scheduled staff and completed service visits using site IDs like `101`, `F03`, and `f04`.
   - `appointments.csv`: booked appointments and no-shows using clinic names like `Northside Clinic` and `eastgate_hc`.
   - `mock_region_benchmarks.json`: saved mock regional registry response mapping all facility aliases to standard IDs (`FAC-01` to `FAC-04`) and defining pressure thresholds (80% Watch, 85% High Pressure, 100% Full Capacity).

2. **Data Cleaning and Standardization (`clean_data.py`)**
   - Standardized all facility identifiers across the three CSV files to `FAC-01` through `FAC-04`.
   - Dropped rows with unknown facility codes (`999`), missing or invalid months, negative counts, or missing core metrics (`monthly_capacity`).
   - Imputed one missing `staff_scheduled` value and one missing `no_shows` value using each facility's median so valid visit totals were preserved.
   - Removed duplicate `(facility_id, month)` rows across all three inputs.
   - Merged the cleaned tables into `data/cleaned_facility_data.csv` (12 valid facility-month records) and saved the audit trail to `output/cleaning_log.txt`.

3. **Database & Dashboard (`db_helper.py`, `chart_helper.py`, `app.py`)**
   - Loaded the cleaned CSV into SQLite (`health_capacity.db`, table `facility_metrics`).
   - Implemented view, filter, add, edit, delete, and reset operations through a Flask web interface.
   - Calculated overall and per-facility summaries along with two Matplotlib charts saved to `output/capacity_report_chart.png` and a text report saved to `output/summary_report.txt`.

## 3. Key Findings
- **Overall Utilization:** Across the 12 facility-month records (Jan-Mar 2026), total completed visits were 6,435 out of 7,940 available capacity slots (average monthly utilization of **83.3%**), with an overall demand-to-capacity ratio of **0.88** (7,025 appointments booked).
- **High Pressure Periods:** **6 out of 12** facility-months were flagged as `High Pressure` (utilization >= 85% or demand-to-capacity ratio >= 1.0):
  - `FAC-03` (Southview Primary Care) was under pressure in all three months and exceeded capacity in **2026-02** (**103.8% utilization**, 415 visits vs 400 capacity, demand-to-capacity ratio **1.14**).
  - `FAC-01` (Northside Community Clinic) crossed the pressure threshold in **2026-02** (92.2% utilization, D/C 1.05) and **2026-03** (95.2% utilization, D/C 1.05).
  - `FAC-02` (Eastgate Health Center) reached **85.1%** utilization in **2026-03**.
- **Available Spare Capacity:** `FAC-04` (Westend Urgent Hub) stayed in the `Normal` range across all three months (68.9% to 77.2% utilization, average 73.7%), suggesting overflow appointments or temporary staff support could be balanced toward Southview and Northside.

## 4. Data Limitations
- **Monthly Aggregation:** Monthly totals smooth out day-to-day or week-to-week spikes; a clinic showing 85% monthly utilization may still experience severe overcrowding on peak Mondays or mornings.
- **Imputed Values:** One missing `staff_scheduled` entry (`FAC-02`, 2026-02) and one missing `no_shows` entry (`FAC-03`, 2026-03) were estimated using facility medians rather than confirmed operational logs.
- **Static Capacity Assumption:** `monthly_capacity` is treated as a fixed ceiling per month and does not capture unplanned staff leave, equipment downtime, or walk-in emergencies.
- **Excluded Records:** Rows with unrecognized facility IDs (`999`), missing months, or negative counts were dropped during cleaning and are not reflected in totals.
