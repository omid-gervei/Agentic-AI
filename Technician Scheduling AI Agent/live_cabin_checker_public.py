
import os
from datetime import datetime, timedelta
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

from capture_inventory import (
    PROFILE,
    URL,
    select_ship,
    ask_date,
    is_guest,
    is_standby,
    calculate_availability
)

API_URL = os.getenv("APP_API_URL", "").strip()

SHIP_IDS = {
    "CARNIVAL ADVENTURE": "251",
    "CARNIVAL ENCOUNTER": "250",
    "CARNIVAL LUMINOSA": "238",
    "CARNIVAL SPLENDOR": "228"
}

# ==========================================
# PERMANENT DATE VALIDATION
# ==========================================

def parse_permanent_date(value):
    if not value:
        return None

    try:
        return datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        ).date()
    except (TypeError, ValueError):
        return None

def permanent_cabin_valid(row, start, end):
    permanent_start = parse_permanent_date(
        row.get("permanentStartDate")
    )

    permanent_end = parse_permanent_date(
        row.get("permanentEndDate")
    )

    # Keep previous behaviour when dates
    # are unavailable.
    if permanent_start is not None:
        if permanent_start > start:
            return False

    # Checkout date is exclusive.
    last_required_day = end - timedelta(days=1)

    if permanent_end is not None:
        if permanent_end < last_required_day:
            return False

    return True

# ==========================================
# LIVE CABIN API
# ==========================================

def get_live_inventory(context, ship_id, start, end):

    if not API_URL or not URL:
        raise RuntimeError("Live API is not configured. Set APP_API_URL and APP_PAGE_URL.")

    target = urlparse(API_URL)
    if target.scheme != "https" or urlparse(URL).scheme != "https":
        raise RuntimeError("Live endpoints must use HTTPS.")
    if target.netloc != urlparse(URL).netloc:
        raise RuntimeError("The application and API endpoints must use the same host.")
    api_path_prefix = target.path.rsplit("/", 1)[0] + "/"

    credentials = {"authorization": None}

    def observe(request):
        parsed = urlparse(request.url)

        if (
            parsed.scheme == "https"
            and parsed.netloc == target.netloc
            and parsed.path.startswith(api_path_prefix)
        ):
            auth = request.headers.get(
                "authorization", ""
            )

            if auth.lower().startswith("bearer "):
                credentials["authorization"] = auth

    context.on("request", observe)

    try:
        page = (
            context.pages[0]
            if context.pages
            else context.new_page()
        )

        print("\nConnecting to application...")

        page.goto(
            URL,
            wait_until="domcontentloaded",
            timeout=60000
        )

        page.wait_for_timeout(7000)

        if not credentials["authorization"]:
            page.reload(
                wait_until="domcontentloaded",
                timeout=60000
            )

            page.wait_for_timeout(7000)

        if not credentials["authorization"]:
            raise RuntimeError(
                "Application authentication unavailable."
            )

        response = context.request.get(
            API_URL,
            params={
                "shipNumber": ship_id,
                "startDate": start.strftime("%m/%d/%Y"),
                "endDate": end.strftime("%m/%d/%Y")
            },
            headers={
                "Authorization": credentials["authorization"],
                "Accept": "application/json"
            },
            timeout=30000
        )

        if response.status != 200:
            raise RuntimeError(
                f"API HTTP {response.status}"
            )

        payload = response.json()

        if not isinstance(payload, dict):
            raise RuntimeError(
                "Invalid API response."
            )

        rows = payload.get("data")

        if not isinstance(rows, list):
            raise RuntimeError(
                "Cabin records not returned."
            )

        # Original filters plus permanent-date check.
        filtered_rows = [
            row
            for row in rows
            if isinstance(row, dict)
            and str(row.get("shipNumber")) == ship_id
            and not is_guest(row)
            and not is_standby(row)
            and permanent_cabin_valid(row, start, end)
        ]

        if not filtered_rows:
            raise RuntimeError(
                "No matching crew cabin records."
            )

        return filtered_rows

    finally:
        credentials["authorization"] = None

# ==========================================
# CLEAN OUTPUT
# ==========================================

def print_result(ship_name, start, end, double, single):

    total_beds = double * 2 + single

    print("\n" + "=" * 50)
    print("CREW CABIN AVAILABILITY")
    print("=" * 50)

    print("SHIP:", ship_name)
    print("FROM:", start.strftime("%d %b %Y"))
    print("TO:", end.strftime("%d %b %Y"))

    print("-" * 50)

    print("DOUBLE CABINS:", double)
    print("SINGLE CABINS:", single)
    print("TOTAL AVAILABLE BEDS:", total_beds)

    print("=" * 50)

# ==========================================
# MAIN
# ==========================================

def main():

    print("\n" + "=" * 50)
    print("LIVE CABIN CHECKER")
    print("=" * 50)

    ship_name, _ = select_ship()
    ship_id = SHIP_IDS.get(ship_name)

    if not ship_id:
        print("Ship ID not found.")
        return

    start = ask_date("Start date")
    end = ask_date("Checkout date")

    while end <= start:
        print("Checkout must be after start.")
        end = ask_date("Checkout date")

    try:
        with sync_playwright() as p:

            context = p.chromium.launch_persistent_context(
                PROFILE,
                channel="msedge",
                headless=True
            )

            try:
                rows = get_live_inventory(
                    context, ship_id, start, end
                )

                # ORIGINAL CALCULATION - UNCHANGED
                double, single, counts = (
                    calculate_availability(
                        rows, start, end
                    )
                )

                print_result(
                    ship_name,
                    start,
                    end,
                    double,
                    single
                )

            finally:
                context.close()

    except Exception as exc:
        print(
            "\nCHECK FAILED:",
            type(exc).__name__
        )
        print("No availability result reported.")

if __name__ == "__main__":
    main()