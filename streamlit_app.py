import re
import sqlite3
import pandas as pd
import streamlit as st

from clean_data import load_reference_data
from chart_helper import STATIC_CHART_PATH, generate_charts, write_summary_report
import db_helper

st.set_page_config(page_title="Public Health Service Capacity Dashboard", layout="wide")

db_helper.init_db()
_, facility_info, _ = load_reference_data()
facilities, months = db_helper.get_filter_options()

st.title("Public Health Service Capacity Dashboard")
st.caption("Aggregate regional demand, staffing, and facility utilization (no individual clinical data)")

# Sidebar filters
st.sidebar.header("Filters")
fac_options = ["All"] + [f["facility_id"] for f in facilities]
selected_fac = st.sidebar.selectbox(
    "Facility",
    fac_options,
    format_func=lambda x: "All Facilities" if x == "All" else f"{x} - {facility_info[x]['facility_name']}" if x in facility_info else x,
)

month_options = ["All"] + months
selected_month = st.sidebar.selectbox("Month", month_options)

st.sidebar.markdown("---")
if st.sidebar.button("Reset Sample Data"):
    db_helper.reset_db_from_clean_csv()
    st.sidebar.success("Database reset from cleaned CSV files.")
    st.rerun()

records = db_helper.get_all_records(
    facility_id=None if selected_fac == "All" else selected_fac,
    month=None if selected_month == "All" else selected_month,
)
overall, facility_summaries = db_helper.calculate_summaries(records)

if records:
    generate_charts(records, facility_summaries)

all_records = db_helper.get_all_records()
all_overall, all_fac_summaries = db_helper.calculate_summaries(all_records)
write_summary_report(all_records, all_overall, all_fac_summaries)

# Summary metrics
col1, col2, col3 = st.columns(3)
col1.metric(
    "Average Utilization",
    f"{overall['avg_utilization']}%",
    f"{overall['total_visits']} visits / {overall['total_capacity']} slots",
)
col2.metric(
    "Demand-to-Capacity Ratio",
    f"{overall['overall_demand_ratio']}",
    f"{overall['total_appointments']} booked appointments",
)
peak_text = (
    f"Peak: {overall['peak_record']['facility_id']} ({overall['peak_record']['month']}) at {overall['peak_record']['utilization_pct']}%"
    if overall["peak_record"]
    else "No matching records"
)
col3.metric(
    "High Pressure Periods",
    f"{overall['high_pressure_count']} / {overall['total_records']}",
    peak_text,
)

st.subheader("Capacity vs Demand & Utilization Chart")
if records:
    st.image(STATIC_CHART_PATH, use_column_width=True)
else:
    st.info("No records match the current filter.")

st.subheader("Facility Summary")
if facility_summaries:
    fac_df = pd.DataFrame(facility_summaries)
    st.dataframe(fac_df, use_container_width=True, hide_index=True)

st.subheader("Monthly Facility Records (SQLite Database)")
if records:
    rec_df = pd.DataFrame(records)
    st.dataframe(rec_df, use_container_width=True, hide_index=True)

st.subheader("Manage Records (Add / Update / Delete)")
tab_add, tab_edit, tab_delete = st.tabs(["Add Record", "Update Record", "Delete Record"])

with tab_add:
    with st.form("add_record_form"):
        c1, c2, c3, c4 = st.columns(4)
        new_fac = c1.selectbox(
            "Facility",
            list(facility_info.keys()),
            format_func=lambda x: f"{x} - {facility_info[x]['facility_name']}",
        )
        new_month = c2.text_input("Month (YYYY-MM)", value="2026-04")
        new_rooms = c3.number_input("Allocated Rooms", min_value=1, value=8, step=1)
        new_staff = c4.number_input("Staff Scheduled", min_value=1, value=14, step=1)

        c5, c6, c7, c8 = st.columns(4)
        new_cap = c5.number_input("Monthly Capacity", min_value=1, value=600, step=10)
        new_visits = c6.number_input("Service Visits", min_value=0, value=510, step=10)
        new_booked = c7.number_input("Appointments Booked", min_value=0, value=540, step=10)
        new_noshows = c8.number_input("No-Shows", min_value=0, value=30, step=1)

        submitted = st.form_submit_button("Add Record")
        if submitted:
            if not re.match(r"^\d{4}-(0[1-9]|1[0-2])$", new_month.strip()):
                st.error("Month must be in YYYY-MM format (for example, 2026-04).")
            else:
                info = facility_info[new_fac]
                try:
                    db_helper.add_record(
                        facility_id=new_fac,
                        facility_name=info["facility_name"],
                        district=info["district"],
                        month=new_month.strip(),
                        allocated_rooms=int(new_rooms),
                        staff_scheduled=int(new_staff),
                        monthly_capacity=int(new_cap),
                        service_visits=int(new_visits),
                        appointments_booked=int(new_booked),
                        no_shows=int(new_noshows),
                    )
                    st.success(f"Added record for {new_fac} ({new_month.strip()}).")
                    st.rerun()
                except sqlite3.IntegrityError:
                    st.error(f"A record for {new_fac} in {new_month.strip()} already exists.")

with tab_edit:
    if not all_records:
        st.info("No records available to update.")
    else:
        record_map = {
            f"ID {r['id']} - {r['facility_id']} ({r['month']})": r for r in all_records
        }
        chosen_label = st.selectbox("Select record to update", list(record_map.keys()))
        chosen = record_map[chosen_label]

        with st.form("edit_record_form"):
            e1, e2, e3 = st.columns(3)
            up_rooms = e1.number_input("Allocated Rooms", min_value=1, value=int(chosen["allocated_rooms"]), step=1)
            up_staff = e2.number_input("Staff Scheduled", min_value=1, value=int(chosen["staff_scheduled"]), step=1)
            up_cap = e3.number_input("Monthly Capacity", min_value=1, value=int(chosen["monthly_capacity"]), step=1)

            e4, e5, e6 = st.columns(3)
            up_visits = e4.number_input("Service Visits", min_value=0, value=int(chosen["service_visits"]), step=10)
            up_booked = e5.number_input("Appointments Booked", min_value=0, value=int(chosen["appointments_booked"]), step=10)
            up_noshows = e6.number_input("No-Shows", min_value=0, value=int(chosen["no_shows"]), step=1)

            if st.form_submit_button("Save Changes"):
                db_helper.update_record(
                    record_id=chosen["id"],
                    allocated_rooms=int(up_rooms),
                    staff_scheduled=int(up_staff),
                    monthly_capacity=int(up_cap),
                    service_visits=int(up_visits),
                    appointments_booked=int(up_booked),
                    no_shows=int(up_noshows),
                )
                st.success(f"Updated {chosen['facility_id']} ({chosen['month']}).")
                st.rerun()

with tab_delete:
    if not all_records:
        st.info("No records available to delete.")
    else:
        del_map = {
            f"ID {r['id']} - {r['facility_id']} ({r['month']})": r for r in all_records
        }
        del_label = st.selectbox("Select record to delete", list(del_map.keys()), key="del_select")
        del_rec = del_map[del_label]
        if st.button("Delete Selected Record"):
            db_helper.delete_record(del_rec["id"])
            st.success(f"Deleted {del_rec['facility_id']} ({del_rec['month']}).")
            st.rerun()

st.subheader("Methodology & Data Limitations")
st.markdown(
    """
- **Key Standardization:** Raw monthly CSVs used mixed facility keys (`FAC-01`, `101`, `Northside Clinic`), mapped to standard IDs using `data/mock_region_benchmarks.json`.
- **Pressure Rule:** Periods with utilization >= 85% or demand-to-capacity ratio >= 1.0 are flagged as **High Pressure**; 80%-84.9% is flagged as **Watch**.
- **Data Limitations:** Counts are synthetic monthly aggregates (daily peaks are smoothed out). One missing `staff_scheduled` value and one missing `no_shows` value were imputed using facility medians, and invalid or unknown rows were dropped during cleaning.
"""
)
