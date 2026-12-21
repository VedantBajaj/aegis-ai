"use client";

import { useCallback, useState } from "react";
import ModelPanel from "./model-panel";
import { Brand, Icon, type IconName } from "./ui";
import {
  API_BASE,
  errorMessage,
  parseSummary,
  type Activity,
  type ActivityInput,
  type Connection,
  type OrderSummary,
} from "./lib/api";

// Use the same USD formatting for API revenue and the average calculated here.
const money = (amount: number) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 }).format(
    amount,
  );

// Render one reusable metric card. Home supplies the value and freshness note
// so the three cards always describe the same refresh attempt.
function Metric({
  label,
  value,
  note,
  icon,
  tone,
  loading,
}: {
  label: string;
  value: string;
  note: string;
  icon: IconName;
  tone: string;
  loading: boolean;
}) {
  return (
    <article className={`metric-card ${tone}`} aria-busy={loading}>
      <div className="metric-top">
        <span>{label}</span>
        <span className="metric-icon">
          <Icon name={icon} />
        </span>
      </div>
      <strong className={loading ? "metric-value pending" : "metric-value"}>{value}</strong>
      <div className="metric-bottom">
        <span className="mini-dot" />
        {note}
      </div>
    </article>
  );
}

// This is the active dashboard at /. React keeps these values in browser
// memory so refreshing the tab starts a new session without stored history.
export default function Home() {
  const [summary, setSummary] = useState<OrderSummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [updated, setUpdated] = useState("");
  const [activities, setActivities] = useState<Activity[]>([]);
  const [connection, setConnection] = useState<Connection>({
    state: "unknown",
    message: "Check your connection to see model availability.",
  });

  // Combine order and chat events into one newest-first list. Use the previous
  // state so two closely timed updates cannot overwrite each other.
  const addActivity = useCallback((entry: ActivityInput) => {
    const activity = {
      ...entry,
      id: crypto.randomUUID(),
      time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    };
    setActivities((previous) => [activity, ...previous].slice(0, 8));
  }, []);

  // Request a fresh sample on click. Replace the displayed values only after
  // validation. A failed refresh keeps the prior snapshot marked as stale.
  async function refreshOrders() {
    setLoading(true);
    try {
      const response = await fetch(`${API_BASE}/api/orders/summary`, {
        signal: AbortSignal.timeout(10000),
        cache: "no-store",
      });
      if (!response.ok)
        throw new Error(`Orders could not be loaded (HTTP ${response.status}). Please retry.`);
      const data = parseSummary(await response.json());
      setSummary(data);
      setError("");
      setUpdated(new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }));
      addActivity({
        title: "Order summary refreshed",
        detail: `${data.total_orders.toLocaleString()} mock orders loaded successfully.`,
        kind: "success",
      });
    } catch (cause) {
      const message = errorMessage(cause);
      setError(message);
      addActivity({ title: "Order refresh failed", detail: message, kind: "error" });
    } finally {
      setLoading(false);
    }
  }

  const stateLabel = {
    unknown: "Not checked",
    checking: "Checking",
    ready: "Model available",
    offline: "Needs attention",
  }[connection.state];
  const metricNote =
    error && summary
      ? "Last successful values / stale"
      : summary
        ? "Mock commerce dataset"
        : "Refresh to load mock data";
  // Zero orders have no average. Show a placeholder instead of dividing by zero.
  const average =
    summary && summary.total_orders > 0 ? money(summary.total_revenue / summary.total_orders) : "--";

  return (
    <div className="workspace">
      <a className="skip-link" href="#main-content">
        Skip to workspace
      </a>
      <aside className="sidebar" aria-label="Workspace navigation">
        <a href="#overview" className="brand">
          <Brand />
          <span>
            AEGIS<span className="brand-ai">AI</span>
            <small>INTELLIGENCE WORKSPACE</small>
          </span>
        </a>
        <div className="workspace-selector">
          <span className="workspace-symbol">A</span>
          <span>
            Commerce workspace<small>Local environment</small>
          </span>
          <span className="tiny-tag">01</span>
        </div>
        <p className="nav-label">WORKSPACE</p>
        <nav className="navigation">
          <a href="#overview" className="nav-link primary-nav">
            <Icon name="grid" />
            Overview
            <span className="nav-dot" />
          </a>
          <a href="#assistant" className="nav-link">
            <Icon name="spark" />
            AI playground<span className="nav-label-pill">LOCAL</span>
          </a>
          <a href="#activity" className="nav-link">
            <Icon name="pulse" />
            Session activity
          </a>
        </nav>
        <div className="sidebar-bottom">
          <div className="foundation-card">
            <span className="foundation-icon">
              <Icon name="shield" />
            </span>
            <p>A thoughtful foundation.</p>
            <span>Local AI, clear boundaries, and a workspace built to grow.</span>
            <div className="phase-label">
              PHASE 01 <span>FOUNDATIONS</span>
            </div>
          </div>
          <a href={`${API_BASE}/docs`} target="_blank" rel="noreferrer" className="docs-link">
            API documentation
            <Icon name="external" size={15} />
          </a>
          <div className="profile">
            <span className="avatar">VB</span>
            <span>
              Vedant Bajaj<small>Personal workspace</small>
            </span>
            <span className="profile-dot" title="Local workspace" />
          </div>
        </div>
      </aside>

      <div className="workspace-body">
        <header className="topbar">
          <div className="breadcrumb">
            Workspace <span>/</span> <strong>Overview</strong>
          </div>
          <div className="topbar-actions">
            <span className="local-label">
              <Icon name="shield" size={15} />
              Local-first
            </span>
            <span className="topbar-avatar">VB</span>
          </div>
        </header>
        <main id="main-content" className="main-content">
          <section id="overview" className="overview-section" aria-labelledby="overview-title">
            <div className="page-heading">
              <div>
                <div className="eyebrow">
                  <span />
                  YOUR COMMERCE WORKSPACE
                </div>
                <h1 id="overview-title">A clearer view. A smarter next step.</h1>
                <p>Explore your data and connect with your local AI, all in one place.</p>
              </div>
              <button className="button button-white" onClick={refreshOrders} disabled={loading}>
                <Icon name="refresh" size={17} className={loading ? "spin" : ""} />
                {loading ? "Refreshing..." : "Refresh data"}
              </button>
            </div>

            <div className="hero">
              <div className="hero-copy">
                <span className="hero-badge">
                  <span />
                  BUILT FOR WHAT COMES NEXT
                </span>
                <h2>
                  Your intelligence.
                  <br />
                  <span>Your workspace.</span>
                </h2>
                <p>
                  A focused space for commerce insights and local AI. Start with your data, then explore a
                  question.
                </p>
                <a className="button button-hero" href="#assistant">
                  Open AI playground
                  <Icon name="arrow" size={18} />
                </a>
                <span className="hero-footnote">Phase 1 &middot; Mock data + local model connection</span>
              </div>
              <div className="hero-art" aria-hidden="true">
                <div className="orbit orbit-one" />
                <div className="orbit orbit-two" />
                <div className="orbit orbit-three" />
                <div className="orb-core">
                  <Brand />
                </div>
                <div className="float-card float-data">
                  <span className="float-icon cyan">
                    <Icon name="orders" />
                  </span>
                  <span>
                    Commerce data<small>Structured. Understandable.</small>
                  </span>
                  <span className="float-pip" />
                </div>
                <div className="float-card float-ai">
                  <span className="float-icon violet">
                    <Icon name="spark" />
                  </span>
                  <span>
                    Local intelligence<small>Powered by your model</small>
                  </span>
                </div>
                <span className="art-dot dot-one" />
                <span className="art-dot dot-two" />
                <span className="art-cross">+</span>
              </div>
            </div>

            <div className="section-heading">
              <div>
                <h2>Commerce at a glance</h2>
                <p>A snapshot of the sample orders available through your API.</p>
              </div>
              <span className="badge amber">
                <span className="status-dot" />
                Demo data
              </span>
            </div>
            <div className="metrics-grid">
              <Metric
                label="Total revenue"
                value={summary ? money(summary.total_revenue) : "--"}
                note={metricNote}
                icon="revenue"
                tone="violet"
                loading={loading}
              />
              <Metric
                label="Total orders"
                value={summary ? summary.total_orders.toLocaleString() : "--"}
                note={metricNote}
                icon="orders"
                tone="teal"
                loading={loading}
              />
              <Metric
                label="Average order value"
                value={average}
                note={
                  error && summary
                    ? "Last successful values / stale"
                    : summary?.total_orders === 0
                      ? "No orders to calculate an average"
                      : "Revenue divided by order count"
                }
                icon="average"
                tone="coral"
                loading={loading}
              />
            </div>
            <div className={`data-caption ${error ? "has-error" : ""}`} role="status">
              <Icon name={error ? "alert" : "clock"} size={14} />
              <span>
                {loading
                  ? error && summary
                    ? "Retrying. Displaying stale values."
                    : "Retrieving the latest sample values..."
                  : error
                    ? `${summary ? "Refresh failed. Displaying stale values. " : ""}${error}`
                    : updated
                      ? `Last retrieved at ${updated}. These are sample figures, not live business results.`
                      : "No data loaded yet. Select Refresh data to get started."}
              </span>
            </div>
          </section>

          <div className="work-grid">
            <ModelPanel connection={connection} onConnectionChange={setConnection} onActivity={addActivity} />
            <aside className="right-column">
              <section className="panel connection-panel" aria-labelledby="connection-title">
                <div className="panel-title">
                  <span className="section-icon teal">
                    <Icon name="pulse" />
                  </span>
                  <h2 id="connection-title">Workspace status</h2>
                </div>
                <div className="connection-row">
                  <span>AI connection</span>
                  <span
                    className={`badge ${connection.state === "ready" ? "green" : connection.state === "offline" ? "amber" : "neutral"}`}
                  >
                    <span className="status-dot" />
                    {stateLabel}
                  </span>
                </div>
                <div className="connection-row">
                  <span>Data source</span>
                  <strong>Sample orders</strong>
                </div>
                <div className="connection-row">
                  <span>Model</span>
                  <strong className="model-name">{connection.model || "Check connection"}</strong>
                </div>
                <p className="connection-help">{connection.message}</p>
                <div className="privacy-note">
                  <Icon name="shield" size={18} />
                  <p>
                    <strong>You stay in control.</strong>
                    <span>The model has no database access or tools that can change your system.</span>
                  </p>
                </div>
              </section>
              <section id="activity" className="panel activity-panel" aria-labelledby="activity-title">
                <div className="panel-title">
                  <span className="section-icon coral">
                    <Icon name="clock" />
                  </span>
                  <h2 id="activity-title">Session activity</h2>
                  <span className="count-badge">{activities.length}</span>
                </div>
                {activities.length === 0 ? (
                  <div className="activity-empty">
                    <span className="empty-activity-icon">
                      <Icon name="pulse" size={24} />
                    </span>
                    <h3>Your next action starts here.</h3>
                    <p>Data refreshes, connection checks, and AI requests will appear as you work.</p>
                  </div>
                ) : (
                  <ol className="activity-list">
                    {activities.map((activity) => (
                      <li key={activity.id}>
                        <span className={`activity-marker ${activity.kind}`}>
                          <Icon
                            name={
                              activity.kind === "error"
                                ? "alert"
                                : activity.kind === "success"
                                  ? "check"
                                  : "spark"
                            }
                            size={13}
                          />
                        </span>
                        <div>
                          <div className="activity-title">
                            <strong>{activity.title}</strong>
                            <time>{activity.time}</time>
                          </div>
                          <p>{activity.detail}</p>
                        </div>
                      </li>
                    ))}
                  </ol>
                )}
                <div className="panel-footnote">This session only &middot; Latest 8 events</div>
              </section>
            </aside>
          </div>
          <footer className="workspace-footer">
            <span>
              <Brand small />
              AEGIS AI <span className="footer-divider">/</span> Built with intent.
            </span>
            <span>Phase 01 &middot; Engineering foundations</span>
          </footer>
        </main>
      </div>
    </div>
  );
}
