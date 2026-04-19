import os
import asyncio
from datetime import datetime
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="Demo Application")

# CORS setup for the frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

# Ensure logs directory exists
os.makedirs("logs", exist_ok=True)
LOG_FILE = "logs/app.log"

# Internal state tracking
module_state = {
    "module-a": {"status": "normal"},
    "module-b": {"status": "normal"},
    "module-c": {"status": "normal"}
}

def write_log(module: str, level: str, message: str):
    """Writes a structural log line to the file."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_entry = f"[{timestamp}] [{module}] [{level}] {message}\n"
    with open(LOG_FILE, "a") as f:
        f.write(log_entry)
    print(log_entry.strip())

@app.get("/api/state")
async def get_state():
    return module_state

@app.get("/api/{module}")
async def trigger_module(module: str, mode: str = "normal"):
    if module not in module_state:
        raise HTTPException(status_code=404, detail="Module not found")
        
    mode = mode.lower()
    if mode not in ["normal", "slow", "stuck", "error"]:
        raise HTTPException(status_code=400, detail="Invalid mode")
        
    # Update state
    module_state[module]["status"] = mode
    write_log(module, "INFO", f"Module status changed to: {mode}")
    
    if mode == "normal":
        return {"module": module, "status": "Success", "mode": mode}
        
    elif mode == "slow":
        write_log(module, "WARN", "Module is returning requests very slowly.")
        await asyncio.sleep(2)
        return {"module": module, "status": "Success (Delayed)", "mode": mode}
        
    elif mode == "stuck":
        write_log(module, "WARN", "Thread running too long (>10s)")
        write_log(module, "ERROR", "Possible stuck thread detected in primary loop")
        return {"module": module, "status": "Stuck logs generated", "mode": mode}
        
    elif mode == "error":
        write_log(module, "ERROR", "Unhandled exception raised: Memory limit exceeded")
        return {"module": module, "status": "Error log generated", "mode": mode}

@app.post("/restart")
async def restart_module(module: str):
    """"Simulates a state reset for the module"""
    if module not in module_state:
        raise HTTPException(status_code=404, detail="Module not found")
        
    module_state[module]["status"] = "normal"
    write_log(module, "INFO", "Module state reset to normal (restart successful)")
    return {"module": module, "message": "Restarted successfully"}

# Mount frontend
frontend_dir = os.path.join(os.path.dirname(__file__), "frontend")
os.makedirs(frontend_dir, exist_ok=True)
app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
