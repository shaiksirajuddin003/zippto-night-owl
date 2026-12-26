import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(
    page_title="Zippto Night Owl | Unit Economics",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Subtle styling so the app reads like an internal analytics memo
st.markdown(
    """
    <style>
    .block-container { padding-top: 1.8rem; padding-bottom: 2rem; }
    [data-testid="stMetricValue"] { font-size: 1.55rem; font-weight: 600; }
    [data-testid="stMetricLabel"] { font-size: 0.85rem; color: #94a3b8; }
    .verdict-box {
        background: rgba(239, 68, 68, 0.08);
        border-left: 4px solid #ef4444;
        padding: 0.85rem 1.1rem;
        border-radius: 4px;
        margin-bottom: 1.2rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data
def load_data():
    df = pd.read_csv("data/orders_clean.csv")
    df = df[df["since_launch"] == 1].copy()
    df["Time Band"] = df["is_night"].map({1: "Night (00–03 IST)", 0: "Day (04–23 IST)"})
    df["Experiment"] = df["experiment_group"].map(
        {"free_delivery": "Free Delivery", "control": "Control"}
    )
    return df


df = load_data()

# Sidebar
st.sidebar.markdown("### Filters")
all_cities = sorted(df["city"].unique())
all_weeks = sorted(df["week_num"].unique())

cities = st.sidebar.multiselect("City", all_cities, default=all_cities)
weeks = st.sidebar.multiselect("Launch Week", all_weeks, default=all_weeks)
exp_choice = st.sidebar.multiselect(
    "Experiment Group",
    ["Free Delivery", "Control"],
    default=["Free Delivery", "Control"],
)
band_choice = st.sidebar.radio(
    "Time Window", ["All Orders", "Night (00–03 IST)", "Day (04–23 IST)"]
)

dff = df[
    df["city"].isin(cities)
    & df["week_num"].isin(weeks)
    & df["Experiment"].isin(exp_choice)
].copy()

if band_choice != "All Orders":
    dff = dff[dff["Time Band"] == band_choice]

# Header & decision context
st.title("Zippto Night Owl — Profitability Review")
st.caption(
    "Post-launch analysis (28 Sep – 22 Nov 2026) · 4 cities · Cleaned delivered orders · Costs per cost_sheet.json"
)

st.markdown(
    """
    <div class="verdict-box">
        <strong>Headline Finding:</strong> Night orders lose <strong>₹21.52/order</strong> overall
        (vs. <strong>₹97.17/order</strong> day) because of ₹58 rider payouts, lower AOV, and ₹2.06M in fixed
        night-store costs. Hyderabad (<strong>-₹52.14</strong>) and Gurugram (<strong>-₹50.65</strong>) drive ~84% of the loss.
        Free delivery's +14.85% lift decayed from +36.6% (Wk 9) to 0.0% (Wk 16).
    </div>
    """,
    unsafe_allow_html=True,
)

# Helper for exact fixed night store cost allocation (₹2,300/store/night, 4 night stores/city)
n_nights = dff["date_ist"].nunique() if len(dff) else 0
include_store_cost = band_choice != "Day (04–23 IST)" and (dff["is_night"] == 1).any()
store_cost_total = len(cities) * 4 * n_nights * 2300.0 if include_store_cost else 0.0
cm_total = dff["cm_before_store"].sum() - store_cost_total
cm_per_order = cm_total / len(dff) if len(dff) else 0.0
repeat_rate = (dff.groupby("customer_id").size() >= 2).mean() * 100 if len(dff) else 0.0

# KPI Row
k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Delivered Orders", f"{len(dff):,}")
k2.metric("Net GMV", f"₹{dff['net_gmv'].sum() / 1e6:.2f}M")
k3.metric("Avg Order Value", f"₹{dff['gmv'].mean():.2f}" if len(dff) else "₹0.00")
k4.metric("Contribution Margin", f"₹{cm_per_order:.2f} / ord")
k5.metric("On-Time Rate", f"{dff['on_time'].mean() * 100:.2f}%" if len(dff) else "0.00%")
k6.metric("Repeat Customers", f"{repeat_rate:.1f}%")

st.divider()

tab1, tab2, tab3 = st.tabs(
    ["City & Unit Economics", "Free-Delivery Experiment", "Data Explorer"]
)

with tab1:
    col1, col2 = st.columns(2)
    with col1:
        city_band = (
            dff.groupby(["city", "Time Band"])
            .agg(Orders=("order_id", "count"))
            .reset_index()
        )
        fig1 = px.bar(
            city_band,
            x="city",
            y="Orders",
            color="Time Band",
            barmode="group",
            color_discrete_map={
                "Day (04–23 IST)": "#334155",
                "Night (00–03 IST)": "#0ea5e9",
            },
            title="Order Volume by City",
        )
        fig1.update_layout(xaxis_title="", legend_title="", margin=dict(t=40, b=20))
        st.plotly_chart(fig1, use_container_width=True)

    with col2:
        night_only = dff[dff["is_night"] == 1]
        if len(night_only) > 0:
            city_cm = (
                night_only.groupby("city")
                .agg(orders=("order_id", "count"), cm_pre=("cm_before_store", "sum"))
                .reset_index()
            )
            city_cm["store_cost"] = 4 * n_nights * 2300.0
            city_cm["cm_per_order"] = (
                city_cm["cm_pre"] - city_cm["store_cost"]
            ) / city_cm["orders"]
            city_cm = city_cm.sort_values("cm_per_order")
            city_cm["Status"] = city_cm["cm_per_order"].apply(
                lambda x: "Loss" if x < 0 else "Profit"
            )
            fig2 = px.bar(
                city_cm,
                x="cm_per_order",
                y="city",
                orientation="h",
                color="Status",
                color_discrete_map={"Loss": "#ef4444", "Profit": "#10b981"},
                text_auto=".2f",
                title="Night Contribution Margin / Order (₹, incl. store cost)",
            )
            fig2.update_layout(
                xaxis_title="₹ per night order",
                yaxis_title="",
                showlegend=False,
                margin=dict(t=40, b=20),
            )
            st.plotly_chart(fig2, use_container_width=True)
        else:
            st.info("Select 'All Orders' or 'Night (00–03 IST)' to view night margin by city.")

with tab2:
    night_exp = dff[dff["is_night"] == 1]
    if len(night_exp) > 0:
        wk = (
            night_exp.groupby(["week_num", "Experiment"])
            .size()
            .reset_index(name="Night Orders")
        )
        fig3 = px.line(
            wk,
            x="week_num",
            y="Night Orders",
            color="Experiment",
            markers=True,
            color_discrete_map={"Free Delivery": "#0ea5e9", "Control": "#94a3b8"},
            title="Weekly Night Orders: Free Delivery vs. Control (Novelty Decay)",
        )
        fig3.update_layout(
            xaxis_title="Launch Week (9 = Sep 28)",
            legend_title="",
            margin=dict(t=40, b=20),
        )
        st.plotly_chart(fig3, use_container_width=True)
        st.caption(
            "Overall lift across 42,000 assigned users is +14.85% (p < 0.001), "
            "but weekly lift decays from +36.6% in Week 9 down to -0.03% in Week 16."
        )
    else:
        st.info("Switch Time Window away from Day-only to inspect the night experiment.")

with tab3:
    st.markdown("#### Sample of Filtered Orders (Drill-Down)")
    cols_to_show = [
        "order_id",
        "date_ist",
        "city",
        "Time Band",
        "Experiment",
        "gmv",
        "discount",
        "delivery_fee",
        "refund_amount",
        "on_time",
        "cm_before_store",
    ]
    st.dataframe(dff[cols_to_show].head(250), use_container_width=True, hide_index=True)

    st.markdown("#### Data Cleaning Summary")
    st.markdown(
        "- **Raw rows:** 340,249 → **Clean delivered orders (16 wks):** 316,981 (since launch: 173,726)\n"
        "- **Duplicates removed:** 3,702 (`app` prioritized over `legacy_pos`)\n"
        "- **UTC timestamps converted to IST:** 102,224\n"
        "- **Refund rows linked:** 10,005 (`-R` suffix stripped before joining)"
    )