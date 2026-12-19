"use client";

import { useState } from "react";

const base = process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000";
const messages: Record<string, string> = {
  model_not_configured: "Select a model in LM Studio and set LM_STUDIO_MODEL on the backend.",
  configured_model_not_available: "The configured model is unavailable. Load it in LM Studio and retry.",
  model_unavailable: "LM Studio is unreachable. Start its local server and retry.",
  model_timeout: "The model took too long. Try a shorter question or retry.",
  model_busy: "A generation is already running. Please retry shortly.",
};

export default function ModelPanel() {
  const [question, setQuestion] = useState("Explain SQL in one sentence.");
  const [answer, setAnswer] = useState("");
  const [detail, setDetail] = useState("");
  const [status, setStatus] = useState("Model readiness has not been checked.");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [checking, setChecking] = useState(false);

  async function check() {
    setChecking(true);
    try {
      const response = await fetch(`${base}/ready`, { signal: AbortSignal.timeout(10000), cache: "no-store" });
      const data = await response.json();
      setStatus(response.ok && data.status === "ready" && typeof data.model === "string"
        ? `Ready · ${data.model}`
        : messages[data.reason] || "Model is not ready. Check the local server and configuration.");
    } catch {
      setStatus("Backend is unreachable. Start the API and retry.");
    } finally { setChecking(false); }
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setAnswer(""); setDetail("");
    try {
      const response = await fetch(`${base}/api/chat`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: question.trim(), max_tokens: 256 }),
        signal: AbortSignal.timeout(130000),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(messages[data.error] || `Request failed (${response.status}). Please retry.`);
      if (typeof data.answer !== "string" || !data.answer.trim() || typeof data.model !== "string" ||
          typeof data.latency_ms !== "number" || data.source !== "local_model") throw new Error("The server returned an invalid answer.");
      setAnswer(data.answer); setDetail(`${data.model} · ${Math.round(data.latency_ms)} ms`);
    } catch (err) {
      setError(err instanceof Error && err.name !== "TypeError" ? err.message : "Unable to reach the API. Check the service and retry.");
    } finally { setBusy(false); }
  }

  return <section className="mt-12 rounded-xl border border-slate-700 bg-slate-900 p-6" aria-labelledby="model-title">
    <h2 id="model-title" className="text-xl font-semibold">Local AI connection</h2>
    <p className="mt-2 text-sm text-slate-400">Direct model demonstration. No access to business data, documents, or execution tools.</p>
    <div className="my-5 flex flex-wrap items-center gap-4">
      <button type="button" onClick={check} disabled={checking} className="rounded-lg border border-slate-600 px-4 py-2 disabled:opacity-50">{checking ? "Checking..." : "Check model"}</button>
      <p role="status" className="text-sm text-slate-300">{status}</p>
    </div>
    <form onSubmit={submit}>
      <label htmlFor="question" className="block text-sm font-medium">Your question</label>
      <textarea id="question" value={question} onChange={event => setQuestion(event.target.value)} required maxLength={4000} rows={3}
        className="mt-2 w-full rounded-lg border border-slate-600 bg-slate-950 p-3 text-white" />
      <button disabled={busy || !question.trim()} className="mt-3 rounded-lg bg-blue-600 px-5 py-3 font-medium hover:bg-blue-700 disabled:opacity-50">{busy ? "Generating..." : "Ask local model"}</button>
    </form>
    {error && <p role="alert" className="mt-5 text-amber-300">{error}</p>}
    {answer && <div aria-live="polite" className="mt-6 rounded-lg bg-slate-800 p-4"><p className="whitespace-pre-wrap">{answer}</p><p className="mt-3 text-xs text-slate-400">{detail} · AI-generated; verify before use.</p></div>}
  </section>;
}
