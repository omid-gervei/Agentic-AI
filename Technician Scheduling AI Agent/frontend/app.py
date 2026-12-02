"""Technician Scheduling AI Agent — local single-user prototype frontend.

Run alongside agent.py. Live checks require separately configured and authorised backend access.
"""
import json
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from langchain_core.messages import HumanMessage
from langgraph.graph.message import add_messages
from agent import agent

ROOT = Path(__file__).resolve().parent
app = FastAPI(title="Technician Scheduling AI Agent")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

# Prototype sessions exist only in RAM; no shared account or persistent chats.
sessions: dict[str, list] = {}
engine_lock = threading.Lock()  # One Playwright persistent profile at a time.


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=3000)


@app.get("/")
def home():
    return FileResponse(ROOT / "static" / "index.html")


@app.post("/api/session")
def new_session():
    session_id = str(uuid.uuid4())
    sessions[session_id] = []
    return {"session_id": session_id}


@app.post("/api/chat")
def chat(request: ChatRequest):
    if request.session_id not in sessions:
        raise HTTPException(status_code=404, detail="Chat session expired. Start a new chat.")

    def emit(kind: str, **fields):
        return json.dumps({"type": kind, **fields}, ensure_ascii=False) + "\n"

    def generate():
        if not engine_lock.acquire(blocking=False):
            yield emit("error", message="The local agent is busy with another search. Please retry.")
            return

        history = sessions[request.session_id]
        history = add_messages(history, [HumanMessage(content=request.message)])
        emitted_text = False
        try:
            yield emit("status", message="Understanding your request…")
            events = agent.stream(
                {"messages": history},
                stream_mode=["messages", "updates"],
                config={"recursion_limit": 10},
            )
            for mode, data in events:
                if mode == "messages":
                    chunk, metadata = data
                    if metadata.get("langgraph_node") != "agent":
                        continue
                    content = getattr(chunk, "content", None)
                    if isinstance(content, str) and content:
                        emitted_text = True
                        yield emit("text", value=content)
                elif mode == "updates":
                    for node, update in data.items():
                        if not isinstance(update, dict):
                            continue
                        new_messages = update.get("messages", [])
                        if new_messages:
                            history = add_messages(history, new_messages)
                        if node == "agent":
                            for m in new_messages:
                                offer = getattr(m, "additional_kwargs", {}).get("port_offer")
                                if isinstance(offer, dict):
                                    allowed = offer.get("available_ports", [])
                                    if isinstance(allowed, list):
                                        yield emit("port_offer", ports=[
                                            p for p in allowed if isinstance(p, str)
                                        ])
                        if node == "tools":
                            for m in new_messages:
                                name = getattr(m, "name", "")
                                if name not in ("check_itinerary", "check_cabin_availability"):
                                    continue
                                try:
                                    payload = json.loads(m.content)
                                except (json.JSONDecodeError, TypeError, ValueError):
                                    continue
                                if isinstance(payload, dict):
                                    # Show only approved structured fields, never raw HTTP errors or tokens.
                                    if name == "check_itinerary":
                                        safe = {
                                            "ship": payload.get("ship"),
                                            "options": payload.get("options", []),
                                            "nearby_search_used": payload.get("nearby_search_used", False),
                                            "preferred_start": payload.get("preferred_start"),
                                            "preferred_end": payload.get("preferred_end"),
                                            "status": payload.get("status"),
                                            "requested_start": payload.get("requested_start"),
                                            "requested_end": payload.get("requested_end"),
                                            "data_start": payload.get("data_start"),
                                            "data_end": payload.get("data_end"),
                                            "message": payload.get("message"),
                                            "error": payload.get("error"),
                                        }
                                    else:
                                        safe = {k: payload.get(k) for k in (
                                            "ship", "start", "end", "status", "double", "single", "beds", "error", "message"
                                        )}
                                    yield emit("tool", tool=name, result=safe)
            sessions[request.session_id] = history
            if not emitted_text:
                yield emit("status", message="The agent finished without a written reply. Review the tool results above.")
            yield emit("done")
        except Exception as exc:
            # Never surface raw Playwright errors (may include Authorization tokens).
            sessions[request.session_id] = history
            yield emit("error", message=f"Agent request failed ({type(exc).__name__}). Try again.")
        finally:
            engine_lock.release()

    return StreamingResponse(
        generate(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"},
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8501)
