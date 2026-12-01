import os
import sqlite3
import pandas as pd
from clean_data import (
    CLEAN_CSV_PATH,
    classify_pressure,
    load_reference_data,
    run_cleaning,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "health_capacity.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def compute_metrics(monthly_capacity, service_visits, appointments_booked):
    _, _, thresholds = load_reference_data()
    util = round((service_visits / monthly_capacity) * 100, 1)
    ratio = round(appointments_booked / monthly_capacity, 2)
    flag = classify_pressure(util, ratio, thresholds)
    return util, ratio, flag


def init_db():
    conn = get_connection()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS facility_metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            facility_id TEXT NOT NULL,
            facility_name TEXT NOT NULL,
            district TEXT NOT NULL,
            month TEXT NOT NULL,
            allocated_rooms INTEGER NOT NULL,
            staff_scheduled INTEGER NOT NULL,
            monthly_capacity INTEGER NOT NULL,
            service_visits INTEGER NOT NULL,
            appointments_booked INTEGER NOT NULL,
            no_shows INTEGER NOT NULL,
            utilization_pct REAL NOT NULL,
            demand_capacity_ratio REAL NOT NULL,
            pressure_flag TEXT NOT NULL,
            UNIQUE(facility_id, month)
        )
        """
    )
    conn.commit()

    count = conn.execute("SELECT COUNT(*) FROM facility_metrics").fetchone()[0]
    if count == 0:
        if not os.path.exists(CLEAN_CSV_PATH):
            run_cleaning()
        df = pd.read_csv(CLEAN_CSV_PATH)
        df.to_sql("facility_metrics", conn, if_exists="append", index=False)
        conn.commit()
    conn.close()


def reset_db_from_clean_csv():
    run_cleaning()
    conn = get_connection()
    conn.execute("DELETE FROM facility_metrics")
    df = pd.read_csv(CLEAN_CSV_PATH)
    df.to_sql("facility_metrics", conn, if_exists="append", index=False)
    conn.commit()
    conn.close()


def get_all_records(facility_id=None, month=None):
    conn = get_connection()
    query = "SELECT * FROM facility_metrics WHERE 1=1"
    params = []

    if facility_id:
        query += " AND facility_id = ?"
        params.append(facility_id)
    if month:
        query += " AND month = ?"
        params.append(month)

    query += " ORDER BY month ASC, facility_id ASC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_filter_options():
    conn = get_connection()
    facilities = conn.execute(
        "SELECT DISTINCT facility_id, facility_name FROM facility_metrics ORDER BY facility_id"
    ).fetchall()
    months = conn.execute(
        "SELECT DISTINCT month FROM facility_metrics ORDER BY month"
    ).fetchall()
    conn.close()
    return [dict(f) for f in facilities], [m["month"] for m in months]


def get_record_by_id(record_id):
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM facility_metrics WHERE id = ?", (record_id,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def add_record(
    facility_id,
    facility_name,
    district,
    month,
    allocated_rooms,
    staff_scheduled,
    monthly_capacity,
    service_visits,
    appointments_booked,
    no_shows,
):
    util, ratio, flag = compute_metrics(monthly_capacity, service_visits, appointments_booked)
    conn = get_connection()
    conn.execute(
        """
        INSERT INTO facility_metrics (
            facility_id, facility_name, district, month,
            allocated_rooms, staff_scheduled, monthly_capacity,
            service_visits, appointments_booked, no_shows,
            utilization_pct, demand_capacity_ratio, pressure_flag
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            facility_id,
            facility_name,
            district,
            month,
            allocated_rooms,
            staff_scheduled,
            monthly_capacity,
            service_visits,
            appointments_booked,
            no_shows,
            util,
            ratio,
            flag,
        ),
    )
    conn.commit()
    conn.close()


def update_record(
    record_id,
    allocated_rooms,
    staff_scheduled,
    monthly_capacity,
    service_visits,
    appointments_booked,
    no_shows,
):
    util, ratio, flag = compute_metrics(monthly_capacity, service_visits, appointments_booked)
    conn = get_connection()
    conn.execute(
        """
        UPDATE facility_metrics
        SET allocated_rooms = ?,
            staff_scheduled = ?,
            monthly_capacity = ?,
            service_visits = ?,
            appointments_booked = ?,
            no_shows = ?,
            utilization_pct = ?,
            demand_capacity_ratio = ?,
            pressure_flag = ?
        WHERE id = ?
        """,
        (
            allocated_rooms,
            staff_scheduled,
            monthly_capacity,
            service_visits,
            appointments_booked,
            no_shows,
            util,
            ratio,
            flag,
            record_id,
        ),
    )
    conn.commit()
    conn.close()


def delete_record(record_id):
    conn = get_connection()
    conn.execute("DELETE FROM facility_metrics WHERE id = ?", (record_id,))
    conn.commit()
    conn.close()


def calculate_summaries(records):
    if not records:
        return {
            "total_records": 0,
            "avg_utilization": 0.0,
            "overall_demand_ratio": 0.0,
            "high_pressure_count": 0,
            "watch_count": 0,
            "total_visits": 0,
            "total_capacity": 0,
            "total_appointments": 0,
            "peak_record": None,
        }, []

    total_visits = sum(r["service_visits"] for r in records)
    total_capacity = sum(r["monthly_capacity"] for r in records)
    total_appts = sum(r["appointments_booked"] for r in records)

    avg_util = round(sum(r["utilization_pct"] for r in records) / len(records), 1)
    demand_ratio = round(total_appts / total_capacity, 2) if total_capacity else 0.0
    high_pressure = [r for r in records if r["pressure_flag"] == "High Pressure"]
    watch_list = [r for r in records if r["pressure_flag"] == "Watch"]
    peak_record = max(records, key=lambda r: r["utilization_pct"])

    # Per-facility breakdown for quick planner comparison
    by_facility = {}
    for r in records:
        fid = r["facility_id"]
        if fid not in by_facility:
            by_facility[fid] = {
                "facility_id": fid,
                "facility_name": r["facility_name"],
                "district": r["district"],
                "months_count": 0,
                "total_capacity": 0,
                "total_visits": 0,
                "total_appointments": 0,
                "pressure_months": 0,
            }
        entry = by_facility[fid]
        entry["months_count"] += 1
        entry["total_capacity"] += r["monthly_capacity"]
        entry["total_visits"] += r["service_visits"]
        entry["total_appointments"] += r["appointments_booked"]
        if r["pressure_flag"] == "High Pressure":
            entry["pressure_months"] += 1

    facility_summaries = []
    for entry in by_facility.values():
        cap = entry["total_capacity"]
        entry["avg_utilization"] = round((entry["total_visits"] / cap) * 100, 1) if cap else 0.0
        entry["demand_ratio"] = round(entry["total_appointments"] / cap, 2) if cap else 0.0
        facility_summaries.append(entry)

    facility_summaries.sort(key=lambda x: x["facility_id"])

    overall = {
        "total_records": len(records),
        "avg_utilization": avg_util,
        "overall_demand_ratio": demand_ratio,
        "high_pressure_count": len(high_pressure),
        "watch_count": len(watch_list),
        "total_visits": total_visits,
        "total_capacity": total_capacity,
        "total_appointments": total_appts,
        "peak_record": peak_record,
    }
    return overall, facility_summaries
