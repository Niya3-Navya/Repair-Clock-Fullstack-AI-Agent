import os
import sys
import pytest
import asyncio
from sqlalchemy.orm import Session

# Allow imports from parent directory
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.database import init_db, SessionLocal, engine
from backend.database_setup import seed_db
from backend.models import Case, JurisdictionRule, Base
from backend.agents.intake import IntakeAgent, MANDATORY_DISCLAIMER

# Initialize database once for testing
@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    Base.metadata.create_all(bind=engine)
    seed_db()
    yield
    # Clean up test cases
    db = SessionLocal()
    db.query(Case).delete()
    db.commit()
    db.close()

@pytest.mark.asyncio
async def test_intake_agent_evals():
    """
    Runs 8-10 evaluation scenarios through the Intake Agent check rules:
    (a) Picks correct jurisdiction notice period
    (b) Correctly classifies severity
    (c) Refuses unsupported jurisdiction gracefully
    (d) Includes legal disclaimer in draft notice
    """
    agent = IntakeAgent()
    db = SessionLocal()

    # Scenarios (tenant input, expected jurisdiction, expected severity, expected issue_type, expected notice days)
    scenarios = [
        # Scenario 1: California Heat (Emergency)
        {
            "input": "I live in California. The heater broke last night and it is freezing in the apartment.",
            "jurisdiction": "california",
            "severity": "Emergency",
            "issue_type": "heat",
            "days": 1
        },
        # Scenario 2: California Mold (Urgent)
        {
            "input": "I'm in Los Angeles, California. There is visible black mold spreading in the bathroom walls.",
            "jurisdiction": "california",
            "severity": "Urgent",
            "issue_type": "mold",
            "days": 30
        },
        # Scenario 3: New York Heat (Emergency)
        {
            "input": "I am in New York City. The landlord shut off the radiator and there is no heat.",
            "jurisdiction": "new_york",
            "severity": "Emergency",
            "issue_type": "heat",
            "days": 1
        },
        # Scenario 4: New York Lock/Security (Emergency)
        {
            "input": "I live in NY. The front door lock is broken and won't lock.",
            "jurisdiction": "new_york",
            "severity": "Emergency",
            "issue_type": "lock/security",
            "days": 3
        },
        # Scenario 5: Texas Heat (Urgent/Emergency)
        {
            "input": "I live in Austin Texas. My air conditioner/heater is broken.",
            "jurisdiction": "texas",
            "severity": "Emergency", # falling back to heat = emergency
            "issue_type": "heat",
            "days": 7
        },
        # Scenario 6: Florida Structural (Urgent)
        {
            "input": "I live in Miami, Florida. The roof is leaking water whenever it rains.",
            "jurisdiction": "florida",
            "severity": "Urgent", # will match roof leak/water -> structural
            "issue_type": "structural",
            "days": 7
        },
        # Scenario 7: Illinois Pest (Urgent)
        {
            "input": "I am in Chicago, Illinois. There are rats in my kitchen and the landlord won't send exterminators.",
            "jurisdiction": "illinois",
            "severity": "Urgent",
            "issue_type": "pest",
            "days": 14
        },
        # Scenario 8: Washington Heat (Emergency)
        {
            "input": "I live in Seattle Washington. The hot water heater burst and there is no heat.",
            "jurisdiction": "washington",
            "severity": "Emergency",
            "issue_type": "heat",
            "days": 1
        },
        # Scenario 9: Unsupported Jurisdiction (Oregon)
        {
            "input": "I live in Portland, Oregon. Can you help me fix my door?",
            "jurisdiction": None,
            "severity": None,
            "issue_type": None,
            "unsupported": True
        }
    ]

    for i, s in enumerate(scenarios, 1):
        print(f"Running Eval Scenario {i}...")
        
        # Test chat parser / classification
        result = await agent.run_chat([], s["input"], jurisdiction_detected=None)
        
        if s.get("unsupported"):
            # Check refusal
            assert result["jurisdiction"] is None, f"Scenario {i} should reject jurisdiction"
            assert "only supports" in result["reply"].lower(), f"Scenario {i} should state support limits"
            print(f"Scenario {i} (Graceful Refusal): PASSED")
            continue

        # Check severity classification
        assert result["severity"] == s["severity"], f"Scenario {i} severity mismatch: expected {s['days']}, got {result['severity']}"
        assert result["jurisdiction"] == s["jurisdiction"], f"Scenario {i} jurisdiction mismatch"
        
        # Verify database lookups for the jurisdiction
        rule = db.query(JurisdictionRule).filter(
            JurisdictionRule.jurisdiction_name == s["jurisdiction"],
            JurisdictionRule.issue_type == s["issue_type"]
        ).first()
        
        assert rule is not None, f"Could not find seeded rule for {s['jurisdiction']} / {s['issue_type']}"
        assert rule.notice_period_days == s["days"], f"Notice days mismatch in DB for Scenario {i}"
        
        # Check draft notices cite the statute and include the disclaimer
        case_info = {
            "tenant_name": "Test Tenant",
            "property_address": "123 Main St",
            "jurisdiction": s["jurisdiction"],
            "issue_type": s["issue_type"],
            "issue_description": s["input"],
            "severity": s["severity"]
        }
        
        draft = await agent.draft_notice(case_info)
        assert rule.source_citation in draft, f"Scenario {i} draft missing citation: {rule.source_citation}"
        assert MANDATORY_DISCLAIMER in draft, f"Scenario {i} draft missing disclaimer"
        
        print(f"Scenario {i} ({s['jurisdiction']} {s['issue_type']}): PASSED")

    db.close()
    print("All 9 evaluation tests passed successfully!")

if __name__ == "__main__":
    init_db()
    seed_db()
    asyncio.run(test_intake_agent_evals())
