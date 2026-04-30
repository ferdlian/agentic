"""
FastAPI Server with WebSocket — Agentic Dev Team Dashboard
Provides REST API + real-time WebSocket updates for the Web UI.
"""

import asyncio
import json
import os
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional
import yaml

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

# ─── App Setup ────────────────────────────────────────────────────────
app = FastAPI(title="Agentic Dev Team", version="1.0.0")

# Static files
static_dir = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# ─── State Management ────────────────────────────────────────────────
projects: dict = {}  # project_id -> project state
active_connections: dict[str, list[WebSocket]] = {}  # project_id -> [websockets]


class ProjectRequest(BaseModel):
    description: str
    project_name: Optional[str] = None
    model: Optional[str] = "gemini/gemini-2.0-flash"
    api_key: Optional[str] = None
    api_base: Optional[str] = None  # Custom OpenAI-compatible host URL


class ConfigVerifyRequest(BaseModel):
    model: str
    api_key: Optional[str] = None
    api_base: Optional[str] = None  # Custom OpenAI-compatible host URL


class ProjectState:
    def __init__(self, project_id: str, description: str, project_name: str, model: str = None, api_key: str = None, api_base: str = None):
        self.id = project_id
        self.description = description
        self.project_name = project_name
        self.model = model
        self.api_key = api_key
        self.api_base = api_base
        self.status = "pending"  # pending, running, waiting_approval, completed, failed
        self.current_phase = None  # analysis, development, qa
        self.phases = {
            "analysis": {"status": "pending", "output": None, "started_at": None, "completed_at": None},
            "development": {"status": "pending", "output": None, "started_at": None, "completed_at": None},
            "qa": {"status": "pending", "output": None, "started_at": None, "completed_at": None},
        }
        self.logs: list[dict] = []
        self.output_dir = os.path.abspath(os.path.join("output", project_name))
        self.created_at = datetime.now().isoformat()
        self.files: list[str] = []

    def to_dict(self):
        return {
            "id": self.id,
            "description": self.description,
            "project_name": self.project_name,
            "model": self.model,
            "status": self.status,
            "current_phase": self.current_phase,
            "phases": self.phases,
            "logs": self.logs[-50:],  # Last 50 logs
            "output_dir": self.output_dir,
            "created_at": self.created_at,
            "files": self.files,
        }


# ─── WebSocket Manager ───────────────────────────────────────────────
async def broadcast(project_id: str, message: dict):
    """Send message to all WebSocket clients for a project."""
    if project_id in active_connections:
        disconnected = []
        for ws in active_connections[project_id]:
            try:
                await ws.send_json(message)
            except Exception:
                disconnected.append(ws)
        for ws in disconnected:
            active_connections[project_id].remove(ws)


def sync_broadcast(project_id: str, event_type: str, data: dict):
    """Synchronous wrapper for broadcasting from CrewAI callbacks.
    
    This is called from the executor thread, so we use
    run_coroutine_threadsafe to properly schedule the broadcast
    on the main event loop.
    """
    message = {"type": event_type, "data": data, "timestamp": datetime.now().isoformat()}

    # Store log
    if project_id in projects:
        projects[project_id].logs.append(message)

    # Try to broadcast via the main event loop
    try:
        loop = asyncio.get_running_loop()
        asyncio.run_coroutine_threadsafe(broadcast(project_id, message), loop)
    except RuntimeError:
        # No running loop — try to get the loop differently
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.run_coroutine_threadsafe(broadcast(project_id, message), loop)
        except RuntimeError:
            pass  # No event loop available (CLI mode)


# Store reference to the main event loop for cross-thread communication
_main_loop: asyncio.AbstractEventLoop = None

@app.on_event("startup")
async def startup_event():
    global _main_loop
    _main_loop = asyncio.get_running_loop()


# ─── Routes ──────────────────────────────────────────────────────────
@app.get("/")
async def index():
    """Serve the dashboard."""
    return FileResponse(str(static_dir / "index.html"))


@app.get("/api/models")
async def get_models():
    """Get the available models from the configuration file."""
    try:
        config_path = Path(__file__).parent / "config" / "models.yaml"
        if not config_path.exists():
            return JSONResponse({"groups": []})
        
        with open(config_path, "r", encoding="utf-8") as f:
            models_data = yaml.safe_load(f)
            return JSONResponse(models_data)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.post("/api/verify-config")
async def verify_config(request: ConfigVerifyRequest):
    """Verify if the provided model and API key are valid and have quota."""
    try:
        # Import here to avoid circular dependencies
        from src.crew import get_llm
        
        # Initialize LLM
        llm = get_llm(model=request.model, api_key=request.api_key, api_base=request.api_base)
        
        # Perform a minimal "probe" call to check connectivity and quota
        # LiteLLM/CrewAI uses LangChain/LiteLLM under the hood.
        # We'll use the .call method or similar to test.
        # For Gemini, a simple message works well.
        
        # We run this in a thread to not block
        loop = asyncio.get_event_loop()
        
        def probe():
            # Minimal probe prompt
            response = llm.call("Respond with 'OK'")
            return response

        # Note: CrewAI LLM.call is synchronous
        await loop.run_in_executor(None, probe)
        
        return JSONResponse({
            "status": "success",
            "message": "Configuration verified. Quota confirmed.",
            "model": request.model
        })
        
    except Exception as e:
        error_msg = str(e).lower()
        detail = str(e)
        
        if "quota" in error_msg or "exhausted" in error_msg or "429" in error_msg:
            detail = "API Quota Exceeded. Please check your billing or wait for reset."
        elif "api_key" in error_msg or "invalid" in error_msg or "401" in error_msg or "403" in error_msg:
            detail = "Invalid API Key. Please check your credentials."
            
        return JSONResponse({
            "status": "error",
            "message": "Verification failed",
            "detail": detail
        }, status_code=400)


@app.post("/api/projects")
async def create_project(request: ProjectRequest):
    """Create a new project and start the agent pipeline."""
    project_id = str(uuid.uuid4())[:8]
    project_name = request.project_name or f"project-{project_id}"

    state = ProjectState(
        project_id, 
        request.description, 
        project_name, 
        model=request.model, 
        api_key=request.api_key,
        api_base=request.api_base
    )
    projects[project_id] = state

    # Start pipeline in background
    asyncio.create_task(run_pipeline(project_id))

    return JSONResponse({
        "project_id": project_id,
        "status": "created",
        "message": "Pipeline started. Connect to WebSocket for updates.",
        "websocket_url": f"/ws/{project_id}",
    })


@app.get("/api/projects")
async def list_projects():
    """List all projects."""
    return JSONResponse({
        "projects": [p.to_dict() for p in projects.values()]
    })


@app.get("/api/projects/{project_id}")
async def get_project(project_id: str):
    """Get project details."""
    if project_id not in projects:
        raise HTTPException(status_code=404, detail="Project not found")
    return JSONResponse(projects[project_id].to_dict())


@app.get("/api/projects/{project_id}/files")
async def get_project_files(project_id: str):
    """Get list of generated files for a project."""
    if project_id not in projects:
        raise HTTPException(status_code=404, detail="Project not found")

    state = projects[project_id]
    files = []

    if os.path.exists(state.output_dir):
        for root, dirs, filenames in os.walk(state.output_dir):
            # Skip node_modules and __pycache__
            dirs[:] = [d for d in dirs if d not in ("node_modules", "__pycache__", ".git")]
            for fname in filenames:
                filepath = os.path.join(root, fname)
                relpath = os.path.relpath(filepath, state.output_dir)
                try:
                    size = os.path.getsize(filepath)
                except OSError:
                    size = 0
                files.append({"path": relpath, "size": size})

    return JSONResponse({"files": files})


@app.get("/api/projects/{project_id}/files/{file_path:path}")
async def get_file_content(project_id: str, file_path: str):
    """Get content of a specific generated file."""
    if project_id not in projects:
        raise HTTPException(status_code=404, detail="Project not found")

    state = projects[project_id]
    full_path = os.path.join(state.output_dir, file_path)

    if not os.path.exists(full_path):
        raise HTTPException(status_code=404, detail="File not found")

    try:
        with open(full_path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
        return JSONResponse({"path": file_path, "content": content})
    except Exception as e:
        return JSONResponse({"path": file_path, "content": f"Error reading file: {e}"})


@app.post("/api/projects/{project_id}/approve")
async def approve_phase(project_id: str):
    """Approve the current phase to proceed."""
    if project_id not in projects:
        raise HTTPException(status_code=404, detail="Project not found")
    return JSONResponse({"status": "approved"})


# ─── WebSocket ────────────────────────────────────────────────────────
@app.websocket("/ws/{project_id}")
async def websocket_endpoint(websocket: WebSocket, project_id: str):
    """WebSocket connection for real-time project updates."""
    await websocket.accept()

    if project_id not in active_connections:
        active_connections[project_id] = []
    active_connections[project_id].append(websocket)

    try:
        # Send current state
        if project_id in projects:
            await websocket.send_json({
                "type": "state_sync",
                "data": projects[project_id].to_dict(),
            })

        # Keep connection alive
        while True:
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
                if msg.get("type") == "approve":
                    await broadcast(project_id, {
                        "type": "approval_received",
                        "data": {"message": "Phase approved by user"},
                    })
            except json.JSONDecodeError:
                pass

    except WebSocketDisconnect:
        if project_id in active_connections:
            active_connections[project_id].remove(websocket)


# ─── Pipeline Runner ─────────────────────────────────────────────────
async def run_pipeline(project_id: str):
    """Run the CrewAI pipeline in a background thread."""
    state = projects[project_id]
    state.status = "running"

    await broadcast(project_id, {
        "type": "pipeline_start",
        "data": {"message": "🚀 Starting Agentic Dev Team pipeline..."},
    })

    try:
        # Import here to avoid circular imports
        from src.crew import AgenticDevCrew

        def callback(event_type, data):
            """Callback from CrewAI thread → schedule broadcast on main loop."""
            message = {"type": event_type, "data": data, "timestamp": datetime.now().isoformat()}
            
            # Store log
            if project_id in projects:
                projects[project_id].logs.append(message)
            
            # Schedule broadcast on the main event loop
            if _main_loop and _main_loop.is_running():
                asyncio.run_coroutine_threadsafe(
                    broadcast(project_id, message), 
                    _main_loop
                )

        await broadcast(project_id, {
            "type": "agent_log",
            "data": {"message": f"🔧 Initializing CrewAI agents with {state.model or 'default model'}...", "log_type": "system"},
        })

        crew = AgenticDevCrew(
            output_dir=state.output_dir,
            callback=callback,
            web_mode=True,
            model=state.model,
            api_key=state.api_key,
            api_base=state.api_base
        )

        await broadcast(project_id, {
            "type": "agent_log",
            "data": {"message": "✅ Agents initialized. Starting crew execution...", "log_type": "success"},
        })

        # Run in executor to not block event loop
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, crew.run, state.description)

        state.status = "completed"

        # Scan output files
        if os.path.exists(state.output_dir):
            for root, dirs, files in os.walk(state.output_dir):
                dirs[:] = [d for d in dirs if d not in ("node_modules", "__pycache__", ".git")]
                for f in files:
                    relpath = os.path.relpath(os.path.join(root, f), state.output_dir)
                    state.files.append(relpath)

        await broadcast(project_id, {
            "type": "pipeline_complete",
            "data": {
                "message": "🎉 Pipeline complete!",
                "files": state.files,
                "result": str(result)[:5000],
            },
        })

    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        state.status = "failed"
        await broadcast(project_id, {
            "type": "pipeline_error",
            "data": {"message": f"❌ Pipeline failed: {str(e)}\n\n{error_detail}"},
        })


# ─── Main ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn

    print("""
╔══════════════════════════════════════════════════════════════╗
║              🤖 AGENTIC DEV TEAM — Web Dashboard            ║
║                                                              ║
║   Server running at: http://localhost:9999                    ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
    """)

    uvicorn.run(
        "src.server:app",
        host="0.0.0.0",
        port=9999,
        reload=True,
        log_level="info",
    )
