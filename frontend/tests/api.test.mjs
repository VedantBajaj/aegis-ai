import assert from "node:assert/strict";
import test from "node:test";
import { connectionFrom, parseReply, parseSummary, providerMessage } from "../app/lib/api.ts";

const summary = { total_orders: 150, total_revenue: 12500.5, currency: "USD", source: "mock" };
const reply = { answer: "27", model: "local", latency_ms: 42, source: "local_model" };

// No orders is a valid result. Home handles the undefined average separately.
test("accepts valid summaries, including zero orders", () => {
  assert.deepEqual(parseSummary(summary), summary);
  assert.equal(parseSummary({ ...summary, total_orders: 0 }).total_orders, 0);
});

// Reject unsafe integers and non-finite totals before a card calculates money.
test("rejects invalid counts and revenue", () => {
  for (const total_orders of [-1, 0.5, "150", Number.MAX_SAFE_INTEGER + 1]) {
    assert.throws(() => parseSummary({ ...summary, total_orders }));
  }
  assert.throws(() => parseSummary({ ...summary, total_revenue: Infinity }));
});

// The dashboard promises mock USD figures. A different data source needs a UI change.
test("rejects unexpected dataset and currency", () => {
  assert.throws(() => parseSummary({ ...summary, source: "live" }));
  assert.throws(() => parseSummary({ ...summary, currency: "EUR" }));
});

// Keep compatibility with replies produced before the optional retry flag existed.
test("accepts local answers", () => {
  assert.deepEqual(parseReply(reply), reply);
});

// Every displayed answer needs text, model identity, timing and the local source.
test("rejects incomplete and mislabeled answers", () => {
  for (const invalid of [{ answer: " " }, { model: "" }, { latency_ms: -1 }, { source: "mock" }]) {
    assert.throws(() => parseReply({ ...reply, ...invalid }));
  }
});

// The status badge needs agreement between the HTTP status and response body.
test("requires HTTP success and a named model for readiness", () => {
  const ready = { status: "ready", model: "local" };
  assert.equal(connectionFrom(ready, true).state, "ready");
  assert.equal(connectionFrom(ready, false).state, "offline");
  assert.equal(connectionFrom({ ...ready, model: "" }, true).state, "offline");
});

// Unknown provider codes and inherited object properties must use the safe fallback.
test("only displays recognized errors", () => {
  assert.match(providerMessage({ error: "model_output_truncated" }), /shorter answer/);
  assert.equal(providerMessage({ error: "constructor" }), providerMessage(null));
  assert.equal(providerMessage({ reason: "private" }), providerMessage(null));
});

// A true retry flag explains the wait. Text such as "false" must never count
// as true, and an ordinary failure must not claim a retry took place.
test("reports retries only when confirmed by the API", () => {
  assert.equal(parseReply({ ...reply, retried: true }).retried, true);
  assert.throws(() => parseReply({ ...reply, retried: "false" }));
  assert.match(providerMessage({ error: "model_timeout", retried: true }), /automatic retry/);
  assert.doesNotMatch(providerMessage({ error: "model_timeout" }), /automatic retry/);
});
