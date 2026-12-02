"""Optional live inventory connector for the public example.

Configure only approved API endpoints through environment variables.
No endpoints, tokens, or browser profiles are distributed with this repository.
"""

import os
from urllib.parse import urlparse

from capture_inventory import is_guest, is_standby
from live_cabin_checker import permanent_cabin_valid

APP_API_URL = os.getenv("APP_API_URL", "").strip()
APP_PAGE_URL = os.getenv("APP_PAGE_URL", "").strip()
API_TIMEOUT = 120000


def validate_configuration():
    """Fail closed if the optional live integration is not configured."""
    if not APP_API_URL or not APP_PAGE_URL:
        raise RuntimeError("Live API is not configured. Use demo/sample data instead.")
    api = urlparse(APP_API_URL)
    page = urlparse(APP_PAGE_URL)
    if api.scheme != "https" or page.scheme != "https":
        raise RuntimeError("Live endpoints must use HTTPS.")
    if api.netloc != page.netloc:
        raise RuntimeError("Application and API origins must match for this connector.")


# Observe only requests to the exact configured API endpoint.
API_PATH_PREFIX = urlparse(APP_API_URL).path.rsplit("/", 1)[0] + "/"


def prepare_carnival_session(context):
    """
    Open the configured application and observe an existing
    authorised application API request.

    Never print or save the access token.
    """

    validate_configuration()
    credentials = {"authorization": None}

    def observe(request):
        parsed = urlparse(request.url)

        if parsed.scheme != "https":
            return

        if parsed.netloc != urlparse(APP_API_URL).netloc:
            return

        if not parsed.path.startswith(API_PATH_PREFIX):
            return

        value = request.headers.get(
            "authorization",
            "",
        )

        if value.lower().startswith("bearer "):
            credentials["authorization"] = value

    context.on("request", observe)

    page = (
        context.pages[0]
        if context.pages
        else context.new_page()
    )

    print(
        "\n[AUTH] Opening application once...",
        flush=True,
    )

    page.goto(
        APP_PAGE_URL,
        wait_until="domcontentloaded",
        timeout=60000,
    )

    for attempt in range(20):
        if credentials["authorization"]:
            break

        page.wait_for_timeout(500)

    if not credentials["authorization"]:
        print(
            "[AUTH] Refreshing session...",
            flush=True,
        )

        page.reload(
            wait_until="domcontentloaded",
            timeout=60000,
        )

        for attempt in range(20):
            if credentials["authorization"]:
                break

            page.wait_for_timeout(500)

    if not credentials["authorization"]:
        raise RuntimeError(
            "Application SSO authentication unavailable."
        )

    print(
        "[AUTH] Session ready.",
        flush=True,
    )

    return credentials


# ==========================================
# 4. REAL CABIN API
# ==========================================

def request_cabin_inventory(
    context,
    credentials,
    ship_id,
    start,
    end,
):
    """
    One read-only application API request.
    Uses the already authenticated session.
    """

    token = credentials["authorization"]

    if not token:
        raise RuntimeError(
            "Authentication is missing."
        )

    response = context.request.get(
        APP_API_URL,
        params={
            "shipNumber": ship_id,
            "startDate": start.strftime("%m/%d/%Y"),
            "endDate": end.strftime("%m/%d/%Y"),
        },
        headers={
            "Authorization": token,
            "Accept": "application/json",
        },
        timeout=API_TIMEOUT,
    )

    if response.status != 200:
        raise RuntimeError(
            f"Application API HTTP {response.status}"
        )

    payload = response.json()

    if not isinstance(payload, dict):
        raise RuntimeError(
            "Invalid application API response."
        )

    rows = payload.get("data")

    if not isinstance(rows, list):
        raise RuntimeError(
            "Cabin data was not returned."
        )

    # EXACT ORIGINAL GUEST/STANDBY FILTERS
    filtered_rows = [
        row
        for row in rows
        if isinstance(row, dict)
        and str(row.get("shipNumber")) == str(ship_id)
        and not is_guest(row)
        and not is_standby(row)
    ]

    if not filtered_rows:
        raise RuntimeError(
            "No matching crew cabin records."
        )

    # PRESERVE PERMANENT DATE FIX
    return [
        row
        for row in filtered_rows
        if permanent_cabin_valid(
            row,
            start,
            end,
        )
    ]


