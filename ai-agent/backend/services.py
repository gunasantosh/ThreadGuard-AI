import time
import os
import threading
from datetime import datetime
from .database import SessionLocal, Incident, Setting
from .agents import run_agent_pipeline

LOG_FILE_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../demo-app/logs/app.log"))

def log_monitor_task():
    """Polls the log file for new entries every 2 seconds."""
    current_size = 0
    if os.path.exists(LOG_FILE_PATH):
        current_size = os.path.getsize(LOG_FILE_PATH)
    
    print(f"Starting log monitor for: {LOG_FILE_PATH} at {current_size} bytes")
    
    while True:
        try:
            if not os.path.exists(LOG_FILE_PATH):
                time.sleep(2)
                continue
                
            new_size = os.path.getsize(LOG_FILE_PATH)
            
            if new_size < current_size:
                # File was truncated or recreated
                current_size = 0
                
            if new_size > current_size:
                with open(LOG_FILE_PATH, "r") as f:
                    f.seek(current_size)
                    new_lines = f.readlines()
                    current_size = new_size
                    
                    for line in new_lines:
                        line = line.strip()
                        if not line:
                            continue
                            
                        # Rule-based filtering:
                        # process if contains stuck, warning, slow, error
                        lower_line = line.lower()
                        if any(k in lower_line for k in ["stuck", "running too long", "error", "warn"]):
                            print(f"[LogMonitor] Processing suspicious log: {line}")
                            run_agent_pipeline(line)  # FIXED to safely run graph wrapper
                            
        except Exception as e:
            print(f"[LogMonitor] Error: {e}")
            
        time.sleep(2)

def escalation_checker_task():
    """Background worker checking for SLA breaches and escalating incidents using config settings."""
    while True:
        db = SessionLocal()
        try:
            settings_all = {s.key: s.value for s in db.query(Setting).all()}
            
            def get_timeout(level, severity):
                key = f"esc_{level}_{severity.lower()}"
                default_val = 30
                if severity.lower() == 'low': default_val = 90
                elif severity.lower() == 'medium': default_val = 60
                elif severity.lower() == 'high': default_val = 30
                return int(settings_all.get(key, default_val))
            
            pending_incidents = db.query(Incident).filter(Incident.status == "pending").all()
            
            for incident in pending_incidents:
                time_elapsed = (datetime.utcnow() - incident.detected_time).total_seconds()
                
                if incident.assigned_level == "L1":
                    if time_elapsed > get_timeout("l1", incident.severity):
                        print(f"Escalating Incident {incident.incident_id} ({incident.severity}) from L1 -> L2")
                        incident.assigned_level = "L2"
                        db.commit()
                elif incident.assigned_level == "L2":
                    if time_elapsed > get_timeout("l2", incident.severity):
                        print(f"Escalating Incident {incident.incident_id} ({incident.severity}) from L2 -> L3")
                        incident.assigned_level = "L3"
                        db.commit()
                        
        except Exception as e:
            print(f"[EscalationWorker] Error: {e}")
        finally:
            db.close()
            
        time.sleep(5)

def start_background_tasks():
    threading.Thread(target=log_monitor_task, daemon=True).start()
    threading.Thread(target=escalation_checker_task, daemon=True).start()
