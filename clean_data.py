import json
import os
import re
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(BASE_DIR, "data", "raw")
CLEAN_CSV_PATH = os.path.join(BASE_DIR, "data", "cleaned_facility_data.csv")
MOCK_JSON_PATH = os.path.join(BASE_DIR, "data", "mock_region_benchmarks.json")
LOG_PATH = os.path.join(BASE_DIR, "output", "cleaning_log.txt")


def load_reference_data():
    with open(MOCK_JSON_PATH, "r", encoding="utf-8") as f:
        ref = json.load(f)

    alias_map = {}
    facility_info = {}
    for item in ref["facilities"]:
        std_id = item["standard_id"]
        facility_info[std_id] = {
            "facility_name": item["official_name"],
            "district": item["district"],
        }
        for alias in item["aliases"]:
            alias_map[alias.strip().lower()] = std_id

    return alias_map, facility_info, ref["thresholds"]


def standardize_facility_id(raw_value, alias_map):
    if pd.isna(raw_value):
        return None
    cleaned = str(raw_value).strip().lower()
    return alias_map.get(cleaned)


def is_valid_month(val):
    if pd.isna(val):
        return False
    return bool(re.match(r"^\d{4}-(0[1-9]|1[0-2])$", str(val).strip()))


def classify_pressure(utilization_pct, demand_ratio, thresholds):
    if (
        utilization_pct >= thresholds["pressure_utilization_pct"]
        or demand_ratio >= thresholds["pressure_demand_ratio"]
    ):
        return "High Pressure"
    if utilization_pct >= thresholds["watch_utilization_pct"]:
        return "Watch"
    return "Normal"


def clean_capacity_file(alias_map, logs):
    path = os.path.join(RAW_DIR, "facility_capacity.csv")
    df = pd.read_csv(path)
    logs.append(f"[facility_capacity.csv] Loaded {len(df)} raw rows")

    df["facility_id"] = df["facility_code"].apply(lambda x: standardize_facility_id(x, alias_map))
    df["month"] = df["month"].astype(str).str.strip()

    unknown_mask = df["facility_id"].isna()
    if unknown_mask.any():
        logs.append(f"  - Dropped {unknown_mask.sum()} row(s) with unrecognized facility_code")
        df = df[~unknown_mask]

    bad_month = ~df["month"].apply(is_valid_month)
    if bad_month.any():
        logs.append(f"  - Dropped {bad_month.sum()} row(s) with invalid month")
        df = df[~bad_month]

    df["allocated_rooms"] = pd.to_numeric(df["allocated_rooms"], errors="coerce")
    df["monthly_capacity"] = pd.to_numeric(df["monthly_capacity"], errors="coerce")

    missing_mask = df[["allocated_rooms", "monthly_capacity"]].isna().any(axis=1)
    if missing_mask.any():
        logs.append(f"  - Dropped {missing_mask.sum()} row(s) with missing capacity values")
        df = df[~missing_mask]

    invalid_mask = (df["allocated_rooms"] <= 0) | (df["monthly_capacity"] <= 0)
    if invalid_mask.any():
        logs.append(f"  - Dropped {invalid_mask.sum()} row(s) with non-positive capacity or rooms")
        df = df[~invalid_mask]

    before_dup = len(df)
    df = df.drop_duplicates(subset=["facility_id", "month"], keep="first")
    if len(df) < before_dup:
        logs.append(f"  - Removed {before_dup - len(df)} duplicate row(s)")

    df["allocated_rooms"] = df["allocated_rooms"].astype(int)
    df["monthly_capacity"] = df["monthly_capacity"].astype(int)
    return df[["facility_id", "month", "allocated_rooms", "monthly_capacity"]]


def clean_staffing_file(alias_map, logs):
    path = os.path.join(RAW_DIR, "staffing_visits.csv")
    df = pd.read_csv(path)
    logs.append(f"[staffing_visits.csv] Loaded {len(df)} raw rows")

    df["facility_id"] = df["site_id"].apply(lambda x: standardize_facility_id(x, alias_map))
    df["month"] = df["report_month"].astype(str).str.strip()

    unknown_mask = df["facility_id"].isna()
    if unknown_mask.any():
        bad_ids = df.loc[unknown_mask, "site_id"].tolist()
        logs.append(f"  - Dropped {unknown_mask.sum()} row(s) with unknown site_id: {bad_ids}")
        df = df[~unknown_mask]

    bad_month = ~df["month"].apply(is_valid_month)
    if bad_month.any():
        logs.append(f"  - Dropped {bad_month.sum()} row(s) with invalid report_month")
        df = df[~bad_month]

    df["staff_scheduled"] = pd.to_numeric(df["staff_scheduled"], errors="coerce")
    df["service_visits"] = pd.to_numeric(df["service_visits"], errors="coerce")

    missing_visits = df["service_visits"].isna()
    if missing_visits.any():
        logs.append(f"  - Dropped {missing_visits.sum()} row(s) missing service_visits")
        df = df[~missing_visits]

    invalid_mask = (df["service_visits"] < 0) | (df["staff_scheduled"] <= 0)
    if invalid_mask.any():
        logs.append(f"  - Dropped {invalid_mask.sum()} row(s) with negative visits or invalid staff")
        df = df[~invalid_mask]

    # Fill missing staff count using that facility's median instead of losing the visit record
    missing_staff = df["staff_scheduled"].isna()
    if missing_staff.any():
        medians = df.groupby("facility_id")["staff_scheduled"].transform("median")
        df["staff_scheduled"] = df["staff_scheduled"].fillna(medians).round()
        logs.append(f"  - Imputed {missing_staff.sum()} missing staff_scheduled value(s) using facility median")

    before_dup = len(df)
    df = df.drop_duplicates(subset=["facility_id", "month"], keep="first")
    if len(df) < before_dup:
        logs.append(f"  - Removed {before_dup - len(df)} duplicate row(s)")

    df["staff_scheduled"] = df["staff_scheduled"].astype(int)
    df["service_visits"] = df["service_visits"].astype(int)
    return df[["facility_id", "month", "staff_scheduled", "service_visits"]]


def clean_appointments_file(alias_map, logs):
    path = os.path.join(RAW_DIR, "appointments.csv")
    df = pd.read_csv(path)
    logs.append(f"[appointments.csv] Loaded {len(df)} raw rows")

    df["facility_id"] = df["clinic_name"].apply(lambda x: standardize_facility_id(x, alias_map))
    df["month"] = df["period"].fillna("").astype(str).str.strip()

    unknown_mask = df["facility_id"].isna()
    if unknown_mask.any():
        logs.append(f"  - Dropped {unknown_mask.sum()} row(s) with unrecognized clinic_name")
        df = df[~unknown_mask]

    bad_month = ~df["month"].apply(is_valid_month)
    if bad_month.any():
        logs.append(f"  - Dropped {bad_month.sum()} row(s) with missing or invalid period")
        df = df[~bad_month]

    df["appointments_booked"] = pd.to_numeric(df["appointments_booked"], errors="coerce")
    df["no_shows"] = pd.to_numeric(df["no_shows"], errors="coerce")

    missing_appts = df["appointments_booked"].isna()
    if missing_appts.any():
        logs.append(f"  - Dropped {missing_appts.sum()} row(s) missing appointments_booked")
        df = df[~missing_appts]

    invalid_mask = (df["appointments_booked"] < 0) | (df["no_shows"] < 0)
    if invalid_mask.any():
        logs.append(f"  - Dropped {invalid_mask.sum()} row(s) with negative appointment/no-show counts")
        df = df[~invalid_mask]

    missing_noshows = df["no_shows"].isna()
    if missing_noshows.any():
        medians = df.groupby("facility_id")["no_shows"].transform("median")
        df["no_shows"] = df["no_shows"].fillna(medians).round()
        logs.append(f"  - Imputed {missing_noshows.sum()} missing no_shows value(s) using facility median")

    before_dup = len(df)
    df = df.drop_duplicates(subset=["facility_id", "month"], keep="first")
    if len(df) < before_dup:
        logs.append(f"  - Removed {before_dup - len(df)} duplicate row(s)")

    df["appointments_booked"] = df["appointments_booked"].astype(int)
    df["no_shows"] = df["no_shows"].astype(int)
    return df[["facility_id", "month", "appointments_booked", "no_shows"]]


def run_cleaning():
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    alias_map, facility_info, thresholds = load_reference_data()
    logs = ["=== Data Cleaning & Standardization Log ==="]

    cap_df = clean_capacity_file(alias_map, logs)
    staff_df = clean_staffing_file(alias_map, logs)
    appt_df = clean_appointments_file(alias_map, logs)

    merged = cap_df.merge(staff_df, on=["facility_id", "month"], how="inner")
    merged = merged.merge(appt_df, on=["facility_id", "month"], how="inner")

    merged["facility_name"] = merged["facility_id"].map(lambda x: facility_info[x]["facility_name"])
    merged["district"] = merged["facility_id"].map(lambda x: facility_info[x]["district"])

    merged["utilization_pct"] = ((merged["service_visits"] / merged["monthly_capacity"]) * 100).round(1)
    merged["demand_capacity_ratio"] = (merged["appointments_booked"] / merged["monthly_capacity"]).round(2)
    merged["pressure_flag"] = merged.apply(
        lambda row: classify_pressure(row["utilization_pct"], row["demand_capacity_ratio"], thresholds),
        axis=1,
    )

    ordered_cols = [
        "facility_id",
        "facility_name",
        "district",
        "month",
        "allocated_rooms",
        "staff_scheduled",
        "monthly_capacity",
        "service_visits",
        "appointments_booked",
        "no_shows",
        "utilization_pct",
        "demand_capacity_ratio",
        "pressure_flag",
    ]
    merged = merged[ordered_cols].sort_values(["month", "facility_id"]).reset_index(drop=True)
    merged.to_csv(CLEAN_CSV_PATH, index=False)

    logs.append(f"\nMerged clean dataset: {len(merged)} records saved to data/cleaned_facility_data.csv")
    pressure_count = (merged["pressure_flag"] == "High Pressure").sum()
    logs.append(f"High Pressure periods flagged: {pressure_count} out of {len(merged)}")

    log_text = "\n".join(logs)
    with open(LOG_PATH, "w", encoding="utf-8") as f:
        f.write(log_text + "\n")

    print(log_text)
    return merged


if __name__ == "__main__":
    run_cleaning()
