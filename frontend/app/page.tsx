
"use client";

import { useState } from "react";
import ModelPanel from "./model-panel";

const API_URL =
  `${process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000"}/api/orders/summary`;

interface OrderSummary {
  total_orders: number;
  total_revenue: number;
  currency: string;
  source: string;
}

function MetricCard({
  label,
  value,
}: {
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-xl border border-slate-700 bg-slate-800 p-6">
      <p className="text-sm text-slate-400">
        {label}
      </p>

      <p className="mt-3 text-3xl font-bold text-white">
        {value}
      </p>
    </div>
  );
}

export default function Home() {
  const [summary, setSummary] =
    useState<OrderSummary | null>(null);

  const [loading, setLoading] = useState(false);

  const [error, setError] = useState<string | null>(null);

  async function refreshOrders() {
    setLoading(true);
    setError(null);

    try {
      const response = await fetch(API_URL, { signal: AbortSignal.timeout(10000), cache: "no-store" });

      if (!response.ok) {
        throw new Error(
          `HTTP error: ${response.status}`
        );
      }

      const data: unknown = await response.json();
      if (!data || typeof data !== "object" ||
          !("total_orders" in data) || typeof data.total_orders !== "number" || !Number.isInteger(data.total_orders) || data.total_orders < 0 ||
          !("total_revenue" in data) || typeof data.total_revenue !== "number" || !Number.isFinite(data.total_revenue) || data.total_revenue < 0 ||
          !("currency" in data) || data.currency !== "USD" ||
          !("source" in data) || data.source !== "mock") {
        throw new Error("Invalid order summary response");
      }

      setSummary(data as OrderSummary);

    } catch (err) {
      setError("Unable to retrieve data from backend.");

      console.error("API request failed:", err);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="min-h-screen bg-slate-950 p-8 text-white">
      <div className="mx-auto max-w-5xl">

        <h1 className="text-3xl font-bold text-blue-400">
          Aegis AI Dashboard
        </h1>

        <p className="mt-2 text-slate-400">
          Enterprise Data & AI Platform · Phase 1 local foundation
        </p>

        <h2 className="mb-4 mt-10 text-xl font-semibold">
          Order Summary
        </h2>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">

          <MetricCard
            label="Total Orders"
            value={
              summary
                ? summary.total_orders.toString()
                : "—"
            }
          />

          <MetricCard
            label="Total Revenue"
            value={
              summary
                ? new Intl.NumberFormat("en-US", {
                    style: "currency",
                    currency: summary.currency,
                  }).format(summary.total_revenue)
                : "—"
            }
          />

        </div>

        <p className="mt-5 text-sm text-slate-400">
          Data Source: {summary?.source ?? "Not loaded"} · Demonstration metrics, not live business data
        </p>

        <p role="status" className="mt-3 text-sm">

          {loading
            ? "Retrieving order summary..."
            : error
              ? summary
                ? "Refresh failed. Showing last successful values."
                : error
              : summary
                ? "Data loaded successfully"
                : "Ready to retrieve data"}

        </p>

        <button
          onClick={refreshOrders}
          disabled={loading}
          className="mt-5 rounded-lg bg-blue-600 px-5 py-3 font-medium hover:bg-blue-700 disabled:opacity-50"
        >
          {loading ? "Loading..." : "Refresh Orders"}
        </button>

        <ModelPanel />
      </div>
    </main>
  );
}
