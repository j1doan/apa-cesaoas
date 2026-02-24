import argparse
import csv
import time
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright


URL_DEFAULT = "https://cesaoas.apa.org/cesaAnnualReport?id=a5NUl000000MTo9MAG"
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


def close_files_modal_if_present(page):
    files_modal = page.locator("#filesmodal")
    if files_modal.count() == 0 or not files_modal.first.is_visible():
        return

    close_selectors = [
        "button:has-text('Done managing files - close window')",
        "input[value='Done managing files - close window']",
        ".modal-footer button:has-text('Close')",
        ".modal-footer input[value='Close']",
        "#filesmodal .close",
    ]
    for selector in close_selectors:
        close_btn = page.locator(selector)
        if close_btn.count() > 0 and close_btn.first.is_visible():
            close_btn.first.click()
            try:
                page.wait_for_selector("#filesmodal", state="hidden", timeout=8000)
            except PlaywrightTimeoutError:
                pass
            break


def wait_for_ui_unblocked(page, timeout_ms: int = 30000):
    started = time.time()
    timeout_sec = timeout_ms / 1000

    while time.time() - started < timeout_sec:
        spinner = page.locator("#parentSpinner")
        spinner_visible = spinner.count() > 0 and spinner.first.is_visible()

        block_ui = page.locator(".blockUI, .blockOverlay, .blockMsg")
        block_ui_visible = block_ui.count() > 0 and block_ui.first.is_visible()

        files_modal = page.locator("#filesmodal")
        files_modal_visible = files_modal.count() > 0 and files_modal.first.is_visible()

        backdrop = page.locator(".modal-backdrop.in, .modal-backdrop.show")
        backdrop_visible = backdrop.count() > 0 and backdrop.first.is_visible()

        if files_modal_visible:
            close_files_modal_if_present(page)
            files_modal_visible = files_modal.count() > 0 and files_modal.first.is_visible()

        if not spinner_visible and not block_ui_visible and not files_modal_visible and not backdrop_visible:
            return

        page.wait_for_timeout(250)

    raise RuntimeError("UI remained blocked by spinner/blockUI/modal for too long.")


def resolve_attachment_file(program_title: str, pdf_dir: Path) -> Path | None:
    title = normalize_text(program_title)

    def exists(filename: str) -> Path | None:
        candidate = pdf_dir / filename
        return candidate if candidate.exists() else None

    if "mpeak" in title:
        return exists("UCSD mPEAK.pdf")
    if "micbt" in title:
        return exists("UCSD MICBT.pdf")
    if "mbrp" in title:
        return exists("UCSD MBRP TT.pdf")
    if "deeper mindfulness" in title:
        return exists("UCSD DeeperMindfulness.pdf")
    if "mindfulness-based cognitive therapy" in title or "mbct" in title:
        return exists("UCSD MBCT.pdf")
    if "short course in msc" in title:
        return exists("UCSD 6-wk SHORT COURSE IN MSC.pdf")
    if "schc" in title:
        return exists("UCSD 6-wk SCHC.pdf")
    if "cct" in title:
        return exists("UCSD CCT.pdf")
    if "navigating life" in title:
        return exists("UCSD 5-d NAVIGATING LIFE Ch.pdf")

    if (
        "mindful self-compassion" in title
        or "8-week msc" in title
        or "10-week live online msc" in title
        or " msc " in f" {title} "
    ):
        return exists("UCSD MSC.pdf")

    if "advanced" in title and "teacher training" in title and "mbsr" in title:
        return exists("UCSD MBSR Advanced TTI.pdf")
    if "mbsr tti" in title:
        return exists("UCSD MBSR TTI.pdf")
    if "10-week" in title and "mbsr" in title and "tt" in title:
        return exists("UCSD 10-wk ONLINE MBSR TT.pdf")
    if "mindfulness-based stress reduction" in title or "mbsr" in title:
        return exists("UCSD MBSR.pdf")

    return None


def find_row_by_activity(page, title: str, from_date: str, to_date: str):
    rows = page.locator("tr")
    candidate = rows.filter(has_text=title).filter(has_text=from_date).filter(has_text=to_date)
    if candidate.count() > 0:
        return candidate.first

    candidate = rows.filter(has_text=title).filter(has_text=from_date)
    if candidate.count() > 0:
        return candidate.first

    candidate = rows.filter(has_text=title)
    if candidate.count() > 0:
        return candidate.first

    return None


def open_manage_attachments(page, row_locator, row_index: int | None = None):
    attach_selectors = [
        "div.ManageAttachments[activityid]",
        "a:has-text('Manage Attachments')",
        "button:has-text('Manage Attachments')",
        "input[value='Manage Attachments']",
    ]

    for selector in attach_selectors:
        action = row_locator.locator(selector)
        if action.count() == 0:
            continue

        wait_for_ui_unblocked(page, timeout_ms=30000)
        action.first.scroll_into_view_if_needed()
        page.wait_for_timeout(400)

        pages_before = len(page.context.pages)
        action.first.click(timeout=10000)
        page.wait_for_timeout(1000)

        pages_after = len(page.context.pages)
        if pages_after > pages_before:
            popup_page = page.context.pages[-1]
            popup_page.wait_for_load_state("domcontentloaded")
            return popup_page

        return page

    if row_index is not None:
        global_manage = page.locator("div.ManageAttachments[activityid]")
        if global_manage.count() > row_index:
            target = global_manage.nth(row_index)
            wait_for_ui_unblocked(page, timeout_ms=30000)
            target.scroll_into_view_if_needed()
            page.wait_for_timeout(400)

            pages_before = len(page.context.pages)
            target.click(timeout=10000)
            page.wait_for_timeout(1000)

            pages_after = len(page.context.pages)
            if pages_after > pages_before:
                popup_page = page.context.pages[-1]
                popup_page.wait_for_load_state("domcontentloaded")
                return popup_page

            return page

    raise RuntimeError("Could not find 'Manage Attachments' action in row.")


def upload_file_in_attachment_page(attachment_page, file_path: Path):
    try:
        attachment_page.wait_for_selector("#filesmodal", state="visible", timeout=15000)
    except PlaywrightTimeoutError:
        pass

    contexts = [attachment_page] + attachment_page.frames

    def context_has_selector(ctx, selector: str) -> bool:
        try:
            return ctx.locator(selector).count() > 0
        except Exception:
            return False

    upload_ctx = None
    started = time.time()
    while time.time() - started < 30:
        for ctx in contexts:
            if (
                context_has_selector(ctx, "#file-field")
                or context_has_selector(ctx, "input[type='file']")
                or context_has_selector(ctx, "#btnBrowse")
            ):
                upload_ctx = ctx
                break
        if upload_ctx is not None:
            break
        attachment_page.wait_for_timeout(300)

    if upload_ctx is None:
        raise RuntimeError("Could not locate browse or file input control.")

    specific_file_input = upload_ctx.locator("#file-field")
    if specific_file_input.count() > 0:
        specific_file_input.first.set_input_files(str(file_path))
    else:
        file_input = upload_ctx.locator("input[type='file']")
        if file_input.count() > 0:
            file_input.first.set_input_files(str(file_path))
        else:
            browse_selectors = [
                "#btnBrowse",
                "button:has-text('Browse')",
                "input[value='Browse']",
                "a:has-text('Browse')",
            ]
            for selector in browse_selectors:
                browse = upload_ctx.locator(selector)
                if browse.count() == 0:
                    continue
                with attachment_page.expect_file_chooser(timeout=7000) as chooser_info:
                    browse.first.click()
                chooser_info.value.set_files(str(file_path))
                break
            else:
                raise RuntimeError("Could not locate browse or file input control.")

    upload_selectors = [
        "#btnUpload",
        "button:has-text('Upload')",
        "input[value='Upload']",
        "#upload",
    ]
    for selector in upload_selectors:
        upload = upload_ctx.locator(selector)
        if upload.count() > 0 and upload.first.is_visible():
            upload.first.click()
            attachment_page.wait_for_timeout(1500)
            break
    else:
        raise RuntimeError("Could not find Upload button.")

    done_selectors = [
        "#submitComments",
        "button#submitComments",
        "button:has-text('Done Managing Files - Close Window')",
        "button:has-text('Done managing files - close window')",
        "input[value='Done Managing Files - Close Window']",
        "input[value='Done managing files - close window']",
        ".modal-footer button:has-text('Close')",
        ".modal-footer input[value='Close']",
    ]
    done_clicked = False
    done_contexts = [upload_ctx, attachment_page] + attachment_page.frames
    for ctx in done_contexts:
        for selector in done_selectors:
            done = ctx.locator(selector)
            if done.count() > 0 and done.first.is_visible():
                done.first.click()
                done_clicked = True
                break
        if done_clicked:
            break

    if not done_clicked:
        raise RuntimeError("Could not find 'Done Managing Files - Close Window' button.")

    try:
        attachment_page.wait_for_selector("#filesmodal", state="hidden", timeout=15000)
    except PlaywrightTimeoutError:
        pass


def run_attachment_uploads(page, rows: list[dict], start_row: int, pdf_dir: Path):
    if not pdf_dir.exists():
        raise FileNotFoundError(f"PDF directory not found: {pdf_dir}")

    print(f"Starting attachment upload phase using PDFs from: {pdf_dir}")
    for i, row in enumerate(rows, start=1):
        if i < start_row:
            continue

        title = get_value(row, "title")
        from_date = get_value(row, "from_date")
        to_date = get_value(row, "to_date")
        attachment_file = resolve_attachment_file(title, pdf_dir)

        if attachment_file is None:
            print(f"Row {i}: skipped (no identifier in title) -> {title}")
            continue

        wait_for_annual_reports_ready(page, timeout_ms=30000)
        wait_for_ui_unblocked(page, timeout_ms=30000)
        row_locator = find_row_by_activity(page, title, from_date, to_date)
        if row_locator is None:
            print(f"Row {i}: skipped (row not found on page) -> {title} [{from_date} - {to_date}]")
            continue

        print(f"Row {i}: uploading {attachment_file.name} for {title}")
        attachment_page = open_manage_attachments(page, row_locator, row_index=i - 1)
        upload_file_in_attachment_page(attachment_page, attachment_file)
        if attachment_page != page:
            try:
                attachment_page.wait_for_timeout(800)
                attachment_page.close()
            except Exception:
                pass

        page.bring_to_front()
        wait_for_ui_unblocked(page, timeout_ms=30000)
        page.wait_for_timeout(1200)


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
    parser.add_argument(
        "--attachments-only",
        action="store_true",
        help="Skip Add Activity creation and only upload attachments from CSV rows.",
    )
    parser.add_argument(
        "--upload-attachments",
        action="store_true",
        help="After Add Activity creation, upload attachments for matching rows.",
    )
    parser.add_argument(
        "--pdf-dir",
        default="UCSD_CFM",
        help="Directory containing attachment PDF files.",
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

        if not args.attachments_only:
            for i, row in enumerate(rows, start=1):
                if i < start_row:
                    continue
                print(f"Processing row {i}...")
                fill_and_save_row(page, row, i, args.default_criterion)

        if args.upload_attachments or args.attachments_only:
            pdf_dir = Path(args.pdf_dir)
            run_attachment_uploads(page, rows, start_row, pdf_dir)

        print("All rows processed.")
        print("Review the entries in the browser before closing.")
        input("All rows processed. Press Enter to close browser...")
        context.close()
        browser.close()


if __name__ == "__main__":
    main()