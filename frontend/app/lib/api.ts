// The browser needs the public FastAPI URL. LM Studio and its optional token
// stay on the server. Strip a trailing slash before appending a route.
export const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export interface OrderSummary {
  total_orders: number;
  total_revenue: number;
  currency: "USD";
  source: "mock";
}

export interface ModelReply {
  answer: string;
  model: string;
  latency_ms: number;
  source: "local_model";
  // Optional so a freshly built dashboard still works with the earlier API.
  retried?: boolean;
}

export type Connection = {
  state: "unknown" | "checking" | "ready" | "offline";
  model?: string;
  message: string;
};
export type Activity = {
  id: string;
  title: string;
  detail: string;
  time: string;
  kind: "success" | "error" | "info";
};
export type ActivityInput = Omit<Activity, "id" | "time">;

// JSON can contain null, arrays or primitives. Narrow it to an object before
// looking up fields so malformed responses produce a useful UI error.
function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

// TypeScript cannot check network data at runtime. Reject impossible numbers
// and unexpected units before the dashboard replaces the last valid values.
export function parseSummary(value: unknown): OrderSummary {
  if (
    !record(value) ||
    typeof value.total_orders !== "number" ||
    !Number.isSafeInteger(value.total_orders) ||
    value.total_orders < 0 ||
    typeof value.total_revenue !== "number" ||
    !Number.isFinite(value.total_revenue) ||
    value.total_revenue < 0 ||
    value.currency !== "USD" ||
    value.source !== "mock"
  )
    throw new Error("The API returned an unexpected order summary.");
  return value as unknown as OrderSummary;
}

// Validate the answer and its metadata together. A malformed success response
// must leave the question editable instead of creating a misleading exchange.
export function parseReply(value: unknown): ModelReply {
  if (
    !record(value) ||
    typeof value.answer !== "string" ||
    !value.answer.trim() ||
    typeof value.model !== "string" ||
    !value.model.trim() ||
    typeof value.latency_ms !== "number" ||
    !Number.isFinite(value.latency_ms) ||
    value.latency_ms < 0 ||
    value.source !== "local_model" ||
    (value.retried !== undefined && typeof value.retried !== "boolean")
  ) {
    throw new Error("The model response was incomplete. Please try again.");
  }
  return value as unknown as ModelReply;
}

const errors: Record<string, string> = {
  model_not_configured: "Choose a chat model in your backend configuration, then check the connection again.",
  configured_model_not_available: "Your configured model is not available. Load it in LM Studio and retry.",
  model_unavailable: "LM Studio could not be reached. Check that its local server is running.",
  model_timeout: "The model did not respond in time. Try a shorter question or retry.",
  model_busy: "The model is already working on another request. Please try again shortly.",
  model_http_error: "LM Studio rejected the request. Check the model and server authentication.",
  invalid_model_response: "The model returned an incomplete response. Please try again.",
  model_response_too_large: "The model response exceeded the allowed size. Try a more focused question.",
  model_output_truncated: "The model reached its output limit. Ask for a shorter answer.",
};

// Chat errors use 'error' and readiness uses 'reason'. Only show messages from
// our own table, never arbitrary provider text. Explain an exhausted retry.
export function providerMessage(value: unknown): string {
  if (record(value)) {
    const code =
      typeof value.error === "string" ? value.error : typeof value.reason === "string" ? value.reason : "";
    if (Object.hasOwn(errors, code)) {
      return value.retried === true ? `An automatic retry also failed. ${errors[code]}` : errors[code];
    }
  }
  return "The service could not complete this request. Check your connection and retry.";
}

// Only a successful HTTP response naming a model earns the ready indicator.
// Listing a model is cheaper than generating an answer and proves less.
export function connectionFrom(value: unknown, ok: boolean): Connection {
  if (
    ok &&
    record(value) &&
    value.status === "ready" &&
    typeof value.model === "string" &&
    value.model.trim()
  ) {
    return {
      state: "ready",
      model: value.model,
      message: "LM Studio lists this model. Send a question to test generation.",
    };
  }
  return { state: "offline", message: providerMessage(value) };
}

// Translate browser, timeout and JSON parsing errors for both dashboard panels.
// Validation errors already have a message written by this application.
export function errorMessage(error: unknown): string {
  if (error instanceof SyntaxError) return "The API returned unreadable data. Try again.";
  if (error instanceof Error && (error.name === "TimeoutError" || error.name === "AbortError"))
    return "The request timed out. Please retry.";
  if (error instanceof TypeError) return "The API could not be reached. Start the backend and try again.";
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}
