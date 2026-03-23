"""
Chat UI server — FastAPI + SSE.

POST /run   { "task": "log in as standard_user and add backpack to cart" }
POST /stop  kills the running agent
GET  /      serves index.html
GET  /stream  SSE stream of agent output lines
"""
import asyncio
import sys
import os
from pathlib import Path
from datetime import datetime

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

sys.path.insert(0, "/app")
from agent import runner as pixel_agent

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# Shared state
_log_lines: list[str] = []
_agent_task: asyncio.Task | None = None
_running = False


def _on_line(line: str):
    _log_lines.append(line)


@app.get("/", response_class=HTMLResponse)
async def index():
    html = (Path(__file__).parent / "index.html").read_text()
    return HTMLResponse(html)


@app.post("/run")
async def run_task(body: dict):
    global _agent_task, _running, _log_lines

    if _running:
        return JSONResponse({"error": "Agent already running"}, status_code=409)

    task = body.get("task", "").strip()
    if not task:
        return JSONResponse({"error": "task is required"}, status_code=400)

    _log_lines = []
    _running = True
    pixel_agent.set_stream(_on_line)

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")

    async def _run():
        global _running
        try:
            await pixel_agent.run(task, run_id)
        finally:
            _running = False

    _agent_task = asyncio.create_task(_run())
    return JSONResponse({"status": "started", "run_id": run_id})


@app.post("/stop")
async def stop_task():
    global _agent_task, _running
    if _agent_task and not _agent_task.done():
        _agent_task.cancel()
    _running = False
    _log_lines.append("  🛑 Agent stopped by user.")
    return JSONResponse({"status": "stopped"})


@app.get("/stream")
async def stream():
    """SSE endpoint — pushes log lines to the browser as they arrive."""
    async def event_gen():
        sent = 0
        while True:
            if sent < len(_log_lines):
                for line in _log_lines[sent:]:
                    yield f"data: {line}\n\n"
                sent = len(_log_lines)
            await asyncio.sleep(0.2)

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@app.get("/status")
async def status():
    return JSONResponse({"running": _running, "lines": len(_log_lines)})


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8080, log_level="warning")
