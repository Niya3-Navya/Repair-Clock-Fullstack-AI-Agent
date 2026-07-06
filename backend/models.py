from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime

Base = declarative_base()

class Case(Base):
    __tablename__ = 'cases'
    id = Column(Integer, primary_key=True, index=True)
    tenant_name = Column(String(100), nullable=False)
    tenant_email = Column(String(100), nullable=False)
    property_address = Column(String(255), nullable=False)
    jurisdiction = Column(String(100), nullable=False) # e.g. "california", "new_york"
    issue_description = Column(Text, nullable=False)
    severity = Column(String(50), nullable=False) # "Emergency", "Urgent", "Standard"
    status = Column(String(50), nullable=False, default="DRAFTING")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    timeline_events = relationship("TimelineEvent", back_populates="case", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="case", cascade="all, delete-orphan")
    audit_logs = relationship("AuditLog", back_populates="case", cascade="all, delete-orphan")

class TimelineEvent(Base):
    __tablename__ = 'timeline_events'
    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey('cases.id', ondelete="CASCADE"), nullable=False)
    event_type = Column(String(100), nullable=False) # e.g. "notice_drafted", "notice_sent", "landlord_response_logged", "deadline_passed", "escalated"
    event_date = Column(DateTime, default=datetime.utcnow)
    notes = Column(Text, nullable=True)
    document_id = Column(Integer, ForeignKey('documents.id', ondelete="SET NULL"), nullable=True)

    case = relationship("Case", back_populates="timeline_events")
    # For document_id relationship
    document = relationship("Document", foreign_keys=[document_id])

class Document(Base):
    __tablename__ = 'documents'
    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey('cases.id', ondelete="CASCADE"), nullable=False)
    document_type = Column(String(100), nullable=False) # e.g. "notice_to_repair", "housing_authority_complaint"
    content_text = Column(Text, nullable=False)
    pdf_path = Column(String(255), nullable=True)
    status = Column(String(50), nullable=False, default="draft") # draft/approved/sent
    created_at = Column(DateTime, default=datetime.utcnow)

    case = relationship("Case", back_populates="documents")

class JurisdictionRule(Base):
    __tablename__ = 'jurisdiction_rules'
    id = Column(Integer, primary_key=True, index=True)
    jurisdiction_name = Column(String(100), nullable=False) # e.g. "california", "new_york"
    issue_type = Column(String(100), nullable=False) # e.g. "heat", "mold", "structural", "pest", "lock/security"
    notice_period_days = Column(Integer, nullable=False)
    required_notice_language_summary = Column(Text, nullable=False)
    escalation_path = Column(Text, nullable=False)
    source_citation = Column(String(255), nullable=False)
    source_url = Column(String(255), nullable=True)

class AuditLog(Base):
    __tablename__ = 'audit_log'
    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey('cases.id', ondelete="CASCADE"), nullable=True)
    agent_name = Column(String(100), nullable=False)
    action = Column(String(255), nullable=False)
    reasoning_summary = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)

    case = relationship("Case", back_populates="audit_logs")
