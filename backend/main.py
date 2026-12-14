
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Aegis AI API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8766","http://127.0.0.1:3000",],
    allow_methods=["GET"],
    allow_headers=[],
    allow_credentials=False,
)


@app.get("/api/orders/summary")
def get_orders_summary():
    return {
        "total_orders": 150,
        "total_revenue": 12500.50,
        "currency": "USD",
        "source": "mock",
    }
