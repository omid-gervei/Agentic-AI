
import os
from collections import Counter, defaultdict
from datetime import date, datetime
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright

PROFILE = "edge_automation_profile"

# Set APP_PAGE_URL in your local environment; do not commit internal URLs.
URL = os.getenv("APP_PAGE_URL", "").strip()

SHIPS = {
    "1": ("CARNIVAL ADVENTURE", "251"),
    "2": ("CARNIVAL ENCOUNTER", "250"),
    "3": ("CARNIVAL LUMINOSA", "238"),
    "4": ("CARNIVAL SPLENDOR", "228")
}

# ==========================================
# USER INPUT
# ==========================================

def ask_date(label):
    while True:
        value = input(
            f"{label} (YYYY-MM-DD): "
        ).strip()

        try:
            return date.fromisoformat(value)

        except ValueError:
            print("Invalid date. Try again.")

def select_ship():
    print("\nSELECT SHIP")
    print("-" * 40)

    for key, (name, _) in SHIPS.items():
        print(f"{key}. {name}")

    while True:
        choice = input(
            "\nShip (1-4): "
        ).strip()

        if choice in SHIPS:
            return SHIPS[choice]

        print("Invalid selection.")

# ==========================================
# DATE UTILITIES
# ==========================================

def parse_date(value):
    if not value:
        return None

    try:
        return datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        ).date()

    except (TypeError, ValueError, AttributeError):
        return None

def query_date(value):
    if not value:
        return None

    try:
        return datetime.strptime(
            value,
            "%m/%d/%Y"
        ).date()

    except (TypeError, ValueError):
        return None

# ==========================================
# CABIN FILTERS
# ==========================================

def has_word(row, word, fields):
    return any(
        word in str(
            row.get(field) or ""
        ).lower()
        for field in fields
    )

def is_guest(row):
    return has_word(
        row,
        "guest",
        (
            "cabinDescription",
            "ocmsCabinDescription",
            "cabinType",
            "occupacyType"
        )
    )

def is_standby(row):
    return has_word(
        row,
        "standby",
        (
            "cabinNumber",
            "cabinDescription",
            "ocmsCabinDescription",
            "cabinType",
            "occupacyType"
        )
    )

# ==========================================
# BOOKING STATUS
# ==========================================

def booking_status(row, start, end):
    bookings = row.get("requestDetails")

    if not isinstance(bookings, list):
        return "UNKNOWN"

    unknown = False

    for booking in bookings:
        if not isinstance(booking, dict):
            unknown = True
            continue

        a = parse_date(
            booking.get("allocationStartDate")
        )

        b = parse_date(
            booking.get("allocationEndDate")
        )

        if a is None or b is None:
            unknown = True
            continue

        # API allocation end is considered inclusive.
        # Requested end is the checkout date.

        overlap = (
            a < end
            and b >= start
        )

        if not overlap:
            continue

        status = str(
            booking.get("requestStatus") or ""
        ).upper()

        if status == "APPROVED":
            return "OCCUPIED"

        if status != "STANDBY":
            unknown = True

    return "UNKNOWN" if unknown else "FREE"

# ==========================================
# AVAILABILITY ENGINE
# ==========================================

def calculate_availability(rows, start, end):
    cabins = defaultdict(list)

    for row in rows:
        if is_guest(row) or is_standby(row):
            continue

        number = row.get("cabinNumber")

        kind = str(
            row.get("occupacyType") or ""
        ).lower()

        if number is None:
            continue

        if kind not in ("single", "sharing"):
            continue

        cabins[str(number)].append(row)

    counts = Counter()

    for beds in cabins.values():
        kinds = {
            str(
                bed.get("occupacyType") or ""
            ).lower()
            for bed in beds
        }

        if kinds == {"sharing"}:
            category = "DOUBLE"

            bed_types = {
                str(
                    bed.get("cabinBedType") or ""
                ).upper()
                for bed in beds
            }

            valid = (
                len(beds) == 2
                and bed_types == {"A", "B"}
            )

        elif kinds == {"single"}:
            category = "SINGLE"
            valid = len(beds) == 1

        else:
            counts["OTHER", "INVALID"] += 1
            continue

        if not valid:
            counts[category, "INVALID"] += 1
            continue

        states = [
            booking_status(bed, start, end)
            for bed in beds
        ]

        if "OCCUPIED" in states:
            state = "OCCUPIED"

        elif "UNKNOWN" in states:
            state = "UNKNOWN"

        else:
            state = "FREE"

        counts[category, state] += 1

    # Provisional rule used in previous tests:
    # UNKNOWN cabins are potential candidates.

    double = (
        counts["DOUBLE", "FREE"]
        + counts["DOUBLE", "UNKNOWN"]
    )

    single = (
        counts["SINGLE", "FREE"]
        + counts["SINGLE", "UNKNOWN"]
    )

    return double, single, counts

# ==========================================
# SHIP SELECTION - ROBUST PRIMENG
# ==========================================

def set_ship(page, ship_name):
    print("Selecting ship...", flush=True)

    dropdown = page.locator(".p-multiselect")

    dropdown.wait_for(
        state="visible",
        timeout=30000
    )

    current = dropdown.inner_text().strip().upper()

    if current == ship_name:
        print(
            "Ship already selected:",
            ship_name,
            flush=True
        )
        return

    options = page.locator(".p-multiselect-item")

    opened = False

    for attempt in range(1, 4):
        print(
            f"Opening ship list (attempt {attempt})...",
            flush=True
        )

        # Dismiss any previously opened overlay.
        page.keyboard.press("Escape")
        page.wait_for_timeout(350)

        dropdown.click(timeout=10000)

        try:
            options.first.wait_for(
                state="visible",
                timeout=5000
            )

            opened = True
            break

        except Exception:
            print(
                "Options not visible. Retrying...",
                flush=True
            )

    if not opened:
        raise RuntimeError(
            "Could not open ship dropdown."
        )

    print(
        "Ship options loaded:",
        options.count(),
        flush=True
    )

    # Clear previously selected ship options,
    # if any, before selecting the target.
    for attempt in range(35):
        selected_options = page.locator(
            ".p-multiselect-item.p-highlight, "
            ".p-multiselect-item[aria-selected='true']"
        )

        selected_names = []

        for item in selected_options.all():
            if item.is_visible():
                selected_names.append(
                    item.inner_text().strip().upper()
                )

        unwanted = [
            name
            for name in selected_names
            if name != ship_name
        ]

        if not unwanted:
            break

        old_name = unwanted[0]

        print(
            "Clearing previous selection:",
            old_name,
            flush=True
        )

        old_option = options.filter(
            has_text=old_name
        )

        exact_old = [
            item
            for item in old_option.all()
            if item.inner_text().strip().upper()
            == old_name
        ]

        if len(exact_old) != 1:
            raise RuntimeError(
                "Could not clear previous ship."
            )

        exact_old[0].click(timeout=10000)

        page.wait_for_timeout(400)

        # Some PrimeNG configurations close
        # the dropdown after an option click.
        if not options.first.is_visible():
            dropdown.click()
            options.first.wait_for(
                state="visible",
                timeout=10000
            )

    else:
        raise RuntimeError(
            "Too many ship selection changes."
        )

    # Recheck whether target is already selected.
    selected = dropdown.inner_text().strip().upper()

    if selected != ship_name:
        matches = options.filter(
            has_text=ship_name
        )

        matches.first.wait_for(
            state="visible",
            timeout=15000
        )

        exact_matches = [
            item
            for item in matches.all()
            if item.inner_text().strip().upper()
            == ship_name
        ]

        if len(exact_matches) != 1:
            raise RuntimeError(
                "Expected exactly one matching ship."
            )

        exact_matches[0].click(timeout=10000)

    page.keyboard.press("Escape")
    page.wait_for_timeout(700)

    selected = dropdown.inner_text().strip().upper()

    if selected != ship_name:
        raise RuntimeError(
            "Ship selection mismatch: " + selected
        )

    print(
        "Ship selected:",
        selected,
        flush=True
    )

# ==========================================
# DATE SELECTION
# ==========================================

def set_dates(page, start, end):
    print("Setting dates...", flush=True)

    fields = page.locator(
        'input[class*="ng-tns-c19"]'
    )

    if fields.count() != 2:
        raise RuntimeError(
            "Expected exactly two date fields."
        )

    values = [
        start.strftime("%m/%d/%Y"),
        end.strftime("%m/%d/%Y")
    ]

    for index, value in enumerate(values):
        field = fields.nth(index)

        field.click()

        field.press("ControlOrMeta+A")

        field.press_sequentially(
            value,
            delay=80
        )

        field.press("Enter")
        field.press("Tab")

        page.wait_for_timeout(500)

        actual = field.input_value()

        if actual != value:
            raise RuntimeError(
                f"Date {index} rejected: "
                f"{actual} instead of {value}"
            )

    print("Start:", values[0], flush=True)
    print("End:", values[1], flush=True)
    print("Dates accepted.", flush=True)

    return values

# ==========================================
# API RESPONSE VALIDATION
# ==========================================

def is_inventory_response(response):
    return (
        urlparse(response.url).path.lower()
        == "/ccr/api/getrequestorinventorydetails"
    )

def extract_inventory(
    response,
    start,
    end,
    expected_id
):
    if response.status != 200:
        return None

    query = parse_qs(
        urlparse(response.url).query
    )

    ship_id = query.get(
        "shipNumber", [""]
    )[0]

    api_start = query_date(
        query.get("startDate", [""])[0]
    )

    api_end = query_date(
        query.get("endDate", [""])[0]
    )

    if not ship_id:
        return None

    if expected_id is not None:
        if ship_id != expected_id:
            return None

    if api_start is None or api_end is None:
        return None

    if api_start > start or api_end < end:
        return None

    payload = response.json()

    records = payload.get("data")

    if not isinstance(records, list):
        return None

    rows = [
        row for row in records
        if isinstance(row, dict)
        and str(row.get("shipNumber")) == ship_id
        and not is_guest(row)
        and not is_standby(row)
    ]

    if not rows:
        raise RuntimeError(
            "No crew cabin records returned."
        )

    return {
        "ship_id": ship_id,
        "api_start": api_start,
        "api_end": api_end,
        "rows": rows
    }

# ==========================================
# RESULT
# ==========================================

def print_result(
    ship_name,
    ship_id,
    start,
    end,
    double,
    single,
    counts
):
    beds = double * 2 + single

    print("\n" + "=" * 55)
    print("CARNIVAL CREW CABIN AVAILABILITY")
    print("=" * 55)

    print("SHIP:", ship_name)
    print("SHIP ID:", ship_id)
    print("FROM:", start)
    print("TO:", end)

    print("\nAVAILABILITY")
    print("-" * 55)

    print("DOUBLE CANDIDATES:", double)
    print("SINGLE CANDIDATES:", single)
    print("ESTIMATED CREW BEDS:", beds)

    print("\nDETAILS")
    print("-" * 55)

    print(
        "Double unknown included:",
        counts["DOUBLE", "UNKNOWN"]
    )

    print(
        "Single unknown included:",
        counts["SINGLE", "UNKNOWN"]
    )

    print("\nRECOMMENDATION")
    print("-" * 55)

    if double > 0:
        print("DOUBLE CABIN CANDIDATE FOUND")

    elif single > 0:
        print("SINGLE CABIN CANDIDATE FOUND")

    else:
        print("NO CREW CABIN CANDIDATE FOUND")

    print("\nGuest cabins: EXCLUDED")
    print("Standby: EXCLUDED")

    print("\nPre-check only.")
    print("US team confirmation required.")

    print("=" * 55 + "\n", flush=True)

# ==========================================
# MAIN
# ==========================================

def main():
    print("\n" + "=" * 55)
    print("CARNIVAL AUTOMATED CABIN CHECKER v1.2")
    print("=" * 55)

    ship_name, expected_id = select_ship()

    start = ask_date("Start date")
    end = ask_date("Checkout date")

    while end <= start:
        print("Checkout must be after start.")
        end = ask_date("Checkout date")

    print("\nChecking availability...")
    print("Browser: HEADLESS", flush=True)

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            PROFILE,
            channel="msedge",
            headless=True
        )

        try:
            page = (
                context.pages[0]
                if context.pages
                else context.new_page()
            )

            page.goto(
                URL,
                wait_until="domcontentloaded",
                timeout=60000
            )

            page.locator(
                ".p-multiselect"
            ).wait_for(
                state="visible",
                timeout=30000
            )

            # STEP 1: SHIP
            set_ship(page, ship_name)

            # STEP 2: DATES
            date_values = set_dates(
                page,
                start,
                end
            )

            # STEP 3: NETWORK MONITORING
            responses = []

            def on_response(response):
                if is_inventory_response(response):
                    responses.append(response)

            context.on("response", on_response)

            # STEP 4: SUBMIT
            print(
                "Submitting inventory search...",
                flush=True
            )

            page.get_by_role(
                "button",
                name="Submit",
                exact=True
            ).click(timeout=15000)

            # STEP 5: DATE VALIDATION
            fields = page.locator(
                'input[class*="ng-tns-c19"]'
            )

            actual_dates = [
                fields.nth(0).input_value(),
                fields.nth(1).input_value()
            ]

            if actual_dates != date_values:
                raise RuntimeError(
                    "Dates changed after Submit."
                )

            # STEP 6: WAIT FOR API
            print(
                "Waiting for Carnival API...",
                flush=True
            )

            inventory = None
            checked = set()

            for attempt in range(60):
                page.wait_for_timeout(500)

                for response in list(responses):
                    key = id(response)

                    if key in checked:
                        continue

                    checked.add(key)

                    try:
                        result = extract_inventory(
                            response,
                            start,
                            end,
                            expected_id
                        )

                        if result is not None:
                            inventory = result
                            break

                    except Exception as exc:
                        print(
                            "Response warning:",
                            type(exc).__name__,
                            flush=True
                        )

                if inventory is not None:
                    break

            if inventory is None:
                raise RuntimeError(
                    "No matching inventory response "
                    "received after Submit."
                )

            # STEP 7: CALCULATE
            double, single, counts = (
                calculate_availability(
                    inventory["rows"],
                    start,
                    end
                )
            )

            print(
                "API response received.",
                flush=True
            )

            print(
                "API coverage:",
                inventory["api_start"],
                "to",
                inventory["api_end"]
            )

            # STEP 8: PRINT RESULT
            print_result(
                ship_name,
                inventory["ship_id"],
                start,
                end,
                double,
                single,
                counts
            )

        except Exception as exc:
            print(
                "\nCHECK FAILED:",
                type(exc).__name__,
                str(exc),
                flush=True
            )

            print("No availability result reported.")

        finally:
            context.close()

if __name__ == "__main__":
    main()