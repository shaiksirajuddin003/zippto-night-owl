-- Zippto Night Owl: SQL Queries for the 12 Business Questions
-- Database: zippto.db (built by clean_and_load.py)
-- Tables: orders_clean, stores, experiment_assignment

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT COUNT(*) AS delivered_orders_all_16_weeks
FROM orders_clean;

-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked.
SELECT
    city,
    ROUND(SUM(net_gmv), 2) AS net_gmv_inr
FROM orders_clean
WHERE since_launch = 1
GROUP BY city
ORDER BY net_gmv_inr DESC;

-- Q3: Share of orders since launch that are night orders (%).
SELECT
    SUM(is_night) AS night_orders,
    COUNT(*) AS total_orders,
    ROUND(100.0 * AVG(is_night), 2) AS night_share_pct
FROM orders_clean
WHERE since_launch = 1;

-- Q4: Average order value (GMV) of night and day orders since launch.
SELECT
    CASE WHEN is_night = 1 THEN 'Night (00-03 IST)' ELSE 'Day (04-23 IST)' END AS period,
    ROUND(AVG(gmv), 2) AS avg_gmv_inr
FROM orders_clean
WHERE since_launch = 1
GROUP BY is_night;

-- Q5: On-time % (delivered within promised minutes) for night and day orders since launch.
SELECT
    CASE WHEN is_night = 1 THEN 'Night (00-03 IST)' ELSE 'Day (04-23 IST)' END AS period,
    ROUND(100.0 * AVG(on_time), 2) AS on_time_pct
FROM orders_clean
WHERE since_launch = 1
GROUP BY is_night;

-- Q6: Contribution margin per order for night and day orders since launch
-- (includes fixed night store cost: ₹2,300/night across all 16 night-enabled stores × 56 nights).
WITH store_cost AS (
    SELECT
        (SELECT COUNT(*) FROM stores WHERE night_enabled = 1)
        * (SELECT COUNT(DISTINCT date_ist) FROM orders_clean WHERE since_launch = 1)
        * 2300.0 AS total_night_store_cost
)
SELECT
    CASE WHEN is_night = 1 THEN 'Night (00-03 IST)' ELSE 'Day (04-23 IST)' END AS period,
    COUNT(*) AS orders,
    ROUND(
        (SUM(cm_before_store) - CASE WHEN is_night = 1 THEN (SELECT total_night_store_cost FROM store_cost) ELSE 0 END)
        / COUNT(*),
        2
    ) AS cm_per_order_inr
FROM orders_clean
WHERE since_launch = 1
GROUP BY is_night;

-- Q7: Which city has the most negative contribution margin per night order?
WITH night_store_counts AS (
    SELECT city, COUNT(*) AS night_stores
    FROM stores
    WHERE night_enabled = 1
    GROUP BY city
),
nights AS (
    SELECT COUNT(DISTINCT date_ist) AS n_nights
    FROM orders_clean
    WHERE since_launch = 1
)
SELECT
    o.city,
    COUNT(*) AS night_orders,
    ROUND(SUM(o.cm_before_store) - (nsc.night_stores * n.n_nights * 2300.0), 2) AS total_night_cm,
    ROUND((SUM(o.cm_before_store) - (nsc.night_stores * n.n_nights * 2300.0)) / COUNT(*), 2) AS cm_per_night_order_inr
FROM orders_clean o
JOIN night_store_counts nsc ON o.city = nsc.city
CROSS JOIN nights n
WHERE o.since_launch = 1 AND o.is_night = 1
GROUP BY o.city, nsc.night_stores, n.n_nights
ORDER BY cm_per_night_order_inr ASC;

-- Q8: Night repeat rate (% of customers with >=1 night order who placed >=2 since launch).
WITH cust_counts AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders_clean
    WHERE since_launch = 1 AND is_night = 1
    GROUP BY customer_id
)
SELECT
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
    COUNT(*) AS total_night_customers,
    ROUND(100.0 * AVG(CASE WHEN night_orders >= 2 THEN 1.0 ELSE 0.0 END), 2) AS repeat_rate_pct
FROM cust_counts;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
SELECT
    CASE WHEN is_night = 1 THEN 'Night (00-03 IST)' ELSE 'Day (04-23 IST)' END AS period,
    ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct
FROM orders_clean
WHERE since_launch = 1
GROUP BY is_night;

-- Q10 & Q11 (computed during raw-data ingestion in clean_and_load.py):
-- Q10: Duplicate order rows removed = 3,702
-- Q11: Raw rows stamped in UTC (created_at ending in 'Z' / legacy_pos) = 102,224

-- Q12: Experiment — night orders per assigned user in free_delivery vs control & % lift.
WITH user_night_orders AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders_clean
    WHERE since_launch = 1 AND is_night = 1
    GROUP BY customer_id
),
assigned AS (
    SELECT
        e.experiment_group,
        COALESCE(u.night_orders, 0) AS night_orders
    FROM experiment_assignment e
    LEFT JOIN user_night_orders u ON e.customer_id = u.customer_id
)
SELECT
    experiment_group,
    COUNT(*) AS assigned_users,
    SUM(night_orders) AS total_night_orders,
    ROUND(AVG(night_orders), 4) AS night_orders_per_user
FROM assigned
GROUP BY experiment_group;