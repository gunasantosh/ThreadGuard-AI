from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from datetime import datetime
from typing import Dict
import os
import logging

from .database import get_db, Incident, Setting, Base, engine
from .services import start_background_tasks
from .agents import run_action_agent

# Initialize logging to quiet strands info logs
logging.basicConfig(level=logging.WARNING)

app = FastAPI(title="AI Operations Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

# Start background services
@app.on_event("startup")
async def startup_event():
    start_background_tasks()

@app.get("/api/incidents")
def get_incidents(level: str = Query(None), db: Session = Depends(get_db)):
    query = db.query(Incident).filter(Incident.status == "pending")
    if level:
        query = query.filter(Incident.assigned_level == level)
    incidents = query.order_by(Incident.detected_time.desc()).all()
    return incidents

@app.post("/api/incidents/{incident_id}/approve")
def approve_incident(incident_id: str, db: Session = Depends(get_db)):
    incident = db.query(Incident).filter(Incident.incident_id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
        
    if incident.status != "pending":
        raise HTTPException(status_code=400, detail=f"Incident already {incident.status}")

    incident.status = "approved"
    incident.approval_time = datetime.utcnow()
    incident.approver_level = incident.assigned_level
    db.commit()
    
    # Trigger Action Agent to perform restart
    restart_msg = run_action_agent(incident_id)
    
    return {"status": "success", "message": "Incident approved and action triggered", "details": restart_msg}

@app.post("/api/incidents/{incident_id}/reject")
def reject_incident(incident_id: str, db: Session = Depends(get_db)):
    incident = db.query(Incident).filter(Incident.incident_id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
        
    if incident.status != "pending":
        raise HTTPException(status_code=400, detail=f"Incident already {incident.status}")

    incident.status = "rejected"
    incident.approval_time = datetime.utcnow()
    incident.approver_level = incident.assigned_level
    db.commit()
    
    return {"status": "success", "message": "Incident rejected"}

@app.get("/api/audit")
def get_audit_trail(db: Session = Depends(get_db)):
    incidents = db.query(Incident).order_by(Incident.detected_time.desc()).limit(100).all()
    return incidents

@app.get("/api/settings")
def get_settings(db: Session = Depends(get_db)):
    settings = db.query(Setting).all()
    return {s.key: s.value for s in settings}

@app.post("/api/settings")
def update_settings(payload: Dict[str, str], db: Session = Depends(get_db)):
    for k, v in payload.items():
        existing = db.query(Setting).filter(Setting.key == k).first()
        if existing:
            existing.value = str(v)
        else:
            db.add(Setting(key=k, value=str(v)))
    db.commit()
    return {"status": "success"}

frontend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../frontend"))
os.makedirs(frontend_dir, exist_ok=True)
app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
