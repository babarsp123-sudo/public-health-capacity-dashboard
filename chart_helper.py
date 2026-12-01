import os

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_CHART_PATH = os.path.join(BASE_DIR, "static", "chart.png")
OUTPUT_CHART_PATH = os.path.join(BASE_DIR, "output", "capacity_report_chart.png")
SUMMARY_REPORT_PATH = os.path.join(BASE_DIR, "output", "summary_report.txt")


def generate_charts(records, facility_summaries):
    os.makedirs(os.path.dirname(STATIC_CHART_PATH), exist_ok=True)
    os.makedirs(os.path.dirname(OUTPUT_CHART_PATH), exist_ok=True)

    if not records:
        return

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    fig.patch.set_facecolor("white")

    # Left chart: Total Capacity vs Booked Demand vs Completed Visits by Facility
    fac_ids = [f["facility_id"] for f in facility_summaries]
    capacities = [f["total_capacity"] for f in facility_summaries]
    appointments = [f["total_appointments"] for f in facility_summaries]
    visits = [f["total_visits"] for f in facility_summaries]

    x = np.arange(len(fac_ids))
    width = 0.25

    ax1.bar(x - width, capacities, width, label="Monthly Capacity", color="#4c72b0")
    ax1.bar(x, appointments, width, label="Appointments Booked (Demand)", color="#dd8452")
    ax1.bar(x + width, visits, width, label="Service Visits (Completed)", color="#55a868")

    ax1.set_title("Capacity vs Demand by Facility (Total Period)", fontsize=11, fontweight="bold")
    ax1.set_xlabel("Facility ID")
    ax1.set_ylabel("Number of Service Slots / Visits")
    ax1.set_xticks(x)
    ax1.set_xticklabels(fac_ids)
    ax1.legend(fontsize=8)
    ax1.grid(axis="y", linestyle="--", alpha=0.4)

    # Right chart: Monthly Utilization % for each record with Pressure Thresholds
    labels = [f"{r['facility_id']}\n({r['month'][5:]})" for r in records]
    utils = [r["utilization_pct"] for r in records]
    colors = []
    for r in records:
        if r["pressure_flag"] == "High Pressure":
            colors.append("#c44e52")
        elif r["pressure_flag"] == "Watch":
            colors.append("#e5ae38")
        else:
            colors.append("#4c72b0")

    bars = ax2.bar(range(len(labels)), utils, color=colors, width=0.65)
    ax2.axhline(85, color="#c44e52", linestyle="--", linewidth=1.2, label="Pressure Threshold (85%)")
    ax2.axhline(100, color="#222222", linestyle=":", linewidth=1.2, label="Full Capacity (100%)")

    for bar, val in zip(bars, utils):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            val + 1.5,
            f"{val:.0f}%",
            ha="center",
            va="bottom",
            fontsize=7.5,
        )

    ax2.set_title("Monthly Utilization % & Pressure Periods", fontsize=11, fontweight="bold")
    ax2.set_xlabel("Facility ID and Month")
    ax2.set_ylabel("Utilization (%)")
    ax2.set_ylim(0, max(utils + [110]) + 12)
    ax2.set_xticks(range(len(labels)))
    ax2.set_xticklabels(labels, fontsize=8)
    ax2.legend(fontsize=8, loc="upper right")
    ax2.grid(axis="y", linestyle="--", alpha=0.4)

    plt.tight_layout()
    plt.savefig(STATIC_CHART_PATH, dpi=140)
    plt.savefig(OUTPUT_CHART_PATH, dpi=140)
    plt.close(fig)


def write_summary_report(records, overall, facility_summaries):
    os.makedirs(os.path.dirname(SUMMARY_REPORT_PATH), exist_ok=True)
    lines = [
        "PUBLIC HEALTH SERVICE CAPACITY - SUMMARY REPORT",
        "=" * 52,
        f"Total facility-month records analyzed: {overall['total_records']}",
        f"Average Monthly Utilization: {overall['avg_utilization']}%",
        f"Overall Demand-to-Capacity Ratio: {overall['overall_demand_ratio']}",
        f"Total Service Visits / Capacity: {overall['total_visits']} / {overall['total_capacity']}",
        f"Total Appointments Booked: {overall['total_appointments']}",
        f"High Pressure Periods Flagged: {overall['high_pressure_count']}",
    ]

    if overall["peak_record"]:
        p = overall["peak_record"]
        lines.append(
            f"Highest Pressure Period: {p['facility_id']} ({p['facility_name']}) in {p['month']} "
            f"at {p['utilization_pct']}% utilization (D/C ratio: {p['demand_capacity_ratio']})"
        )

    lines.append("\n--- Facility Breakdown ---")
    for f in facility_summaries:
        lines.append(
            f"{f['facility_id']} ({f['facility_name']}): "
            f"Avg Utilization = {f['avg_utilization']}%, "
            f"Demand/Capacity = {f['demand_ratio']}, "
            f"High Pressure Months = {f['pressure_months']}/{f['months_count']}"
        )

    lines.append("\n--- Flagged High Pressure Periods ---")
    flagged = [r for r in records if r["pressure_flag"] == "High Pressure"]
    if not flagged:
        lines.append("None")
    else:
        for r in flagged:
            lines.append(
                f"  * {r['month']} | {r['facility_id']} ({r['facility_name']}): "
                f"Visits={r['service_visits']}, Booked={r['appointments_booked']}, "
                f"Capacity={r['monthly_capacity']} -> Util={r['utilization_pct']}%, "
                f"D/C={r['demand_capacity_ratio']}"
            )

    lines.append("\n--- Data Limitations ---")
    lines.append("1. Synthetic/aggregate monthly counts only; daily spikes within a month are hidden.")
    lines.append("2. Missing staff_scheduled (1 row) and no_shows (1 row) were imputed with facility medians.")
    lines.append("3. Capacity assumes fixed monthly slots and does not model staff leave or emergency surges.")
    lines.append("4. Records with invalid negative counts or unknown facility IDs were excluded during cleaning.")

    with open(SUMMARY_REPORT_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
