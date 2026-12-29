-- Source keys remain distinct. Monetary columns deliberately keep the source units.
CREATE TABLE ingest.batches (
    batch_id text PRIMARY KEY, revision text NOT NULL, run_id text NOT NULL,
    row_counts jsonb NOT NULL, committed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE ingest.files (
    batch_id text REFERENCES ingest.batches, object_key text NOT NULL, sha256 text NOT NULL,
    origin text NOT NULL, rights text NOT NULL, PRIMARY KEY(batch_id, object_key)
);

CREATE TABLE crm.web_customers (customer_id text PRIMARY KEY);
CREATE TABLE catalog.web_products (stock_code text PRIMARY KEY);
CREATE TABLE ecommerce.invoices (
    invoice text PRIMARY KEY, customer_id text REFERENCES crm.web_customers,
    cancelled boolean NOT NULL
);
CREATE TABLE ecommerce.lines (
    source_row integer PRIMARY KEY, invoice text NOT NULL REFERENCES ecommerce.invoices,
    stock_code text NOT NULL REFERENCES catalog.web_products, description text,
    quantity integer NOT NULL, invoiced_at timestamp NOT NULL, price_gbp numeric NOT NULL,
    country text NOT NULL
);
CREATE INDEX web_invoice ON ecommerce.lines(invoice);
CREATE TABLE retail.outlets (outlet text PRIMARY KEY);
CREATE TABLE catalog.pos_products (
    product_id integer PRIMARY KEY, product_name text NOT NULL, variant text,
    category text NOT NULL, listed_price numeric NOT NULL, description text
);
CREATE TABLE retail.receipts (
    receipt text PRIMARY KEY, outlet text NOT NULL REFERENCES retail.outlets,
    sold_at timestamp NOT NULL, net numeric NOT NULL, tax numeric NOT NULL,
    total numeric NOT NULL, payment_method text NOT NULL, loyalty boolean NOT NULL
);
CREATE TABLE retail.items (
    receipt text REFERENCES retail.receipts, position integer, product_id integer NOT NULL REFERENCES catalog.pos_products,
    PRIMARY KEY(receipt,position)
);
CREATE TABLE wholesale.clients (
    source_row integer PRIMARY KEY, channel integer NOT NULL CHECK(channel IN (1,2)),
    region integer NOT NULL CHECK(region IN (1,2,3)), fresh integer NOT NULL,
    milk integer NOT NULL, grocery integer NOT NULL, frozen integer NOT NULL,
    detergents_paper integer NOT NULL, delicatessen integer NOT NULL
);

-- User-authorized local projection. These IDs exist only within this snapshot.
CREATE TABLE crm.india_customers (customer_key integer PRIMARY KEY, tier text NOT NULL);
CREATE TABLE catalog.india_brands (brand text PRIMARY KEY);
CREATE TABLE catalog.india_products (
    product_key integer PRIMARY KEY, category text NOT NULL, brand text NOT NULL REFERENCES catalog.india_brands,
    selling_price numeric NOT NULL, stock_quantity integer NOT NULL
);
CREATE TABLE ecommerce.india_sales (
    order_key integer PRIMARY KEY, customer_key integer NOT NULL REFERENCES crm.india_customers,
    product_key integer NOT NULL REFERENCES catalog.india_products, ordered_on date NOT NULL,
    delivery_date date NOT NULL, quantity integer NOT NULL CHECK(quantity>0),
    unit_price numeric NOT NULL, total_amount numeric NOT NULL, payment_mode text NOT NULL,
    order_status text NOT NULL
);

-- All rows below describe a fictional scenario. No identity or payment is inferred.
CREATE TABLE demo.accounts (
    account_id text PRIMARY KEY, web_customer text NOT NULL REFERENCES crm.web_customers,
    pos_receipt text NOT NULL REFERENCES retail.receipts, client_row integer NOT NULL REFERENCES wholesale.clients,
    india_order integer REFERENCES ecommerce.india_sales,
    synthetic boolean NOT NULL DEFAULT true CHECK(synthetic)
);
CREATE TABLE services.offerings (
    offering text PRIMARY KEY, fee_usd numeric(10,2) NOT NULL CHECK(fee_usd>=0),
    synthetic boolean NOT NULL DEFAULT true CHECK(synthetic)
);
CREATE TABLE services.bookings (
    booking_id text PRIMARY KEY, account_id text NOT NULL REFERENCES demo.accounts,
    offering text NOT NULL REFERENCES services.offerings, service_day date NOT NULL,
    synthetic boolean NOT NULL DEFAULT true CHECK(synthetic)
);
CREATE TABLE support.tickets (
    ticket_id text PRIMARY KEY, booking_id text NOT NULL REFERENCES services.bookings,
    issue text NOT NULL, opened_at timestamptz NOT NULL, resolved_at timestamptz,
    synthetic boolean NOT NULL DEFAULT true CHECK(synthetic),
    CHECK(resolved_at IS NULL OR resolved_at >= opened_at)
);
CREATE TABLE demo.orders (
    order_id text PRIMARY KEY, account_id text NOT NULL REFERENCES demo.accounts,
    synthetic boolean NOT NULL DEFAULT true CHECK(synthetic)
);
CREATE TABLE finance.refunds (
    refund_id text PRIMARY KEY, order_id text NOT NULL REFERENCES demo.orders,
    amount_usd numeric(10,2) NOT NULL CHECK(amount_usd>0),
    state text NOT NULL CHECK(state IN ('completed','pending')), completed_at timestamptz,
    synthetic boolean NOT NULL DEFAULT true CHECK(synthetic),
    CHECK((state='completed')=(completed_at IS NOT NULL))
);
