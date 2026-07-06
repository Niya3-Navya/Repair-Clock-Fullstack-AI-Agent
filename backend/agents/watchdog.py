import logging
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from ..models import Case, TimelineEvent, Document, AuditLog, JurisdictionRule
from .escalation import EscalationAgent

logger = logging.getLogger("watchdog_agent")

class WatchdogAgent:
    """
    Watchdog Agent runs on a background schedule. It checks all active cases
    awaiting response and monitors notice deadlines.
    """
    def __init__(self, escalation_agent: EscalationAgent):
        self.escalation_agent = escalation_agent

    async def scan_cases(self, db: Session) -> int:
        """
        Scans all cases in the database.
        Transitions expired notices to ESCALATION_READY, generates escalation drafts,
        and logs checks to the audit log.
        Returns the number of cases updated.
        """
        logger.info("Watchdog scan started.")
        cases_checked = 0
        cases_escalated = 0
        
        # Log watchdog run itself
        watchdog_log = AuditLog(
            agent_name="Watchdog Agent",
            action="scan_cases",
            reasoning_summary="Running scheduled check on all open cases awaiting response.",
            timestamp=datetime.utcnow()
        )
        db.add(watchdog_log)
        db.commit()

        # Find cases awaiting response
        active_cases = db.query(Case).filter(Case.status == "AWAITING_RESPONSE").all()
        logger.info(f"Watchdog found {len(active_cases)} cases in AWAITING_RESPONSE status.")

        for case in active_cases:
            cases_checked += 1
            
            # Find the notice_sent timeline event to calculate when the clock started
            sent_event = db.query(TimelineEvent).filter(
                TimelineEvent.case_id == case.id,
                TimelineEvent.event_type == "notice_sent"
            ).order_by(TimelineEvent.event_date.desc()).first()

            if not sent_event:
                logger.warning(f"Case {case.id} is AWAITING_RESPONSE but has no 'notice_sent' event. Skipping.")
                continue

            # Query rules to find notice period in days
            # We normalize the lookup
            j_clean = case.jurisdiction.lower().strip()
            issue_clean = case.issue_description.lower()
            
            # Simple keyword matching to map the case description to the seeded issue types
            issue_type = "structural"
            if "heat" in issue_clean or "cold" in issue_clean or "freeze" in issue_clean:
                issue_type = "heat"
            elif "mold" in issue_clean:
                issue_type = "mold"
            elif "pest" in issue_clean or "bug" in issue_clean or "rat" in issue_clean or "mice" in issue_clean or "roach" in issue_clean:
                issue_type = "pest"
            elif "lock" in issue_clean or "security" in issue_clean or "key" in issue_clean:
                issue_type = "lock/security"

            rule = db.query(JurisdictionRule).filter(
                JurisdictionRule.jurisdiction_name == j_clean,
                JurisdictionRule.issue_type == issue_type
            ).first()

            notice_days = rule.notice_period_days if rule else 14 # default to 14 if rule missing
            
            # Calculate deadline
            sent_date = sent_event.event_date
            deadline_date = sent_date + timedelta(days=notice_days)
            now = datetime.utcnow()

            # For demo purposes: check if the tenant has logged a landlord response
            # If the user logs a response, the case would be RESOLVED or updated.
            # While AWAITING_RESPONSE, we check if the deadline has passed.
            if now >= deadline_date:
                # Deadline lapsed! Move case to ESCALATION_READY
                logger.info(f"Case {case.id} deadline lapsed! Sent on {sent_date}, deadline was {deadline_date}. Current time {now}.")
                
                # Perform state transition
                case.status = "ESCALATION_READY"
                case.updated_at = now
                
                # Add timeline event
                deadline_passed_event = TimelineEvent(
                    case_id=case.id,
                    event_type="deadline_passed",
                    event_date=now,
                    notes=f"Statutory notice period of {notice_days} days lapsed under {rule.source_citation if rule else 'statute'}."
                )
                db.add(deadline_passed_event)
                
                # Write to audit log
                audit = AuditLog(
                    case_id=case.id,
                    agent_name="Watchdog Agent",
                    action="flag_escalation_ready",
                    reasoning_summary=(
                        f"Notice deadline has expired. Sent date: {sent_date.strftime('%Y-%m-%d')}, "
                        f"Notice period: {notice_days} days, Lapsed date: {deadline_date.strftime('%Y-%m-%d')}. "
                        f"Flagging case status as ESCALATION_READY and triggering Escalation Agent."
                    ),
                    timestamp=now
                )
                db.add(audit)
                db.commit()

                # Trigger Escalation Agent to draft next-tier filing
                logger.info(f"Triggering Escalation Agent for case {case.id}")
                case_info = {
                    "tenant_name": case.tenant_name,
                    "property_address": case.property_address,
                    "jurisdiction": case.jurisdiction,
                    "issue_type": issue_type,
                    "issue_description": case.issue_description
                }
                
                escalation_drafts = await self.escalation_agent.draft_escalation(case_info)
                
                # Save draft to documents
                esc_doc = Document(
                    case_id=case.id,
                    document_type="housing_authority_complaint",
                    content_text=f"EXPLANATION:\n{escalation_drafts['plain_explanation']}\n\nDOCUMENT:\n{escalation_drafts['document_text']}",
                    status="draft",
                    created_at=now
                )
                db.add(esc_doc)
                
                # Add a timeline event for escalation draft
                esc_draft_event = TimelineEvent(
                    case_id=case.id,
                    event_type="escalation_drafted",
                    event_date=now,
                    notes="Escalation Agent generated draft housing authority complaint.",
                    document_id=esc_doc.id
                )
                db.add(esc_draft_event)
                
                # Log Escalation Agent action
                esc_audit = AuditLog(
                    case_id=case.id,
                    agent_name="Escalation Agent",
                    action="draft_escalation_document",
                    reasoning_summary=(
                        f"Generated next-tier legal documentation for {case.jurisdiction} / {issue_type} "
                        f"under {rule.source_citation if rule else 'statute'}. Drafted a housing authority complaint."
                    ),
                    timestamp=now
                )
                db.add(esc_audit)
                db.commit()
                
                cases_escalated += 1
                
            elif now >= (deadline_date - timedelta(days=2)):
                # Deadline is approaching (2 days or fewer left)
                # Check if we already logged a reminder event
                already_reminded = db.query(TimelineEvent).filter(
                    TimelineEvent.case_id == case.id,
                    TimelineEvent.event_type == "deadline_approaching"
                ).first()
                
                if not already_reminded:
                    logger.info(f"Case {case.id} deadline approaching (2 days left).")
                    
                    # Add timeline event
                    reminder_event = TimelineEvent(
                        case_id=case.id,
                        event_type="deadline_approaching",
                        event_date=now,
                        notes=f"Reminder: Only {int((deadline_date - now).total_seconds() / 86400)} days remaining until deadline."
                    )
                    db.add(reminder_event)
                    
                    # Audit log
                    reminder_audit = AuditLog(
                        case_id=case.id,
                        agent_name="Watchdog Agent",
                        action="raise_deadline_reminder",
                        reasoning_summary=f"Deadline is in less than 2 days. Logging warning timeline event.",
                        timestamp=now
                    )
                    db.add(reminder_audit)
                    db.commit()
            else:
                # Log regular check for this case
                check_audit = AuditLog(
                    case_id=case.id,
                    agent_name="Watchdog Agent",
                    action="check_deadline",
                    reasoning_summary=f"Checked case status. Awaiting response. Deadline is {deadline_date.strftime('%Y-%m-%d')}. Not lapsed yet.",
                    timestamp=now
                )
                db.add(check_audit)
                db.commit()

        logger.info(f"Watchdog scan complete. Checked: {cases_checked}, Escalated: {cases_escalated}")
        return cases_escalated
