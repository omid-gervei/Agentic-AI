# Public demo itinerary loader. Original agent uses these three exports.
# Ship IDs are preserved for compatibility with the existing agent.


import re
import xml.etree.ElementTree as ET

from datetime import date, timedelta
from pathlib import Path
from zipfile import ZipFile

# ==========================================
# 1. CONFIGURATION
# ==========================================

EXCEL_FILE = (
    Path(__file__).resolve().parent
    / "sample_itinerary.xlsx"
)

SHIP_IDS = {
    "ADVENTURE": "251",
    "ENCOUNTER": "250",
    "LUMINOSA": "238",
    "SPLENDOR": "228",
}

ALLOWED_PORTS = {
    "brisbane, australia",
    "sydney, australia",
    "sydney (white bay), australia",
}

NS = {
    "x": (
        "http://schemas.openxmlformats.org/"
        "spreadsheetml/2006/main"
    )
}


# ==========================================
# 2. READ ONLY 3 EXCEL COLUMNS
# ==========================================

def read_itinerary():

    if not EXCEL_FILE.exists():
        raise FileNotFoundError(
            f"Missing Excel file: {EXCEL_FILE.name}"
        )

    records = []

    with ZipFile(EXCEL_FILE) as workbook:

        shared_strings = []

        if "xl/sharedStrings.xml" in workbook.namelist():

            root = ET.fromstring(
                workbook.read("xl/sharedStrings.xml")
            )

            for si in root.findall("x:si", NS):
                shared_strings.append(
                    "".join(
                        t.text or ""
                        for t in si.findall(".//x:t", NS)
                    )
                )

        root = ET.fromstring(
            workbook.read(
                "xl/worksheets/sheet1.xml"
            )
        )

        for row in root.findall(
            ".//x:sheetData/x:row", NS
        ):

            cells = {}

            for cell in row.findall("x:c", NS):

                reference = cell.get("r", "")

                match = re.match(
                    r"[A-Z]+", reference
                )

                if match is None:
                    continue

                column = match.group()

                # We need only:
                # A = Ship
                # C = Date
                # E = Location
                if column not in ("A", "C", "E"):
                    continue

                value_node = cell.find("x:v", NS)

                value = (
                    value_node.text
                    if value_node is not None
                    else ""
                )

                if cell.get("t") == "s" and value:
                    value = shared_strings[int(value)]

                elif cell.get("t") == "inlineStr":
                    value = "".join(
                        t.text or ""
                        for t in cell.findall(
                            ".//x:t", NS
                        )
                    )

                cells[column] = value

            ship = str(
                cells.get("A") or ""
            ).strip()

            location = str(
                cells.get("E") or ""
            ).strip()

            try:
                excel_day = float(cells["C"])

                day = (
                    date(1899, 12, 30)
                    + timedelta(days=excel_day)
                )

            except (
                KeyError,
                TypeError,
                ValueError,
            ):
                continue

            records.append({
                "ship": ship,
                "date": day,
                "location": location,
            })

    return records


# Read Excel once when the agent starts.
ITINERARY = read_itinerary()

print(
    f"[ITINERARY LOADED: "
    f"{len(ITINERARY)} ROWS]"
)


