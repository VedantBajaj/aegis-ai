"use client";

import { useEffect, useRef, useState } from "react";
import { Icon } from "./ui";
import {
  API_BASE,
  connectionFrom,
  errorMessage,
  parseReply,
  providerMessage,
  type ActivityInput,
  type Connection,
  type ModelReply,
} from "./lib/api";

type Exchange = ModelReply & { id: string; question: string };
const suggestions = [
  {
    icon: "orders" as const,
    title: "Understand a metric",
    text: "Explain average order value and why it matters in e-commerce.",
  },
  {
    icon: "spark" as const,
    title: "Explore an idea",
    text: "Suggest three ways an online store could improve customer experience.",
  },
  {
    icon: "shield" as const,
    title: "Think about quality",
    text: "What data quality checks should an e-commerce orders dataset have?",
  },
];

// Keep the draft and six visible exchanges in this panel. Share connection
// changes and activity with Home so the status cards reflect the same actions.
export default function ModelPanel({
  connection,
  onConnectionChange,
  onActivity,
}: {
  connection: Connection;
  onConnectionChange: (value: Connection) => void;
  onActivity: (value: ActivityInput) => void;
}) {
  const [question, setQuestion] = useState("");
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [pendingQuestion, setPendingQuestion] = useState("");
  const [copyStatus, setCopyStatus] = useState<{ id: string; message: string } | null>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const requestRunning = useRef(false);
  const checking = connection.state === "checking";

  const conversation = useRef<HTMLDivElement>(null);

  // Scroll inside the chat log after React renders the pending or final answer.
  // This keeps the latest exchange visible without scrolling the whole page.
  useEffect(() => {
    const log = conversation.current;
    if (log) log.scrollTop = log.scrollHeight;
  }, [busy, exchanges]);

  // Ask FastAPI whether the configured model is listed. Keep this separate
  // from generation so checking the connection never submits the draft.
  async function check() {
    if (checking || requestRunning.current) return;
    onConnectionChange({ state: "checking", message: "Checking the model connection..." });
    try {
      const response = await fetch(`${API_BASE}/ready`, {
        signal: AbortSignal.timeout(10000),
        cache: "no-store",
      });
      const next = connectionFrom(await response.json(), response.ok);
      onConnectionChange(next);
      onActivity({
        title: next.state === "ready" ? "Model connection checked" : "Model needs attention",
        detail: next.state === "ready" ? `${next.model} is available.` : next.message,
        kind: next.state === "ready" ? "success" : "error",
      });
    } catch (cause) {
      const message = errorMessage(cause);
      onConnectionChange({ state: "offline", message });
      onActivity({ title: "Connection check failed", detail: message, kind: "error" });
    }
  }

  // Send one independent question. FastAPI handles any automatic retry within
  // this one HTTP request. The ref also blocks rapid double clicks before render.
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const prompt = question.trim();
    if (!prompt || checking || requestRunning.current) return;
    requestRunning.current = true;
    setBusy(true);
    setError("");
    setCopyStatus(null);
    setPendingQuestion(prompt);
    try {
      // Allow 5 s for readiness and 122 s for generation, plus transport time.
      const response = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: prompt, max_tokens: 512 }),
        signal: AbortSignal.timeout(130000),
      });
      const data: unknown = await response.json();
      if (!response.ok) throw new Error(providerMessage(data));
      const reply = parseReply(data);
      setExchanges((previous) =>
        [...previous, { ...reply, id: crypto.randomUUID(), question: prompt }].slice(-6),
      );
      // Only clear the draft once we have a validated answer. On any failure
      // the user can edit the original question and submit it again.
      setQuestion("");
      onConnectionChange({
        state: "ready",
        model: reply.model,
        message: "Your last generation completed successfully.",
      });
      onActivity({
        title: "AI response received",
        detail: `${reply.model} replied in ${(reply.latency_ms / 1000).toFixed(1)}s${reply.retried ? " after one automatic retry" : ""}.`,
        kind: "success",
      });
    } catch (cause) {
      const message = errorMessage(cause);
      setError(message);
      // A failed generation need not mean the model is offline; clear old readiness until checked.
      onConnectionChange({
        state: "unknown",
        model: connection.model,
        message: "The last request failed. Check the connection before retrying.",
      });
      onActivity({ title: "AI request failed", detail: message, kind: "error" });
    } finally {
      requestRunning.current = false;
      setBusy(false);
      setPendingQuestion("");
    }
  }

  // Copy only the selected answer. Some browsers restrict clipboard access,
  // so leave the original text available for manual selection.
  async function copy(exchange: Exchange) {
    try {
      await navigator.clipboard.writeText(exchange.answer);
      setCopyStatus({ id: exchange.id, message: "Copied" });
    } catch {
      setCopyStatus({ id: exchange.id, message: "Copy unavailable. Select the answer text." });
    }
  }

  // Suggestions fill the editor so the user can revise them before sending.
  function choose(text: string) {
    setQuestion(text);
    setError("");
    inputRef.current?.focus();
  }

  return (
    <section id="assistant" className="panel assistant-panel" aria-labelledby="assistant-title">
      <div className="assistant-header">
        <div className="panel-title">
          <span className="section-icon violet">
            <Icon name="spark" />
          </span>
          <div>
            <h2 id="assistant-title">AI playground</h2>
            <p>A little curiosity goes a long way.</p>
          </div>
        </div>
        <button className="button button-subtle" onClick={check} disabled={checking || busy}>
          <Icon name="refresh" size={15} className={checking ? "spin" : ""} />
          {checking ? "Checking..." : "Check model"}
        </button>
      </div>
      <div className="assistant-status" role="status">
        <span className={`connection-dot ${connection.state}`} />
        <span>
          {connection.state === "ready"
            ? connection.model
            : connection.state === "checking"
              ? "Checking model availability..."
              : connection.state === "offline"
                ? "Connection needs attention"
                : "Model connection not verified"}
        </span>
        <span className="assistant-status-label">LOCAL AI</span>
      </div>
      {connection.state === "offline" && (
        <div className="connection-warning" role="status">
          {connection.message}
        </div>
      )}

      {exchanges.length === 0 && !busy ? (
        <div className="assistant-welcome">
          <div className="welcome-spark">
            <Icon name="spark" size={30} />
          </div>
          <h3>What would you like to explore?</h3>
          <p>
            Ask a question, unpack a concept, or find a fresh perspective.
            <br />
            Choose a starting point below or write your own question.
          </p>
          <div className="prompt-grid">
            {suggestions.map((suggestion) => (
              <button key={suggestion.title} className="prompt-card" onClick={() => choose(suggestion.text)}>
                <Icon name={suggestion.icon} size={18} />
                <span>{suggestion.title}</span>
                <Icon name="arrow" size={14} />
              </button>
            ))}
          </div>
        </div>
      ) : (
        <div
          ref={conversation}
          className="conversation"
          role="log"
          aria-label="AI requests and responses"
          aria-live="polite"
          aria-relevant="additions text"
        >
          {/* Show one exchange per question, even if the adapter called the model twice. */}
          {exchanges.map((exchange) => (
            <article key={exchange.id} className="exchange">
              <div className="user-message">
                <span className="message-label">YOU</span>
                <p>{exchange.question}</p>
              </div>
              <div className="assistant-message">
                <span className="message-label">
                  <Icon name="spark" size={14} />
                  AEGIS AI
                </span>
                <p>{exchange.answer}</p>
                <div className="answer-meta">
                  <span>
                    {exchange.model} &middot; {(exchange.latency_ms / 1000).toFixed(1)}s
                    {exchange.retried && " · Retried once"}
                  </span>
                  <button onClick={() => copy(exchange)} aria-label="Copy this answer">
                    <Icon
                      name={
                        copyStatus?.id === exchange.id && copyStatus.message === "Copied" ? "check" : "copy"
                      }
                      size={14}
                    />
                    {copyStatus?.id === exchange.id ? copyStatus.message : "Copy"}
                  </button>
                </div>
              </div>
            </article>
          ))}
          {busy && (
            <div className="pending-exchange">
              <div className="user-message">
                <span className="message-label">YOU</span>
                <p>{pendingQuestion}</p>
              </div>
              <div className="thinking" role="status">
                <span className="thinking-dots">
                  <i />
                  <i />
                  <i />
                </span>
                Your model is thinking...
              </div>
            </div>
          )}
        </div>
      )}

      {error && (
        <div className="chat-error" role="alert">
          <Icon name="alert" size={18} />
          <div>
            <strong>We couldn&apos;t complete that request.</strong>
            <p>{error} Your question is still below so you can retry.</p>
          </div>
        </div>
      )}
      <form onSubmit={submit} className="composer-form">
        <label htmlFor="question" className="sr-only">
          Ask your local model
        </label>
        <div className="composer">
          {/* Enter starts a new line. Ctrl/Cmd+Enter uses the normal submit
              path so keyboard and button submissions share the same checks. */}
          <textarea
            id="question"
            ref={inputRef}
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            disabled={busy}
            maxLength={4000}
            required
            rows={3}
            placeholder="Ask a question or choose a starting point above..."
            onKeyDown={(event) => {
              if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
                event.preventDefault();
                event.currentTarget.form?.requestSubmit();
              }
            }}
          />
          <div className="composer-bottom">
            <span>
              <Icon name="shield" size={13} />
              <span>{question.length.toLocaleString()} / 4,000</span>
            </span>
            <button className="button button-primary" disabled={checking || busy || !question.trim()}>
              <span>{busy ? "Generating..." : "Send question"}</span>
              <Icon name="send" size={16} />
            </button>
          </div>
        </div>
        <p className="composer-note">
          Independent questions &middot; No access to your business data &middot; Verify AI answers
        </p>
      </form>
    </section>
  );
}
