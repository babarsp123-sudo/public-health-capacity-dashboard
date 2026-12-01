import re
import sqlite3
import time
from flask import Flask, flash, redirect, render_template, request, url_for

from clean_data import load_reference_data
from chart_helper import generate_charts, write_summary_report
import db_helper

app = Flask(__name__)
app.secret_key = "health_capacity_mini_project"


def parse_non_negative_int(value, field_name):
    try:
        num = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name} must be a whole number.")
    if num < 0:
        raise ValueError(f"{field_name} cannot be negative.")
    return num


def parse_positive_int(value, field_name):
    num = parse_non_negative_int(value, field_name)
    if num <= 0:
        raise ValueError(f"{field_name} must be greater than zero.")
    return num


@app.route("/")
def index():
    facility_filter = request.args.get("facility_id", "").strip()
    month_filter = request.args.get("month", "").strip()

    records = db_helper.get_all_records(
        facility_id=facility_filter or None,
        month=month_filter or None,
    )
    overall, facility_summaries = db_helper.calculate_summaries(records)
    facilities, months = db_helper.get_filter_options()
    _, facility_info, _ = load_reference_data()

    if records:
        generate_charts(records, facility_summaries)

    # Keep the exported text report updated with the full database state
    all_records = db_helper.get_all_records()
    all_overall, all_fac_summaries = db_helper.calculate_summaries(all_records)
    write_summary_report(all_records, all_overall, all_fac_summaries)

    return render_template(
        "index.html",
        records=records,
        overall=overall,
        facility_summaries=facility_summaries,
        facilities=facilities,
        months=months,
        facility_info=facility_info,
        selected_facility=facility_filter,
        selected_month=month_filter,
        cache_bust=int(time.time()),
    )


@app.route("/add", methods=["POST"])
def add_record():
    facility_id = request.form.get("facility_id", "").strip()
    month = request.form.get("month", "").strip()

    _, facility_info, _ = load_reference_data()
    if facility_id not in facility_info:
        flash("Please choose a valid standardized facility.", "error")
        return redirect(url_for("index"))

    if not re.match(r"^\d{4}-(0[1-9]|1[0-2])$", month):
        flash("Month must be in YYYY-MM format (for example, 2026-04).", "error")
        return redirect(url_for("index"))

    try:
        rooms = parse_positive_int(request.form.get("allocated_rooms"), "Allocated rooms")
        staff = parse_positive_int(request.form.get("staff_scheduled"), "Staff scheduled")
        capacity = parse_positive_int(request.form.get("monthly_capacity"), "Monthly capacity")
        visits = parse_non_negative_int(request.form.get("service_visits"), "Service visits")
        booked = parse_non_negative_int(request.form.get("appointments_booked"), "Appointments booked")
        no_shows = parse_non_negative_int(request.form.get("no_shows"), "No-shows")
    except ValueError as err:
        flash(str(err), "error")
        return redirect(url_for("index"))

    info = facility_info[facility_id]
    try:
        db_helper.add_record(
            facility_id=facility_id,
            facility_name=info["facility_name"],
            district=info["district"],
            month=month,
            allocated_rooms=rooms,
            staff_scheduled=staff,
            monthly_capacity=capacity,
            service_visits=visits,
            appointments_booked=booked,
            no_shows=no_shows,
        )
        flash(f"Added record for {facility_id} ({month}).", "success")
    except sqlite3.IntegrityError:
        flash(f"A record for {facility_id} in {month} already exists. Edit it instead.", "error")

    return redirect(url_for("index"))


@app.route("/edit/<int:record_id>", methods=["GET", "POST"])
def edit_record(record_id):
    record = db_helper.get_record_by_id(record_id)
    if not record:
        flash("Record not found.", "error")
        return redirect(url_for("index"))

    if request.method == "POST":
        try:
            rooms = parse_positive_int(request.form.get("allocated_rooms"), "Allocated rooms")
            staff = parse_positive_int(request.form.get("staff_scheduled"), "Staff scheduled")
            capacity = parse_positive_int(request.form.get("monthly_capacity"), "Monthly capacity")
            visits = parse_non_negative_int(request.form.get("service_visits"), "Service visits")
            booked = parse_non_negative_int(request.form.get("appointments_booked"), "Appointments booked")
            no_shows = parse_non_negative_int(request.form.get("no_shows"), "No-shows")
        except ValueError as err:
            flash(str(err), "error")
            return render_template("edit.html", record=record)

        db_helper.update_record(
            record_id=record_id,
            allocated_rooms=rooms,
            staff_scheduled=staff,
            monthly_capacity=capacity,
            service_visits=visits,
            appointments_booked=booked,
            no_shows=no_shows,
        )
        flash(f"Updated {record['facility_id']} ({record['month']}).", "success")
        return redirect(url_for("index"))

    return render_template("edit.html", record=record)


@app.route("/delete/<int:record_id>", methods=["POST"])
def delete_record(record_id):
    record = db_helper.get_record_by_id(record_id)
    if record:
        db_helper.delete_record(record_id)
        flash(f"Deleted record for {record['facility_id']} ({record['month']}).", "success")
    else:
        flash("Record not found.", "error")
    return redirect(url_for("index"))


@app.route("/reset", methods=["POST"])
def reset_data():
    db_helper.reset_db_from_clean_csv()
    flash("Database reset from cleaned source files.", "success")
    return redirect(url_for("index"))


if __name__ == "__main__":
    db_helper.init_db()
    app.run(debug=True, port=5001)
