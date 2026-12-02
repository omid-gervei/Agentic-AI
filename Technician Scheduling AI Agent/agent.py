
import json
import re
import time
from datetime import date, timedelta

from playwright.sync_api import sync_playwright
from langchain_ollama import ChatOllama
from langchain_core.tools import tool
from langchain_core.messages import (
    HumanMessage, SystemMessage, AIMessage, ToolMessage
)
from langgraph.graph import StateGraph, MessagesState, START
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.graph.message import add_messages


# ==========================================
# EXISTING PROJECT COMPONENTS
# ==========================================

from agent_step2 import ITINERARY, ALLOWED_PORTS, SHIP_IDS
from agent_step3 import prepare_carnival_session, request_cabin_inventory
from capture_inventory import PROFILE, calculate_availability


# ==========================================
# SETTINGS
# ==========================================

MODEL = "qwen3:1.7b"
NEARBY_DAYS = 21
MAX_OPTIONS = 3
PORT_SCAN_DAYS = NEARBY_DAYS  # Scan same +/-21-day horizon already used by the project.
PRIMARY_PORTS = {"Sydney, Australia", "Sydney (White Bay), Australia", "Brisbane, Australia"}
OPTIONAL_PORTS = {"Auckland, New Zealand", "Vila, Vanuatu", "Cairns, Australia",
                  "Melbourne, Australia", "Noumea, New Caledonia"}


def discover_optional_ports(ship, preferred_start, preferred_end):
    """Find actual optional port visits in Excel; no network/API requests."""
    first = date.fromisoformat(preferred_start) - timedelta(days=PORT_SCAN_DAYS)
    last = date.fromisoformat(preferred_end) + timedelta(days=PORT_SCAN_DAYS)
    return sorted({
        row["location"] for row in ITINERARY
        if normalize_ship(row["ship"]) == normalize_ship(ship)
        and first <= row["date"] <= last
        and row["location"] in OPTIONAL_PORTS
    })


def awaiting_port_choice(messages):
    """Read the last unanswered offer from message history (per chat session)."""
    for msg in reversed(messages):
        if isinstance(msg, ToolMessage) and msg.name == "check_itinerary":
            return None
        if isinstance(msg, AIMessage):
            offered = msg.additional_kwargs.get("port_offer")
            if offered:
                return offered
    return None


def interpret_port_choice(text, available):
    """Return selected ports or None if the answer is not a clear choice."""
    lower = text.lower().strip()
    if re.fullmatch(r"(?:no|none|no thanks|no thank you|skip|primary only|just primary)[.! ]*", lower):
        return []
    mentioned = [p for p in available if p.split(",")[0].lower() in lower]
    if mentioned:
        return mentioned
    if re.fullmatch(r"(?:yes|yeah|sure|all|all of them|include all|yes please)[.! ]*", lower):
        return available
    return None


def tool_call(name, args):
    """Create a real LangGraph tool call without asking the model to copy dates."""
    return AIMessage(content="", tool_calls=[{
        "name": name, "args": args, "id": "approved_ports_itinerary", "type": "tool_call"
    }])


def normalize_ship(name):
    return name.upper().replace("CARNIVAL ", "").strip()


# ==========================================
# TOOL 1: ITINERARY
# ==========================================

@tool
def check_itinerary(
    ship_name: str,
    preferred_start: str,
    preferred_end: str,
    duration_days: int,
    additional_ports: list[str] | None = None,
) -> str:
    """
    Find real embarkation and disembarkation
    options using the ship itinerary spreadsheet.

    Supported ships:
    Adventure, Encounter, Luminosa, Splendor.

    preferred_start: YYYY-MM-DD
    preferred_end: YYYY-MM-DD

    The AI interprets natural language dates
    using few-shot examples before calling
    this tool.

    duration_days: Minimum onboard duration.

    If no suitable dates exist inside the
    preferred range, search nearby automatically.

    additional_ports: optional ports approved by the user for this mission.
    Only approved ports are considered alongside Sydney and Brisbane.
    This tool does not check cabin availability.
    """

    print("\n[TOOL CALLED: check_itinerary]", flush=True)

    ship = normalize_ship(ship_name)

    try:
        start = date.fromisoformat(preferred_start)
        end = date.fromisoformat(preferred_end)

        if ship not in SHIP_IDS or end < start:
            return json.dumps({"error": "Invalid ship or dates"})

        if duration_days < 1:
            return json.dumps({"error": "Invalid duration"})

    except (ValueError, TypeError):
        return json.dumps({"error": "Invalid date format"})

    # The Excel itinerary is authoritative for its coverage period.
    ship_dates = [
        row["date"] for row in ITINERARY
        if normalize_ship(row["ship"]) == ship
    ]
    if ship_dates and (end < min(ship_dates) or start > max(ship_dates)):
        return json.dumps({
            "ship": ship,
            "status": "OUTSIDE_ITINERARY_RANGE",
            "requested_start": start.isoformat(),
            "requested_end": end.isoformat(),
            "data_start": min(ship_dates).isoformat(),
            "data_end": max(ship_dates).isoformat(),
            "options": [],
            "cabins_checked": False,
            "message": "This request is outside the Excel itinerary coverage; it does not mean no cabins exist."
        })

    print("Ship:", ship)
    print("Preferred:", start, "to", end)
    print("Minimum duration:", duration_days)

    approved = set(additional_ports or []) & OPTIONAL_PORTS
    permitted = PRIMARY_PORTS | approved
    visits = sorted(
        [
            row for row in ITINERARY
            if normalize_ship(row["ship"]) == ship
            and row["location"] in permitted
        ],
        key=lambda row: row["date"],
    )

    def find_options(search_start, search_end, strict):
        options = []

        for boarding in visits:
            board_date = boarding["date"]

            if not search_start <= board_date <= search_end:
                continue

            earliest_exit = (
                board_date + timedelta(days=duration_days)
            )

            exits = [
                row for row in visits
                if row["date"] >= earliest_exit
                and (not strict or row["date"] <= end)
            ]

            if not exits:
                continue

            disembark = exits[0]
            exit_date = disembark["date"]

            if start <= board_date <= end:
                distance = 0
            elif board_date < start:
                distance = (start - board_date).days
            else:
                distance = (board_date - end).days

            options.append({
                "embarkation": board_date.isoformat(),
                "embarkation_port": boarding["location"],
                "disembarkation": exit_date.isoformat(),
                "disembarkation_port": disembark["location"],
                "onboard_days": (exit_date - board_date).days,
                "_distance": distance,
            })

        options.sort(
            key=lambda x: (x["_distance"], x["embarkation"])
        )

        return [
            {k: v for k, v in item.items() if k != "_distance"}
            for item in options[:MAX_OPTIONS]
        ]

    options = find_options(start, end, strict=True)
    nearby_used = False

    if not options:
        options = find_options(
            start - timedelta(days=NEARBY_DAYS),
            end + timedelta(days=NEARBY_DAYS),
            strict=False,
        )
        nearby_used = True

    print("Nearby search:", nearby_used)
    print("Options found:", len(options))

    return json.dumps({
        "ship": ship,
        "preferred_start": start.isoformat(),
        "preferred_end": end.isoformat(),
        "nearby_search_used": nearby_used,
        "approved_additional_ports": sorted(approved),
        "options": options,
        "cabins_checked": False,
        "message": (
            "Show every option with embarkation, "
            "disembarkation, both ports, and duration. "
            "If alternatives were used, explain this. "
            "Ask which option the user wants checked "
            "for cabin availability."
        ),
    })


# ==========================================
# TOOL 2: LIVE CABIN AVAILABILITY
# ==========================================

@tool
def check_cabin_availability(
    ship_name: str,
    start_date: str,
    end_date: str,
) -> str:
    """
    Check live crew cabin availability.

    Use after the user selects an itinerary
    option or explicitly provides confirmed
    boarding and checkout dates.

    Supported ships:
    Adventure, Encounter, Luminosa, Splendor.

    start_date: YYYY-MM-DD
    end_date: YYYY-MM-DD

    Read-only. Never creates a reservation.
    """

    print(
        "\n[TOOL CALLED: check_cabin_availability]",
        flush=True,
    )

    try:
        ship = normalize_ship(ship_name)

        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)

        if ship not in SHIP_IDS or end <= start:
            return json.dumps({
                "error": "Invalid ship or dates"
            })

        print("Ship:", ship)
        print("From:", start)
        print("To:", end)

        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                PROFILE,
                channel="msedge",
                headless=True,
            )

            credentials = None

            try:
                # =================================
                # DIAGNOSTIC MESSAGES
                # =================================

                print(
                    "[STEP 1] Preparing authenticated session",
                    flush=True,
                )

                credentials = prepare_carnival_session(
                    context
                )

                print(
                    "[STEP 2] Session ready",
                    flush=True,
                )

                print(
                    "[STEP 3] Requesting live inventory",
                    flush=True,
                )

                rows = request_cabin_inventory(
                    context,
                    credentials,
                    SHIP_IDS[ship],
                    start,
                    end,
                )

                print(
                    "[STEP 4] Inventory received",
                    flush=True,
                )

                # Original verified cabin calculation.
                double, single, _ = calculate_availability(
                    rows, start, end
                )

            finally:
                if credentials is not None:
                    credentials["authorization"] = None

                context.close()

        beds = double * 2 + single

        print(
            "[LIVE RESULT]",
            "Double:", double,
            "Single:", single,
            "Beds:", beds,
            flush=True,
        )

        return json.dumps({
            "status": "PRE_CHECK",
            "ship": ship,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "double": double,
            "single": single,
            "beds": beds,
            "reservation_created": False,
            "us_confirmation_required": True,
        })

    except Exception as error:
        # Do not print raw authentication errors.
        print(
            "[LIVE CHECK FAILED]",
            type(error).__name__,
            flush=True,
        )

        return json.dumps({
            "status": "CHECK_FAILED",
            "message": "Live availability could not be verified",
        })


# ==========================================
# OLLAMA + LANGGRAPH
# ==========================================

tools = [check_itinerary, check_cabin_availability]

llm = ChatOllama(
    model=MODEL,
    temperature=0,
    base_url="http://127.0.0.1:11434",
    keep_alive="30m",
)

llm_with_tools = llm.bind_tools(tools)


# ==========================================
# SYSTEM PROMPT + FEW-SHOT EXAMPLES
# ==========================================

SYSTEM_PROMPT = """
You are a Technician Scheduling AI Agent.

You help users plan technician visits using
real ship itineraries and live cabin availability.

Supported ships:
Adventure, Encounter, Luminosa, Splendor.
Short ship names are valid.

Understand natural language requests and
choose the appropriate tool yourself.

For a NEW scheduling request, interpret the user's ship, preferred
start/end and minimum duration as usual. The application scans Excel
for optional ports BEFORE producing itinerary suggestions.
If optional stops exist, ask the user which to include, and wait.
Never present the three itinerary options before that choice.
After the choice, use check_itinerary with only the approved optional
ports plus the primary ports (Sydney, Sydney White Bay, Brisbane).
If no optional stops exist, use check_itinerary normally.

When the user selects an itinerary option,
use check_cabin_availability for its exact dates.

Ask naturally if essential information is missing.

Dates passed to tools must use YYYY-MM-DD.
If the year is missing and cannot be established
from conversation, ask for the year.

Use the following examples to understand
flexible scheduling requests. These show how to interpret dates;
optional-port discovery/confirmation happens before the itinerary
call when relevant.

EXAMPLE 1 - FLEXIBLE MONTH

User:
I want to send 3 technicians to Luminosa in
November 2027 for 14 days. Give me suggestions.

Tool:
check_itinerary(
  ship_name="Luminosa",
  preferred_start="2027-11-01",
  preferred_end="2027-11-15",
  duration_days=14
)

Meaning:
Start by looking at the first half of November.
If there are no suitable options, nearby dates
can be suggested. Actual boarding and checkout
must come from the itinerary tool.

EXAMPLE 2 - EARLY MONTH

User:
I need 2 technicians on Adventure in
early November 2027 for 10 days.

Tool:
check_itinerary(
  ship_name="Adventure",
  preferred_start="2027-11-01",
  preferred_end="2027-11-10",
  duration_days=10
)

Meaning:
Prioritise early November.
Late October is acceptable as a nearby
alternative if the itinerary supports it.

EXAMPLE 3 - SPECIFIC DATE RANGE

User:
Send 3 technicians to Encounter between
3 and 20 March 2027 for at least 14 days.

Tool:
check_itinerary(
  ship_name="Encounter",
  preferred_start="2027-03-03",
  preferred_end="2027-03-20",
  duration_days=14
)

Meaning:
Prioritise the requested range.
If it cannot accommodate the minimum stay,
show nearby alternatives.

EXAMPLE 4 - MID MONTH

User:
Find a 7-day visit to Splendor around
mid-April 2027.

Tool:
check_itinerary(
  ship_name="Splendor",
  preferred_start="2027-04-10",
  preferred_end="2027-04-20",
  duration_days=7
)

Meaning:
Mid-month is an approximate preference.
Nearby dates can also be considered.

EXAMPLE 5 - FOLLOW-UP

Previous conversation:
The user asked for Adventure in early
November 2027 for 10 days.

User:
What if we move the visit one week earlier?

Tool:
check_itinerary(
  ship_name="Adventure",
  preferred_start="2027-10-25",
  preferred_end="2027-11-03",
  duration_days=10
)

Meaning:
Keep the same ship and minimum duration.
Move only the preferred period.

IMPORTANT RULES:

The model interprets user preferences.
The itinerary tool returns actual port dates.
Never invent ship locations or available cabins.

Show each itinerary option with:
- Embarkation date
- Embarkation port
- Disembarkation date
- Disembarkation port
- Onboard duration in days

If nearby alternatives are returned,
explain that they differ from the preference.

Ask which itinerary option the user wants
checked for cabin availability.

Remember earlier options so that requests
like "check the second option" work.

Always preserve the active ship, technician count,
minimum duration and preferred period until the
user explicitly changes them. A numbered reply
means the matching option in the latest itinerary.
For an availability request, call
check_cabin_availability for the exact selected dates.
Never copy availability from another date or claim
zero beds when the check was not made or failed.
Do not report any cabin counts without a successful
availability tool result for that exact date range.
If the itinerary dates are outside Excel coverage,
explain the coverage period, not "no cabins".
Never invent a different technician count.

For cabin capacity:
One Double cabin = 2 candidate beds.
One Single cabin = 1 candidate bed.

If candidate beds are sufficient for the
technicians, report sufficient provisional
capacity. Otherwise report insufficient
candidate capacity.

Always report actual Double and Single counts.

You are a read-only planning agent.
Never create or suggest making reservations.
US team confirmation is required.

Keep answers conversational and concise.
"""


# ==========================================
# LANGGRAPH
# ==========================================

# ==========================================
# FOLLOW-UP CONTEXT AND VERIFIED ANSWERS
# ==========================================

def conversation_context(messages):
    """Rebuild active mission/options from actual conversation history."""
    mission = {"ship": None, "technicians": None, "duration_days": None,
               "preferred_start": None, "preferred_end": None}
    options = []

    for msg in messages:
        if isinstance(msg, HumanMessage) and isinstance(msg.content, str):
            text = msg.content
            ship = re.search(r"\b(?:Carnival\s+)?(Adventure|Encounter|Luminosa|Splendor)\b", text, re.I)
            count = re.search(r"\b(\d+)\s*(?:techs?|technicians?)\b", text, re.I)
            duration = re.search(r"\b(\d+)\s*[- ]?\s*days?\b", text, re.I)
            if ship:
                mission["ship"] = normalize_ship(ship.group(1))
            if count:
                mission["technicians"] = int(count.group(1))
            if duration:
                mission["duration_days"] = int(duration.group(1))

        elif isinstance(msg, AIMessage):
            for call in msg.tool_calls or []:
                if call.get("name") == "check_itinerary":
                    args = call.get("args", {})
                    mission["ship"] = normalize_ship(args.get("ship_name", "")) or mission["ship"]
                    for key in ("preferred_start", "preferred_end", "duration_days"):
                        if args.get(key) is not None:
                            mission[key] = args[key]

        elif isinstance(msg, ToolMessage) and msg.name == "check_itinerary":
            try:
                result = json.loads(msg.content)
            except (ValueError, TypeError):
                continue
            if isinstance(result, dict) and "options" in result:
                options = result["options"]
                mission["ship"] = result.get("ship") or mission["ship"]
                for key in ("preferred_start", "preferred_end"):
                    mission[key] = result.get(key) or mission[key]

    return mission, options


def selected_option(text, options):
    """Resolve numbered choices and dates against real itinerary results."""
    if not options:
        return None
    lower = text.lower().strip()
    numeric = re.fullmatch(r"(?:option\s*)?([1-9])(?:\s*[.)])?", lower)
    ordinal = re.search(r"\b(?:option\s*)?(first|second|third|1st|2nd|3rd)\s*(?:option|one)?\b", lower)
    index = None
    if numeric:
        index = int(numeric.group(1)) - 1
    elif ordinal:
        index = {"first": 0, "1st": 0, "second": 1, "2nd": 1,
                 "third": 2, "3rd": 2}[ordinal.group(1)]
    if index is not None:
        return options[index] if index < len(options) else None

    # E.g. "check availability in March 22 – April 8" or ISO dates.
    compact = re.sub(r"[^a-z0-9]+", " ", lower).strip()
    if not re.search(r"\b(check|availability|cabin|tool)\b", lower):
        return None
    for option in options:
        start = date.fromisoformat(option["embarkation"])
        end = date.fromisoformat(option["disembarkation"])
        first = f"{start.strftime('%B').lower()} {start.day}"
        last = f"{end.strftime('%B').lower()} {end.day}"
        if (option["embarkation"] in lower and option["disembarkation"] in lower) or (first in compact and last in compact):
            return option
    return None


def recent_verified_inventory(messages):
    """Only results obtained after the latest user request count as fresh."""
    last_user = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=-1)
    for msg in reversed(messages[last_user + 1:]):
        if isinstance(msg, ToolMessage) and msg.name == "check_cabin_availability":
            try:
                result = json.loads(msg.content)
                if isinstance(result, dict):
                    return result
            except (ValueError, TypeError):
                pass
    return None


def call_agent(state: MessagesState):
    history = state["messages"]
    mission, options = conversation_context(history)
    current = next((m.content for m in reversed(history)
                    if isinstance(m, HumanMessage)), "")
    current = current if isinstance(current, str) else ""
    latest = history[-1]

    # A user answering our pending port question chooses ports BEFORE itinerary.
    if isinstance(latest, HumanMessage):
        offer = awaiting_port_choice(history[:-1])
        if offer:
            selected = interpret_port_choice(current, offer["available_ports"])
            if selected is not None:
                args = dict(offer["itinerary_args"])
                args["additional_ports"] = selected
                return {"messages": [tool_call("check_itinerary", args)]}
            # A completely new ship request is not an answer to the old offer.
            if not re.search(r"\b(?:Adventure|Encounter|Luminosa|Splendor)\b", current, re.I):
                return {"messages": [AIMessage(content=(
                    "Please choose from: " + ", ".join(offer["available_ports"]) +
                    ". You can say 'all' or 'no' to use Sydney/Brisbane only."
                ), additional_kwargs={"port_offer": offer})]}

    # Route references to actual itinerary options directly; no LLM guess.
    if isinstance(latest, HumanMessage):
        chosen = selected_option(current, options)
        if chosen is not None and mission["ship"]:
            return {"messages": [AIMessage(content="", tool_calls=[{
                "name": "check_cabin_availability",
                "args": {"ship_name": mission["ship"],
                         "start_date": chosen["embarkation"],
                         "end_date": chosen["disembarkation"]},
                "id": "selected_option_check",
                "type": "tool_call"
            }])]}

    # Once checked, use tool JSON verbatim rather than letting Qwen invent counts.
    verified = recent_verified_inventory(history)
    if isinstance(latest, ToolMessage) and latest.name == "check_cabin_availability":
        if verified and verified.get("status") == "PRE_CHECK":
            beds = verified["beds"]
            count = mission["technicians"]
            comparison = (f"For {count} technicians: " +
                          ("sufficient candidate capacity" if beds >= count else "insufficient candidate capacity") + ".") if count is not None else "Technician count has not been specified."
            content = (f"Verified cabin availability pre-check for {verified['ship']} "
                       f"({verified['start']} to {verified['end']}): "
                       f"{verified['double']} Double, {verified['single']} Single, "
                       f"{beds} candidate beds. {comparison} "
                       "Read-only check; US team confirmation is required.")
        else:
            content = "Live cabin availability could not be verified. Not checked; no cabin count can be reported."
        return {"messages": [AIMessage(content=content)]}

    facts = ("\nACTIVE MISSION (known facts, do not change unless user changes them): "
             + json.dumps(mission) + "\n")
    if options:
        facts += "LATEST REAL ITINERARY OPTIONS: " + json.dumps(options) + "\n"
    messages = [SystemMessage(content=SYSTEM_PROMPT + facts)] + history
    response = llm_with_tools.invoke(messages)

    # Intercept proposed itinerary call: discover optional ports before any
    # options are generated. No extra LLM call or API request is needed.
    if isinstance(latest, HumanMessage):
        for call in response.tool_calls or []:
            if call.get("name") != "check_itinerary":
                continue
            args = call.get("args", {})
            try:
                ship = normalize_ship(args["ship_name"])
                begin, finish = args["preferred_start"], args["preferred_end"]
                # Do not offer ports when the requested interval is outside Excel.
                dates = [r["date"] for r in ITINERARY if normalize_ship(r["ship"]) == ship]
                if not dates or date.fromisoformat(finish) < min(dates) or date.fromisoformat(begin) > max(dates):
                    break
                available = discover_optional_ports(ship, begin, finish)
            except (KeyError, TypeError, ValueError):
                break
            if available:
                offer = {"available_ports": available, "itinerary_args": {
                    "ship_name": ship, "preferred_start": begin,
                    "preferred_end": finish, "duration_days": args["duration_days"]
                }}
                return {"messages": [AIMessage(
                    content=(f"The itinerary for {ship.title()} shows stops at "
                             + ", ".join(available)
                             + f" between {begin} and {finish} (plus {PORT_SCAN_DAYS} days before/after). "
                             + "Would you like any of these added as possible embarkation "
                             + "and disembarkation ports? Reply with names, 'all', or 'no'. "
                             + "These are scheduled stops, not confirmed crew-boarding approvals."),
                    additional_kwargs={"port_offer": offer}
                )]}
            break

    # If Qwen fails to call a tool, never surface fabricated availability.
    if not response.tool_calls:
        checks_requested = bool(re.search(r"\b(availability|cabins?|beds?)\b", current, re.I)) or bool(
            re.search(r"\bcheck\b", current, re.I) and options
        )
        mentions_counts = bool(re.search(r"\b\d+\s*(?:beds?|cabins?)\b|\b(?:double|single)\s*[:=]?\s*\d+", str(response.content), re.I))
        if (checks_requested or mentions_counts) and verified is None:
            return {"messages": [AIMessage(content=(
                "Cabin availability has not been checked for this request. "
                "Please select an itinerary option or provide exact embarkation "
                "and disembarkation dates to run the live check."
            ))]}
    return {"messages": [response]}


builder = StateGraph(MessagesState)

builder.add_node("agent", call_agent)
builder.add_node("tools", ToolNode(tools))

builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", tools_condition)
builder.add_edge("tools", "agent")

agent = builder.compile()


# ==========================================
# INTERACTIVE CHAT
# ==========================================

def main():
    print("=" * 50)
    print("TECHNICIAN SCHEDULING AI AGENT - FEW-SHOT VERSION")
    print("=" * 50)
    print("Type exit to stop.\n")

    history = []

    while True:
        question = input("YOU: ").strip()

        if question.lower() in ("exit", "quit"):
            break

        if not question:
            continue

        started = time.perf_counter()
        showing_answer = False

        print("\n[Agent processing...]", flush=True)

        try:
            events = agent.stream(
                {
                    "messages": history + [
                        HumanMessage(content=question)
                    ]
                },
                stream_mode=["messages", "updates"],
                config={"recursion_limit": 10},
            )

            for mode, data in events:

                if mode == "messages":
                    chunk, metadata = data

                    if metadata.get("langgraph_node") != "agent":
                        continue

                    content = chunk.content

                    if not isinstance(content, str) or not content:
                        continue

                    if not showing_answer:
                        print("\nAGENT: ", end="", flush=True)
                        showing_answer = True

                    print(content, end="", flush=True)

                elif mode == "updates":
                    for node, update in data.items():
                        if not isinstance(update, dict):
                            continue

                        messages = update.get("messages", [])

                        if messages:
                            history = add_messages(history, messages)

                        if node == "tools":
                            showing_answer = False

            elapsed = time.perf_counter() - started

            print(f"\n\n[Total time: {elapsed:.1f}s]\n")

        except Exception as error:
            print(
                "\n[AGENT ERROR]",
                type(error).__name__,
                "\n",
            )


if __name__ == "__main__":
    main()
