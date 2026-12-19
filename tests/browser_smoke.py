"""Exercise the installed container through a real browser in CI."""
import json
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def click(page, text):
    page.get_by_role("button", name=text, exact=True).click()


def check(page, tokens):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto("http://127.0.0.1:8000/")
    page.locator("#token").fill(tokens["author"])
    page.locator("#token").press("Enter")
    expect(page.get_by_text("channel_sales", exact=True)).to_be_visible()
    click(page, "Describe a task")
    page.locator("#prompt").fill("過去12時間以内に確認されたテーブル")
    click(page, "Keep text as a note")
    expect(page.locator(".task-note")).to_contain_text("過去12時間")
    click(page, "JSON")
    click(page, "Show contract")
    expect(page.locator("main pre")).to_contain_text("verbhelm.contract/v1")
    with page.expect_download() as payload:
        click(page, "Download contract")
    document = json.loads(payload.value.path().read_text())
    assert document["intent"] == "catalog.search"
    assert "過去12時間" not in str(document)
    click(page, "Describe a task")
    page.locator("#prompt").fill("Suggest up to 2 sourced tables verified in the last 36 hours using only the catalog.")
    click(page, "Check locally")
    click(page, "Preview only")
    expect(page.locator(".ruletext")).to_contain_text("36 hours")
    with page.expect_download() as download:
        click(page, "Download bundle")
    assert download.value.suggested_filename.endswith(".zip")
    click(page, "Save draft")
    expect(page.get_by_text("Author · author")).to_be_visible()
    click(page, "Sign out")
    page.locator("#token").fill(tokens["reviewer"])
    page.locator("#token").press("Enter")
    click(page, "Bundles")
    click(page, "Review")
    page.locator("#modal .primary").click()
    expect(page.get_by_text("Active", exact=True)).to_be_visible()
    click(page, "Open policy")
    click(page, "Run")
    expect(page.locator("#modal")).to_contain_text("sales_summary")
    click(page, "Close")
    click(page, "Refunds")
    page.locator("#scenario").select_option("1")
    expect(page.get_by_text("Expert review", exact=True)).to_be_visible()
    click(page, "Türkçe")
    expect(page.get_by_text("Uzman incelemesi", exact=True)).to_be_visible()
    page.set_viewport_size({"width": 390, "height": 844})
    click(page, "Temayı değiştir")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors


if __name__ == "__main__":
    tokens = json.loads(Path(sys.argv[1]).read_text().split("\n", 1)[1])
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch()
        check(browser.new_page(), tokens)
        browser.close()
