from sqlalchemy import create_engine, Column, String, Integer, DateTime, Boolean
from sqlalchemy.orm import declarative_base, sessionmaker
from datetime import datetime
import os

DATABASE_URL = "sqlite:///./incidents.db"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class Incident(Base):
    __tablename__ = "incidents"

    incident_id = Column(String, primary_key=True, index=True)
    module = Column(String, index=True)
    issue_type = Column(String)
    log_message = Column(String) # NEW FIELD
    detected_time = Column(DateTime, default=datetime.utcnow)
    severity = Column(String)  # Low | Medium | High
    assigned_level = Column(String)  # L1 | L2 | L3
    status = Column(String, default="pending")  # pending/approved/rejected
    approval_time = Column(DateTime, nullable=True)
    approver_level = Column(String, nullable=True)
    action_taken = Column(Boolean, default=False)
    restart_status = Column(String, nullable=True)

class Setting(Base):
    __tablename__ = "settings"
    
    key = Column(String, primary_key=True, index=True)
    value = Column(String)

# Create tables
Base.metadata.create_all(bind=engine)

# Seed default settings
def seed_settings():
    db = SessionLocal()
    default_settings = {
        "escalation_l1_timeout_sec": "30",
        "escalation_l2_timeout_sec": "60"
    }
    
    for k, v in default_settings.items():
        existing = db.query(Setting).filter(Setting.key == k).first()
        if not existing:
            db.add(Setting(key=k, value=v))
            
    db.commit()
    db.close()

seed_settings()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
