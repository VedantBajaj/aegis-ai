-- A repeated global order reference does not uniquely identify a transaction row.
CREATE TABLE market.global_sales (
    line_no int PRIMARY KEY, order_group int NOT NULL, ordered_at timestamp, order_status text,
    category text, brand text, stock int, quantity int, amount_usd numeric, payment_status text,
    shipping_method text, delivery_status text, campaign_source text, ticket_flag boolean
);
CREATE TABLE market.purchases (
    line_no int PRIMARY KEY, buyer_key int, purchased_on date, category text, amount_usd numeric,
    subscription text, shipping text, promotion text, churn text
);
CREATE TABLE market.indo_orders (
    order_key int PRIMARY KEY, buyer_key int, ordered_on date, amount numeric, status text, item_rows int
);
CREATE TABLE market.indo_items (
    line_no int PRIMARY KEY, order_key int NOT NULL REFERENCES market.indo_orders,
    category text NOT NULL, quantity int, subtotal numeric
);
CREATE TABLE market.practice (
    line_no int PRIMARY KEY, buyer_key int, category text, amount numeric, time_ms bigint,
    known_user boolean, known_product boolean, synthetic boolean NOT NULL DEFAULT true CHECK(synthetic)
);

-- De-identified rollups. No cross-dataset customer key or invented grocery revenue.
CREATE TABLE grocery.products (
    product_key int PRIMARY KEY, product_name text NOT NULL, aisle text NOT NULL, department text NOT NULL,
    item_rows int NOT NULL, reorders int NOT NULL, training_rows int NOT NULL,
    CHECK (reorders BETWEEN 0 AND item_rows AND training_rows BETWEEN 0 AND item_rows)
);
CREATE TABLE grocery.order_groups (
    eval_set text, weekday_no int, hour_no int, sequence_no int, source_rows int NOT NULL,
    PRIMARY KEY(eval_set,weekday_no,hour_no,sequence_no)
);
CREATE TABLE claims.monthly (
    kind text, period text, source_rows int NOT NULL, amount numeric, missing_amount int,
    synthetic boolean NOT NULL DEFAULT true CHECK(synthetic), PRIMARY KEY(kind,period)
);
CREATE TABLE mobility.trips (
    pickup_day date, pickup_hour int, pickup_zone int, payment_type int, source_rows int NOT NULL,
    miles numeric, amount_usd numeric, UNIQUE NULLS NOT DISTINCT(pickup_day,pickup_hour,pickup_zone,payment_type)
);
