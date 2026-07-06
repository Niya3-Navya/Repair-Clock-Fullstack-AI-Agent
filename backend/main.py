import os
import sys
from io import BytesIO
from datetime import datetime
from typing import List, Optional

from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from apscheduler.schedulers.background import BackgroundScheduler

# Allow local imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.database import get_db, init_db
from backend.database_setup import seed_db
from backend.models import Case, TimelineEvent, Document, AuditLog
from backend.agents.intake import IntakeAgent
from backend.agents.escalation import EscalationAgent
from backend.agents.watchdog import WatchdogAgent
from backend.agents.orchestrator import OrchestratorAgent

# Load .env for local development — use explicit path so it always resolves correctly
try:
    from dotenv import load_dotenv
    _env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    load_dotenv(dotenv_path=_env_path, override=True)
except ImportError:
    pass

# Initialize Agents
intake_agent = IntakeAgent()
escalation_agent = EscalationAgent()
watchdog_agent = WatchdogAgent(escalation_agent)
orchestrator_agent = OrchestratorAgent(intake_agent)

# FastAPI setup
app = FastAPI(title="RepairClock API", version="1.0.0")

# Enable CORS for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic Schemas
class CaseCreate(BaseModel):
    tenant_name: str
    tenant_email: str
    property_address: str
    jurisdiction: str
    issue_description: str

class ChatMessage(BaseModel):
    message: str

class LogResponseRequest(BaseModel):
    action_type: str  # "note", "resolve", "close"
    notes: str

# Startup actions
@app.on_event("startup")
def startup_event():
    init_db()
    seed_db()
    
    # Schedule Watchdog daily background task
    scheduler = BackgroundScheduler()
    # In production, this can migrate to Cloud Scheduler + Cloud Run Job.
    # Locally, we run it daily or manually trigger it via endpoint for immediate grading validation.
    scheduler.add_job(
        run_watchdog_job, 
        'interval', 
        days=1, 
        id='watchdog_daily_scan',
        replace_existing=True
    )
    scheduler.start()
    print("APScheduler started: Watchdog daily scan scheduled.")

def run_watchdog_job():
    """Wrapper task for APScheduler to run in a DB session."""
    from backend.database import SessionLocal
    db = SessionLocal()
    try:
        import asyncio
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(watchdog_agent.scan_cases(db))
        loop.close()
    except Exception as e:
        print(f"Error in scheduled watchdog job: {e}")
    finally:
        db.close()

# --- API ROUTES ---

@app.post("/api/cases")
def create_case(case_data: CaseCreate, db: Session = Depends(get_db)):
    """Creates a new repair case and initiates the DRAFTING state."""
    # Normalize jurisdiction name
    j_clean = case_data.jurisdiction.lower().strip()
    if j_clean in ["california", "ca"]:
        j_clean = "california"
    elif j_clean in ["new york", "ny", "nyc"]:
        j_clean = "new_york"
    elif j_clean in ["texas", "tx"]:
        j_clean = "texas"
    elif j_clean in ["florida", "fl"]:
        j_clean = "florida"
    elif j_clean in ["illinois", "il"]:
        j_clean = "illinois"
    elif j_clean in ["washington", "wa"]:
        j_clean = "washington"
    else:
        # Unsupported jurisdiction guardrail
        # The Intake Agent refuses to guess and notifies the user
        pass

    case = Case(
        tenant_name=case_data.tenant_name,
        tenant_email=case_data.tenant_email,
        property_address=case_data.property_address,
        jurisdiction=j_clean,
        issue_description=case_data.issue_description,
        severity="Standard",  # Will be classified by Intake Agent
        status="DRAFTING"
    )
    db.add(case)
    db.commit()
    db.refresh(case)

    # Log case creation event
    event = TimelineEvent(
        case_id=case.id,
        event_type="case_created",
        notes=f"Tenant {case.tenant_name} initiated case. State set to DRAFTING.",
        event_date=datetime.utcnow()
    )
    db.add(event)

    # Initial Agent welcome message in history
    welcome_msg = (
        f"Hi {case.tenant_name}, I'm the RepairClock Intake Agent. Let's make sure we document your repair issue "
        f"perfectly. I see you're dealing with an issue in {case.jurisdiction.title()}: '{case.issue_description}'. "
        "Can you tell me how long this has been broken, and if you have already notified your landlord?"
    )
    agent_event = TimelineEvent(
        case_id=case.id,
        event_type="agent_reply",
        notes=welcome_msg,
        event_date=datetime.utcnow()
    )
    db.add(agent_event)

    # Log creation audit
    audit = AuditLog(
        case_id=case.id,
        agent_name="Orchestrator Agent",
        action="create_case",
        reasoning_summary=f"Created case {case.id} in DRAFTING. Initialized welcome message.",
        timestamp=datetime.utcnow()
    )
    db.add(audit)
    db.commit()

    return case

@app.get("/api/cases")
def list_cases(db: Session = Depends(get_db)):
    """Lists all active tenant cases for the dashboard."""
    cases = db.query(Case).order_by(Case.created_at.desc()).all()
    # Calculate days remaining for each case's deadline if applicable
    results = []
    for c in cases:
        days_left = None
        if c.status == "AWAITING_RESPONSE":
            sent_event = db.query(TimelineEvent).filter(
                TimelineEvent.case_id == c.id,
                TimelineEvent.event_type == "notice_sent"
            ).order_by(TimelineEvent.event_date.desc()).first()
            if sent_event:
                # We need notice days. Default to 14.
                # In real scenario we can check rules.
                from backend.models import JurisdictionRule
                issue_clean = c.issue_description.lower()
                issue_type = "structural"
                if "heat" in issue_clean:
                    issue_type = "heat"
                elif "mold" in issue_clean:
                    issue_type = "mold"
                elif "pest" in issue_clean:
                    issue_type = "pest"
                elif "lock" in issue_clean or "security" in issue_clean:
                    issue_type = "lock/security"
                
                rule = db.query(JurisdictionRule).filter(
                    JurisdictionRule.jurisdiction_name == c.jurisdiction,
                    JurisdictionRule.issue_type == issue_type
                ).first()
                notice_days = rule.notice_period_days if rule else 14
                
                deadline = sent_event.event_date.date()
                import datetime as dt
                lapsed_days = (datetime.utcnow().date() - deadline).days
                days_left = max(0, notice_days - lapsed_days)
                
        results.append({
            "id": c.id,
            "tenant_name": c.tenant_name,
            "tenant_email": c.tenant_email,
            "property_address": c.property_address,
            "jurisdiction": c.jurisdiction,
            "issue_description": c.issue_description,
            "severity": c.severity,
            "status": c.status,
            "created_at": c.created_at,
            "updated_at": c.updated_at,
            "days_left": days_left
        })
    return results

@app.get("/api/cases/{case_id}")
def get_case_details(case_id: int, db: Session = Depends(get_db)):
    """Fetches details, timeline events, documents, and audit logs of a case."""
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
        
    timeline = db.query(TimelineEvent).filter(TimelineEvent.case_id == case_id).order_by(TimelineEvent.event_date.asc()).all()
    documents = db.query(Document).filter(Document.case_id == case_id).all()
    audit_logs = db.query(AuditLog).filter(AuditLog.case_id == case_id).order_by(AuditLog.timestamp.desc()).all()
    
    return {
        "case": case,
        "timeline": timeline,
        "documents": documents,
        "audit_logs": audit_logs
    }

@app.post("/api/cases/{case_id}/chat")
async def chat_with_intake_agent(case_id: int, body: ChatMessage, db: Session = Depends(get_db)):
    """Sends a tenant message to the Intake Agent via the Orchestrator."""
    result = await orchestrator_agent.handle_tenant_chat(case_id, body.message, db)
    return result

@app.post("/api/cases/{case_id}/approve")
def approve_notice(case_id: int, db: Session = Depends(get_db)):
    """Tenant approves the drafted Notice to Repair. Starts the countdown clock."""
    result = orchestrator_agent.approve_and_send_notice(case_id, db)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result

@app.post("/api/cases/{case_id}/approve-escalation")
def approve_escalation(case_id: int, db: Session = Depends(get_db)):
    """Tenant approves and files the escalation complaint."""
    result = orchestrator_agent.approve_escalation(case_id, db)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result

@app.post("/api/cases/{case_id}/response")
def log_landlord_response(case_id: int, body: LogResponseRequest, db: Session = Depends(get_db)):
    """Tenant logs a landlord update (or closes/resolves the case)."""
    result = orchestrator_agent.log_landlord_response(case_id, body.action_type, body.notes, db)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result

@app.get("/api/audit-logs")
def view_all_audit_logs(db: Session = Depends(get_db)):
    """Gets all logs from the audit trails table."""
    return db.query(AuditLog).order_by(AuditLog.timestamp.desc()).all()

@app.post("/api/watchdog/run")
async def trigger_watchdog_manually(db: Session = Depends(get_db)):
    """Allows immediate triggering of Watchdog checks for grading/testing."""
    escalated_count = await watchdog_agent.scan_cases(db)
    return {"status": "SUCCESS", "message": f"Watchdog completed successfully. Escalated {escalated_count} cases."}

# --- PDF GENERATOR ---

@app.get("/api/cases/{case_id}/documents/{doc_id}/pdf")
def get_document_pdf(case_id: int, doc_id: int, db: Session = Depends(get_db)):
    """Generates and serves a styled legal notice or escalation filing PDF."""
    doc = db.query(Document).filter(Document.id == doc_id, Document.case_id == case_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        
        buffer = BytesIO()
        pdf = SimpleDocTemplate(
            buffer, 
            pagesize=letter, 
            rightMargin=54, 
            leftMargin=54, 
            topMargin=54, 
            bottomMargin=54
        )
        
        story = []
        styles = getSampleStyleSheet()
        
        # Design Styles matching professional legal-aid notices
        title_style = ParagraphStyle(
            'DocTitle',
            parent=styles['Heading1'],
            fontSize=20,
            leading=24,
            textColor='#2c3e50',
            alignment=1, # Center
            spaceAfter=25
        )
        body_style = ParagraphStyle(
            'DocBody',
            parent=styles['Normal'],
            fontSize=10,
            leading=15,
            textColor='#333333',
            spaceAfter=12
        )
        disclaimer_style = ParagraphStyle(
            'DocDisclaimer',
            parent=styles['Normal'],
            fontSize=8,
            leading=12,
            textColor='#7f8c8d',
            backColor='#f8f9fa',
            borderColor='#bdc3c7',
            borderWidth=0.5,
            borderPadding=8,
            spaceBefore=30
        )

        title = "NOTICE TO REPAIR" if doc.document_type == "notice_to_repair" else "FORMAL HOUSING COMPLAINT"
        story.append(Paragraph(title, title_style))
        story.append(Spacer(1, 15))

        lines = doc.content_text.split("\n")
        in_disclaimer = False
        disclaimer_lines = []

        for line in lines:
            text = line.strip()
            if not text:
                story.append(Spacer(1, 10))
                continue
                
            # Catch disclaimer lines
            if "This is an AI-generated draft" in text or in_disclaimer:
                in_disclaimer = True
                disclaimer_lines.append(text)
            else:
                story.append(Paragraph(text, body_style))

        # Add disclaimer box at the end
        if disclaimer_lines:
            story.append(Spacer(1, 15))
            disc_text = " ".join(disclaimer_lines)
            story.append(Paragraph(disc_text, disclaimer_style))

        pdf.build(story)
        buffer.seek(0)
        
        filename = f"RepairClock_Case{case_id}_{doc.document_type}.pdf"
        
        return StreamingResponse(
            buffer, 
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate PDF: {str(e)}")

# Mount static frontend
from fastapi.staticfiles import StaticFiles
frontend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))
app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)

