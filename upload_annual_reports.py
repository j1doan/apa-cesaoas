import argparse
import csv
import time
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright


URL_DEFAULT = "https://cesaoas.apa.org/cesaAnnualReport?id=CHANGE_THIS_ID_EVERY_YEAR"
INTERNAL_ONLY_ORG = "University of California San Diego, Center for Mindfulness"


FIELD_ALIASES = {
    "organization": ["Organization", "Organization Name", "Org", "actOrgName"],
    "title": ["Program Title", "Activity Title", "Title", "actTitle"],
    "credits": ["Credits", "# of Credits", "actCredits"],
    "from_date": ["Start Date", "Activity From Date", "From Date", "actFromDate"],
    "to_date": ["End Date", "Activity To Date", "To Date", "actToDate"],
    "format": ["Activity Format", "Format", "actFormat"],
    "format_hs": ["Home Study Format", "Homestudy Format", "actFormatHS"],
    "format_other": ["Other Format Details", "Format Other", "actFormatOther"],
    "psychs": ["#Psy", "No. of Psychologists", "Psychologists", "actPsychs"],
    "non_psychs": ["# Non-Psy", "No. of Non Psychologists", "Non Psychologists", "actNonPsychs"],
    "co_sponsored": ["Co-Sponsored", "Co Sponsored", "actCoSponsored"],
    "co_sponsored_approved": [
        "Co-Sponsor - Approved",
        "Co-Sponsored Approved",
        "actCoSponsoredApproved",
    ],
    "criterion": ["D.1 Criterion", "Criterion", "actCriterion"],
    "audience": ["Intended Audience", "Audience", "IntendedAudience"],
    "notes": ["Notes", "actNotes"],
}


def normalize_text(value: str) -> str:
    return " ".join((value or "").strip().split()).lower()


def get_value(row: dict, logical_field: str, default: str = "") -> str:
    aliases = FIELD_ALIASES.get(logical_field, [])
    normalized_keys = {normalize_text(k): k for k in row.keys()}
    for alias in aliases:
        key = normalized_keys.get(normalize_text(alias))
        if key is not None:
            return (row.get(key) or "").strip()
    return default


def read_rows(csv_path: Path) -> list[dict]:
    with csv_path.open("r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        return list(reader)


def fill_if_value(page, selector: str, value: str):
    if value != "":
        page.fill(selector, value)


def select_if_value(page, selector: str, value: str):
    if value != "":
        page.select_option(selector, label=value)


def open_add_activity_modal(page):
    modal = page.locator("#manageAnnActivityModal")
    if modal.count() > 0 and modal.first.is_visible():
        form = page.locator("#activityForm")
        if form.count() > 0 and form.first.is_visible():
            return

        new_btn = page.locator("#newActivity")
        if new_btn.count() > 0 and new_btn.first.is_visible():
            new_btn.first.click()
            page.wait_for_selector("#activityForm", state="visible", timeout=10000)
            return

        close_btn = page.locator("#closeActivity")
        if close_btn.count() > 0 and close_btn.first.is_visible():
            close_btn.first.click()
            try:
                page.wait_for_selector("#manageAnnActivityModal", state="hidden", timeout=5000)
            except PlaywrightTimeoutError:
                pass

    add_button_selectors = [
        "button:has-text('Add Activity')",
        "input[value='Add Activity']",
        "a:has-text('Add Activity')",
    ]
    for selector in add_button_selectors:
        locator = page.locator(selector)
        if locator.count() > 0:
            locator.first.click()
            page.wait_for_selector("#activityForm", state="visible", timeout=10000)
            return
    raise RuntimeError("Could not find 'Add Activity' button.")


def normalize_yes_no(value: str, default: str = "No") -> str:
    text = normalize_text(value)
    if text in {"y", "yes", "true", "1"}:
        return "Yes"
    if text in {"n", "no", "false", "0"}:
        return "No"
    return default


def audience_for_org(organization: str) -> str:
    if normalize_text(organization) == normalize_text(INTERNAL_ONLY_ORG):
        return "Internal-only"
    return "External-only"


def close_modal_if_visible(page):
    close_btn = page.locator("#closeActivity")
    if close_btn.count() > 0 and close_btn.first.is_visible():
        close_btn.first.click()
        try:
            page.wait_for_selector("#manageAnnActivityModal", state="hidden", timeout=5000)
        except PlaywrightTimeoutError:
            page.keyboard.press("Escape")
            try:
                page.wait_for_selector("#manageAnnActivityModal", state="hidden", timeout=5000)
            except PlaywrightTimeoutError:
                pass
        time.sleep(0.3)


def wait_for_annual_reports_ready(page, timeout_ms: int = 300000):
    add_button_selectors = [
        "button:has-text('Add Activity')",
        "input[value='Add Activity']",
        "a:has-text('Add Activity')",
    ]
    started = time.time()
    timeout_sec = timeout_ms / 1000

    while time.time() - started < timeout_sec:
        for selector in add_button_selectors:
            locator = page.locator(selector)
            if locator.count() > 0 and locator.first.is_visible():
                return
        page.wait_for_timeout(1000)

    raise RuntimeError(
        "Timed out waiting for 'Add Activity'. Ensure you are logged in and on the Annual Reports tab."
    )


def fill_and_save_row(page, row: dict, row_number: int, default_criterion: str):
    title = get_value(row, "title")
    credits = get_value(row, "credits")
    from_date = get_value(row, "from_date")
    to_date = get_value(row, "to_date")
    activity_format = "Workshop"
    format_hs = get_value(row, "format_hs")
    format_other = get_value(row, "format_other")
    psychs = get_value(row, "psychs")
    non_psychs = get_value(row, "non_psychs")
    co_sponsored = normalize_yes_no(get_value(row, "co_sponsored"), default="No")
    co_sponsored_approved = get_value(row, "co_sponsored_approved", default="Don't Know") or "Don't Know"
    organization = get_value(row, "organization")
    criterion = get_value(row, "criterion", default=default_criterion) or default_criterion
    audience = audience_for_org(organization)
    notes = get_value(row, "notes")

    required = {
        "title": title,
        "credits": credits,
        "from_date": from_date,
        "to_date": to_date,
        "psychs": psychs,
        "non_psychs": non_psychs,
    }
    missing = [key for key, value in required.items() if value == ""]
    if missing:
        raise ValueError(f"Row {row_number}: missing required CSV values: {', '.join(missing)}")

    open_add_activity_modal(page)

    page.fill("#actTitle", title)
    page.fill("#actCredits", credits)
    page.fill("#actFromDate", from_date)
    page.fill("#actToDate", to_date)
    page.select_option("#actFormat", label=activity_format)

    if activity_format == "Homestudy":
        select_if_value(page, "#actFormatHS", format_hs)
    elif activity_format == "Other":
        fill_if_value(page, "#actFormatOther", format_other)

    page.fill("#actPsychs", psychs)
    page.fill("#actNonPsychs", non_psychs)
    select_if_value(page, "#actCoSponsored", co_sponsored)

    if co_sponsored == "Yes":
        select_if_value(page, "#actCoSponsoredApproved", co_sponsored_approved)
        fill_if_value(page, "#actOrgName", organization)

    select_if_value(page, "#actCriterion", criterion)
    audience_selector = f"input[name='IntendedAudience'][value='{audience}']"
    page.locator(audience_selector).check()
    fill_if_value(page, "#actNotes", notes)

    page.click("#saveActivity")
    try:
        page.wait_for_timeout(1200)
    except PlaywrightTimeoutError:
        pass

    close_modal_if_visible(page)


def main():
    parser = argparse.ArgumentParser(description="Upload annual report activity rows from CSV.")
    parser.add_argument("--csv", default="Book1.csv", help="Path to CSV file.")
    parser.add_argument("--url", default=URL_DEFAULT, help="Annual report URL.")
    parser.add_argument(
        "--default-criterion",
        default="D.1.1",
        choices=["D.1.1", "D.1.2", "D.1.3"],
        help="Default D.1 criterion when CSV does not include one.",
    )
    parser.add_argument("--slow-ms", type=int, default=120, help="Playwright slow_mo delay in ms.")
    parser.add_argument(
        "--ready-timeout-ms",
        type=int,
        default=300000,
        help="How long to wait for 'Add Activity' to appear.",
    )
    parser.add_argument(
        "--start-row",
        type=int,
        default=1,
        help="1-based row number to start processing from.",
    )
    args = parser.parse_args()

    csv_path = Path(args.csv)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    rows = read_rows(csv_path)
    if not rows:
        raise ValueError("CSV has no data rows.")

    print("Detected CSV columns:")
    for header in rows[0].keys():
        print(f"- {header}")
    print()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False, slow_mo=args.slow_ms)
        context = browser.new_context()
        page = context.new_page()
        page.goto(args.url, wait_until="domcontentloaded")

        print("Waiting for Annual Reports page readiness...")
        print("If needed, log in and open the 'Annual Reports' tab in the launched browser.")
        wait_for_annual_reports_ready(page, timeout_ms=args.ready_timeout_ms)

        start_row = max(args.start_row, 1)

        for i, row in enumerate(rows, start=1):
            if i < start_row:
                continue
            print(f"Processing row {i}...")
            fill_and_save_row(page, row, i, args.default_criterion)

        print("All rows processed.")
        print("Review the entries in the browser before closing.")
        page.wait_for_timeout(5000)
        context.close()
        browser.close()


if __name__ == "__main__":
    main()