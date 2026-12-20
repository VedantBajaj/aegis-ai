"""Phase 1 browser acceptance against the running Compose stack.

Run from the repo root with Python Playwright and Chromium installed.
Only negative cases intercept requests. The successful chat calls LM Studio.
"""
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


UI = "http://127.0.0.1:3000"
API = "http://127.0.0.1:8000"
OUTPUT = Path(__file__).resolve().parents[1] / "artifacts" / "phase1"


def check(browser, width, height):
    page = browser.new_page(
        viewport={"width": width, "height": height},
        is_mobile=width < 600, has_touch=width < 600, reduced_motion="reduce",
    )
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(UI, wait_until="networkidle")
    refresh = page.get_by_role("button", name="Refresh data")
    caption = page.locator(".data-caption")
    values = page.locator(".metric-value")
    summary = API + "/api/orders/summary"
    expected = ["$12,500.50", "150", "$83.34"]
    expect(values).to_have_text(["--"] * 3)
    page.route(summary, lambda route: route.abort(), times=1)
    refresh.click()
    expect(caption).to_contain_text("could not be reached")
    expect(values).to_have_text(["--"] * 3)
    refresh.click()
    expect(values).to_have_text(expected)
    expect(caption).to_contain_text("Last retrieved")
    page.screenshot(path=OUTPUT / f"overview-{width}.png", full_page=True)

    page.route(summary, lambda route: route.fulfill(json={"total_orders": -1}), times=1)
    refresh.click()
    expect(caption).to_contain_text("Displaying stale values")
    expect(values).to_have_text(expected)
    expect(page.locator(".metric-bottom")).to_have_text(["Last successful values / stale"] * 3)
    page.locator(".overview-section").screenshot(path=OUTPUT / f"stale-{width}.png")
    pending = []
    page.route(summary, lambda route: pending.append(route), times=1)
    refresh.click()
    expect(caption).to_contain_text("Retrying. Displaying stale values.")
    expect(page.get_by_role("button", name="Refreshing...")).to_be_disabled()
    pending.pop().continue_()
    expect(caption).to_contain_text("Last retrieved")
    expect(values).to_have_text(expected)
    print(width, "initial failure, refresh, malformed data, stale retry, recovery PASS")

    page.get_by_role("link", name="Open AI playground").click()
    expect(page).to_have_url(UI + "/#assistant")
    check_model = page.get_by_role("button", name="Check model")
    page.route(API + "/ready", lambda r: r.fulfill(
        status=503, json={"reason": "configured_model_not_available"}), times=1)
    check_model.click()
    expect(page.locator(".connection-warning")).to_contain_text("Load it in LM Studio")
    with page.expect_response(API + "/ready") as ready:
        check_model.click()
    model = ready.value.json()["model"]
    expect(page.locator(".assistant-status")).to_contain_text(model)
    expect(page.locator(".connection-warning")).to_have_count(0)
    page.get_by_role("button", name="Understand a metric").click()
    question = page.get_by_label("Ask your local model")
    expect(question).to_have_value("Explain average order value and why it matters in e-commerce.")
    send = page.get_by_role("button", name="Send question")
    prompt = "What is 12 plus 15? Reply with digits only."
    question.fill(prompt)
    page.route(API + "/api/chat", lambda r: r.fulfill(
        status=503, json={"error": "model_unavailable"}), times=1)
    send.click()
    alert = page.get_by_role("region", name="AI playground").get_by_role("alert")
    expect(alert).to_contain_text("could not be reached")
    expect(question).to_have_value(prompt)
    expect(page.locator(".assistant-message")).to_have_count(0)
    with page.expect_response(API + "/api/chat", timeout=135000) as chat:
        send.click()
        expect(page.get_by_role("button", name="Generating...")).to_be_disabled()
    response = chat.value
    data = response.json()
    assert response.ok and data["source"] == "local_model" and data["model"] == model, response.status
    assert "27" in data["answer"], "Unexpected answer to arithmetic check"
    expect(page.locator(".assistant-message > p")).to_have_text(data["answer"])
    expect(alert).to_have_count(0)
    expect(question).to_have_value("")
    expect(page.locator(".activity-list li")).to_have_count(8)
    expect(page.locator(".activity-list li").first).to_contain_text("AI response received")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    page.screenshot(path=OUTPUT / f"chat-{width}.png")
    print(width, "readiness, provider error, retry, real chat, activity PASS",
          model, data["latency_ms"], "ms")
    page.close()


if __name__ == "__main__":
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        print("Chromium", browser.version)
        for size in [(1440, 900), (390, 844)]:
            check(browser, *size)
        browser.close()
