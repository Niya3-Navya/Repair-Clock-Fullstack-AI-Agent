import logging
from datetime import datetime
from sqlalchemy.orm import Session
from ..models import Case, TimelineEvent, Document, AuditLog
from .intake import IntakeAgent

logger = logging.getLogger("orchestrator_agent")

class OrchestratorAgent:
    """
    Orchestrator Agent coordinates the case state machine and directs the flows
    between the Intake, Watchdog, and Escalation agents.
    It is the only agent permitted to alter case states.
    
    States: DRAFTING -> NOTICE_SENT -> AWAITING_RESPONSE -> RESOLVED | ESCALATION_READY -> ESCALATED -> RESOLVED | CLOSED
    """
    def __init__(self, intake_agent: IntakeAgent):
        self.intake_agent = intake_agent

    async def handle_tenant_chat(self, case_id: int, message: str, db: Session) -> dict:
        """
        Routes user message to the Intake Agent. Coordinates draft generation
        and updates the case state when the intake process is complete.
        """
        # Fetch case
        case = db.query(Case).filter(Case.id == case_id).first()
        if not case:
            return {"reply": "Case not found.", "status": "ERROR"}

        # Audit log the routing decision
        audit_route = AuditLog(
            case_id=case.id,
            agent_name="Orchestrator Agent",
            action="route_chat",
            reasoning_summary=f"Routing message from tenant to Intake Agent. Case state: {case.status}.",
            timestamp=datetime.utcnow()
        )
        db.add(audit_route)
        db.commit()

        if case.status != "DRAFTING":
            return {
                "reply": f"This case is currently in the {case.status} state. The intake process is complete. Let me know if you would like to resolve it.",
                "status": case.status
            }

        # Fetch chat history for this case
        chat_events = db.query(TimelineEvent).filter(
            TimelineEvent.case_id == case_id,
            TimelineEvent.event_type.in_(["tenant_message", "agent_reply"])
        ).order_by(TimelineEvent.event_date.asc()).all()

        history = []
        for event in chat_events:
            role = "user" if event.event_type == "tenant_message" else "model"
            history.append({"role": role, "content": event.notes})

        # Save current tenant message
        tenant_event = TimelineEvent(
            case_id=case_id,
            event_type="tenant_message",
            notes=message,
            event_date=datetime.utcnow()
        )
        db.add(tenant_event)
        db.commit()

        # Run Intake Agent chat
        result = await self.intake_agent.run_chat(history, message, jurisdiction_detected=case.jurisdiction)
        
        reply = result.get("reply", "I'm sorry, I encountered an issue. Can you repeat that?")
        
        # Save agent reply
        agent_event = TimelineEvent(
            case_id=case_id,
            event_type="agent_reply",
            notes=reply,
            event_date=datetime.utcnow()
        )
        db.add(agent_event)
        
        # Update case metadata if detected
        if result.get("severity") and not case.severity:
            case.severity = result["severity"]
        if result.get("jurisdiction") and not case.jurisdiction:
            case.jurisdiction = result["jurisdiction"]
            
        db.commit()

        # If intake complete, transition state and draft notice
        if result.get("ready_to_draft"):
            logger.info(f"Intake complete for Case {case.id}. Triggering Notice Drafting.")
            
            # Retrieve updated case info
            case_info = {
                "tenant_name": case.tenant_name,
                "property_address": case.property_address,
                "jurisdiction": case.jurisdiction or result.get("jurisdiction", "california"),
                "issue_type": result.get("issue_type") or "structural",
                "issue_description": case.issue_description,
                "severity": case.severity or result.get("severity", "Standard")
            }
            
            # Call Intake Agent to draft notice
            notice_text = await self.intake_agent.draft_notice(case_info)
            
            # Save drafted notice document
            doc = Document(
                case_id=case.id,
                document_type="notice_to_repair",
                content_text=notice_text,
                status="draft",
                created_at=datetime.utcnow()
            )
            db.add(doc)
            db.commit()

            # Add notice_drafted timeline event
            draft_event = TimelineEvent(
                case_id=case.id,
                event_type="notice_drafted",
                notes="Intake Agent drafted the initial Notice to Repair.",
                document_id=doc.id,
                event_date=datetime.utcnow()
            )
            db.add(draft_event)

            # Log to Audit Table
            draft_audit = AuditLog(
                case_id=case.id,
                agent_name="Intake Agent",
                action="draft_notice_to_repair",
                reasoning_summary=(
                    f"Successfully parsed tenant information. Severity: {case_info['severity']}, "
                    f"Jurisdiction: {case_info['jurisdiction']}, Issue: {case_info['issue_type']}. "
                    "Drafted Notice to Repair with statutory citations."
                ),
                timestamp=datetime.utcnow()
            )
            db.add(draft_audit)
            
            # Orchestrator registers the state transition (keeps DRAFTING until tenant approves)
            # Actually, we keep status as DRAFTING but notice is now ready for review
            db.commit()
            
            return {
                "reply": reply,
                "status": "DRAFTING",
                "ready_to_review": True,
                "document_id": doc.id,
                "document_content": notice_text
            }

        return {
            "reply": reply,
            "status": "DRAFTING",
            "ready_to_review": False
        }

    def approve_and_send_notice(self, case_id: int, db: Session) -> dict:
        """
        Transitions case: DRAFTING -> NOTICE_SENT -> AWAITING_RESPONSE
        """
        case = db.query(Case).filter(Case.id == case_id).first()
        if not case:
            return {"success": False, "error": "Case not found."}

        # Find draft notice
        doc = db.query(Document).filter(
            Document.case_id == case_id,
            Document.document_type == "notice_to_repair",
            Document.status == "draft"
        ).first()

        if doc:
            doc.status = "approved"

        now = datetime.utcnow()
        
        # State: DRAFTING -> NOTICE_SENT -> AWAITING_RESPONSE
        case.status = "AWAITING_RESPONSE"
        case.updated_at = now

        # Record timeline event
        sent_event = TimelineEvent(
            case_id=case.id,
            event_type="notice_sent",
            notes="Tenant approved and marked Notice to Repair as sent to the landlord.",
            document_id=doc.id if doc else None,
            event_date=now
        )
        db.add(sent_event)

        # Audit log the decision
        audit = AuditLog(
            case_id=case.id,
            agent_name="Orchestrator Agent",
            action="approve_and_send_notice",
            reasoning_summary="Tenant clicked 'Approve & Mark as Sent'. Moving state from DRAFTING to AWAITING_RESPONSE.",
            timestamp=now
        )
        db.add(audit)
        db.commit()

        return {"success": True, "new_status": "AWAITING_RESPONSE"}

    def log_landlord_response(self, case_id: int, action_type: str, notes: str, db: Session) -> dict:
        """
        Tenant logs a landlord action (e.g. Repair Completed -> RESOLVED, Tenant leaves -> CLOSED).
        """
        case = db.query(Case).filter(Case.id == case_id).first()
        if not case:
            return {"success": False, "error": "Case not found."}

        now = datetime.utcnow()
        old_status = case.status
        
        if action_type == "resolve":
            case.status = "RESOLVED"
        elif action_type == "close":
            case.status = "CLOSED"
        else:
            # Just log notes but keep status
            pass
            
        case.updated_at = now

        # Add timeline event
        event = TimelineEvent(
            case_id=case.id,
            event_type="landlord_response_logged" if action_type not in ["resolve", "close"] else action_type,
            notes=notes,
            event_date=now
        )
        db.add(event)

        # Audit log
        audit = AuditLog(
            case_id=case.id,
            agent_name="Orchestrator Agent",
            action="log_landlord_response",
            reasoning_summary=f"Tenant logged response/action. State transitioned from {old_status} to {case.status}.",
            timestamp=now
        )
        db.add(audit)
        db.commit()

        return {"success": True, "new_status": case.status}

    def approve_escalation(self, case_id: int, db: Session) -> dict:
        """
        Transitions case: ESCALATION_READY -> ESCALATED
        """
        case = db.query(Case).filter(Case.id == case_id).first()
        if not case:
            return {"success": False, "error": "Case not found."}

        if case.status != "ESCALATION_READY":
            return {"success": False, "error": "Case is not ready for escalation."}

        # Find draft escalation
        doc = db.query(Document).filter(
            Document.case_id == case_id,
            Document.document_type == "housing_authority_complaint",
            Document.status == "draft"
        ).first()

        if doc:
            doc.status = "approved"

        now = datetime.utcnow()
        case.status = "ESCALATED"
        case.updated_at = now

        # Timeline event
        esc_event = TimelineEvent(
            case_id=case.id,
            event_type="escalated",
            notes="Tenant approved and filed escalation document (Housing Authority Complaint).",
            document_id=doc.id if doc else None,
            event_date=now
        )
        db.add(esc_event)

        # Audit log
        audit = AuditLog(
            case_id=case.id,
            agent_name="Orchestrator Agent",
            action="approve_escalation",
            reasoning_summary="Tenant clicked 'Approve Escalation'. Transitioning state from ESCALATION_READY to ESCALATED.",
            timestamp=now
        )
        db.add(audit)
        db.commit()

        return {"success": True, "new_status": "ESCALATED"}
