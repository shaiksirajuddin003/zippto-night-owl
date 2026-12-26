import json
import sqlite3
import pandas as pd

# 1. Load raw data
orders_raw = pd.read_csv("data/orders.csv", low_memory=False)
stores = pd.read_csv("data/stores.csv")
customers = pd.read_csv("data/customers.csv")
exp = pd.read_csv("data/experiment_assignment.csv")
rider_cost = pd.read_csv("data/cost_rider_by_hour.csv")
with open("data/cost_sheet.json") as f:
    cost_sheet = json.load(f)

# 2. Standardize city names
city_map = {
    "Bengaluru": "Bengaluru", "bengaluru": "Bengaluru", "Bangalore": "Bengaluru", "BLR": "Bengaluru",
    "Mumbai": "Mumbai", "mumbai": "Mumbai", "Bombay": "Mumbai",
    "Gurugram": "Gurugram", "gurugram": "Gurugram", "Gurgaon": "Gurugram",
    "Hyderabad": "Hyderabad", "hyderabad": "Hyderabad", "Hyd": "Hyderabad",
}
orders = orders_raw.copy()
orders["city"] = orders["city"].str.strip().map(city_map)

# 3. Convert mixed UTC / IST timestamps to IST
utc_mask = orders["created_at"].astype(str).str.endswith("Z")
ts_utc = pd.to_datetime(orders.loc[utc_mask, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata")
ts_ist = pd.to_datetime(orders.loc[~utc_mask, "created_at"]).dt.tz_localize("Asia/Kolkata")

orders["created_at_ist"] = pd.Series(index=orders.index, dtype="datetime64[ns, Asia/Kolkata]")
orders.loc[utc_mask, "created_at_ist"] = ts_utc
orders.loc[~utc_mask, "created_at_ist"] = ts_ist

# 4. Deduplicate by order_id (prefer 'app' over 'legacy_pos')
orders["is_app"] = orders["source_system"] == "app"
orders = (
    orders.sort_values(["order_id", "is_app"], ascending=[True, False])
    .drop_duplicates(subset=["order_id"], keep="first")
    .copy()
)

# 5. Remove test orders
orders = orders[~orders["is_test"]].copy()

# 6. Join refunds (-R suffix) onto delivered orders
delivered = orders[orders["status"] == "DELIVERED"].copy()
refunds = orders[orders["status"] == "REFUNDED"].copy()
refunds["base_order_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)
refunds_agg = (
    refunds.groupby("base_order_id")["gmv"].sum().abs().reset_index()
    .rename(columns={"base_order_id": "order_id", "gmv": "refund_amount"})
)

delivered = delivered.merge(refunds_agg, on="order_id", how="left")
delivered["refund_amount"] = delivered["refund_amount"].fillna(0.0)
delivered["net_gmv"] = delivered["gmv"] - delivered["refund_amount"]

# 7. Feature columns for SQL & Dashboard
delivered["date_ist"] = delivered["created_at_ist"].dt.date.astype(str)
delivered["hour_ist"] = delivered["created_at_ist"].dt.hour
delivered["is_night"] = delivered["hour_ist"].between(0, 3).astype(int)
delivered["since_launch"] = (
    delivered["created_at_ist"] >= pd.Timestamp("2026-09-28 00:00:00", tz="Asia/Kolkata")
).astype(int)
delivered["week_num"] = (
    (delivered["created_at_ist"] - pd.Timestamp("2026-08-03 00:00:00", tz="Asia/Kolkata")).dt.days // 7
) + 1
delivered["on_time"] = (delivered["delivered_minutes"] <= delivered["promised_minutes"]).astype(int)

# Add costs & experiment group
delivered = delivered.merge(rider_cost, left_on="hour_ist", right_on="hour", how="left")
delivered = delivered.merge(exp[["customer_id", "experiment_group"]], on="customer_id", how="left")
delivered["net_rev"] = cost_sheet["gross_margin_on_goods"] * (delivered["gmv"] - delivered["discount"]) + delivered["delivery_fee"]
delivered["cm_before_store"] = delivered["net_rev"] - delivered["rider_cost_per_order"] - cost_sheet["packaging_cost_per_order"]

# Save CSV (for Streamlit Cloud) & SQLite (for queries.sql)
delivered["created_at_ist"] = delivered["created_at_ist"].astype(str)
delivered.to_csv("data/orders_clean.csv", index=False)

conn = sqlite3.connect("zippto.db")
delivered.to_sql("orders_clean", conn, if_exists="replace", index=False)
stores.to_sql("stores", conn, if_exists="replace", index=False)
exp.to_sql("experiment_assignment", conn, if_exists="replace", index=False)
conn.close()

print(f"Done! Cleaned delivered orders: {len(delivered):,}")