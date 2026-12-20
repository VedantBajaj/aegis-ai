import assert from "node:assert/strict";
import test from "node:test";
import { connectionFrom, parseReply, parseSummary, providerMessage } from "../app/lib/api.ts";

const summary = { total_orders: 150, total_revenue: 12500.5, currency: "USD", source: "mock" };
const reply = { answer: "27", model: "local", latency_ms: 42, source: "local_model" };

test("accepts valid summaries, including zero orders", () => {
  assert.deepEqual(parseSummary(summary), summary);
  assert.equal(parseSummary({ ...summary, total_orders: 0 }).total_orders, 0);
});

test("rejects invalid counts and revenue", () => {
  for (const total_orders of [-1, 0.5, "150", Number.MAX_SAFE_INTEGER + 1]) {
    assert.throws(() => parseSummary({ ...summary, total_orders }));
  }
  assert.throws(() => parseSummary({ ...summary, total_revenue: Infinity }));
});

test("rejects unexpected dataset and currency", () => {
  assert.throws(() => parseSummary({ ...summary, source: "live" }));
  assert.throws(() => parseSummary({ ...summary, currency: "EUR" }));
});

test("accepts local answers", () => {
  assert.deepEqual(parseReply(reply), reply);
});

test("rejects incomplete and mislabeled answers", () => {
  for (const invalid of [{ answer: " " }, { model: "" }, { latency_ms: -1 }, { source: "mock" }]) {
    assert.throws(() => parseReply({ ...reply, ...invalid }));
  }
});

test("requires HTTP success and a named model for readiness", () => {
  const ready = { status: "ready", model: "local" };
  assert.equal(connectionFrom(ready, true).state, "ready");
  assert.equal(connectionFrom(ready, false).state, "offline");
  assert.equal(connectionFrom({ ...ready, model: "" }, true).state, "offline");
});

test("only displays recognized errors", () => {
  assert.match(providerMessage({ error: "model_output_truncated" }), /shorter answer/);
  assert.equal(providerMessage({ error: "constructor" }), providerMessage(null));
  assert.equal(providerMessage({ reason: "private" }), providerMessage(null));
});
