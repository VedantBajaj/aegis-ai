"""Dataset boundaries, fixed trusted file names and destination tables for both run modes."""

# Each name defines a pair of DAGs. Parent tables precede dependent tables.
DATASETS = {
    "online": ("crm.web_customers", "catalog.web_products", "ecommerce.invoices", "ecommerce.lines"),
    "pos": ("catalog.pos_products", "retail.outlets", "retail.receipts", "retail.items"),
    "wholesale": ("wholesale.clients",),
    "india_customers": ("crm.india_customers", "privacy.india_masks"),
    "india_products": ("catalog.india_brands", "catalog.india_products"),
    "india_sales": ("ecommerce.india_sales",),
    "global_sales": ("market.global_sales",),
    "purchases": ("market.purchases",),
    "indo": ("market.indo_orders", "market.indo_items"),
    "practice": ("market.practice",),
    "grocery": ("grocery.products", "grocery.order_groups"),
    "claims": ("claims.monthly",),
    "mobility": ("mobility.trips",),
    "demo": ("demo.accounts", "services.offerings", "demo.orders", "finance.refunds",
             "services.bookings", "support.tickets"),
}

PUBLIC = {"online", "pos", "wholesale"}
INDIA = {"india_customers", "india_products", "india_sales"}
LOCAL = set(DATASETS) - PUBLIC - INDIA - {"demo"}
ORIGINS = {
    "india_customers":"indian_ecom/customers.csv",
    "india_products":"indian_ecom/products.csv",
    "india_sales":"indian_ecom/sales.csv + remapped customer and product keys",
    "global_sales":"global_ecom/ecommerce_dataset_+1m.csv",
    "purchases":"cust.zip/EcommData_CSV.csv",
    "indo":"indo.zip (orders, detil_order, produk, pelanggan)",
    "practice":"synthetic (products, transactions, users)",
    "grocery":"instacart/archive (orders, prior, train, aisles, departments, products)",
    "claims":"CMS SynPUF sample 1 and synthetic daily claims",
    "mobility":"yellow_tripdata_2026-05.parquet",
}

# Inputs for grouped sources can only target these tables, never arbitrary database names.
FILES = {
    "india_customers": ("india/customers.csv", "india_masks/masks.csv"),
    "india_products": ("india/products.csv",),
    "india_sales": ("india/sales.csv",),
    **{name: tuple(table.replace(".", "/") + ".csv" for table in DATASETS[name]) for name in LOCAL},
}

# Only explicitly enabled local projections may enter the workflow.
def available(name):
    import os
    if name in INDIA:
        return os.getenv("AEGIS_INCLUDE_INDIA") == "1"
    if name in LOCAL:
        return os.getenv("AEGIS_LOCAL_FEEDS") == "1"
    return True
