import sys
import os

# Allow import from parent directory
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.database import init_db, SessionLocal
from backend.models import JurisdictionRule

RULES_SEED = [
    # California
    {
        "jurisdiction_name": "california",
        "issue_type": "heat",
        "notice_period_days": 1,
        "required_notice_language_summary": "Under CA Civil Code Section 1941.1, the landlord is required to provide habitable heating facilities. The notice must specify that the lack of heat makes the unit untenantable.",
        "escalation_path": "Code enforcement complaint to LAHD or local health department. Tenant may also initiate a 'repair and deduct' remedy under CA Civil Code Section 1942, or withhold rent in escrow.",
        "source_citation": "CA Civil Code § 1941.1 & § 1942",
        "source_url": "https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?sectionNum=1941.1.&lawCode=CIV"
    },
    {
        "jurisdiction_name": "california",
        "issue_type": "mold",
        "notice_period_days": 30,
        "required_notice_language_summary": "CA Health and Safety Code Section 17920.3 deems visible mold that endangers the health of occupants to be a substandard condition. The notice must document the mold location.",
        "escalation_path": "Contact local health department/code enforcement. Tenant can sue for breach of implied warranty of habitability.",
        "source_citation": "CA Health & Safety Code § 17920.3",
        "source_url": "https://leginfo.legislature.ca.gov/"
    },
    {
        "jurisdiction_name": "california",
        "issue_type": "structural",
        "notice_period_days": 30,
        "required_notice_language_summary": "CA Civil Code Section 1941.1(a) requires waterproofed roof/exterior walls and unbroken windows/doors. The notice must describe the specific structural or waterproofing failure.",
        "escalation_path": "Local building code enforcement inspection, repair-and-deduct, or civil lawsuit for habitability violations.",
        "source_citation": "CA Civil Code § 1941.1(a)(1)-(2)",
        "source_url": "https://leginfo.legislature.ca.gov/"
    },
    {
        "jurisdiction_name": "california",
        "issue_type": "pest",
        "notice_period_days": 14,
        "required_notice_language_summary": "CA Civil Code Section 1941.1(a)(6) requires the building and grounds to be clean and free from all accumulations of debris, filth, rubbish, garbage, rodents, and vermin.",
        "escalation_path": "County vector control department report, building inspector complaint, or repair-and-deduct.",
        "source_citation": "CA Civil Code § 1941.1(a)(6)",
        "source_url": "https://leginfo.legislature.ca.gov/"
    },
    {
        "jurisdiction_name": "california",
        "issue_type": "lock/security",
        "notice_period_days": 7,
        "required_notice_language_summary": "CA Civil Code Section 1941.3 mandates that landlords install and maintain deadbolt locks on entry doors and locking devices on windows.",
        "escalation_path": "Local police non-emergency filing, code enforcement complaint, or repair-and-deduct.",
        "source_citation": "CA Civil Code § 1941.3",
        "source_url": "https://leginfo.legislature.ca.gov/"
    },

    # New York
    {
        "jurisdiction_name": "new_york",
        "issue_type": "heat",
        "notice_period_days": 1,
        "required_notice_language_summary": "Under NY Real Property Law Section 235-b and NYC Housing Maintenance Code, landlords must provide heat (68°F during day when outdoor temp is below 55°F) between Oct 1 and May 31.",
        "escalation_path": "File a 311 complaint in NYC, initiate a Tenant Harassment / Heat Complaint with NYS HCR, or file an HP Action in NYC Housing Court.",
        "source_citation": "NY Real Property Law § 235-b & NYC HMC § 27-2029",
        "source_url": "https://www.nysenate.gov/legislation/laws/RPN/235-B"
    },
    {
        "jurisdiction_name": "new_york",
        "issue_type": "mold",
        "notice_period_days": 14,
        "required_notice_language_summary": "NYC Local Law 55 of 2018 requires landlords to identify and safely remediate indoor mold hazards. Notice must identify visible mold and moisture source.",
        "escalation_path": "311 complaint, HPD building inspection, or HP Action in Housing Court.",
        "source_citation": "NYC Admin. Code § 27-2017.1",
        "source_url": "https://www1.nyc.gov/site/hpd/services-and-information/tenant-rights-and-responsibilities.page"
    },
    {
        "jurisdiction_name": "new_york",
        "issue_type": "structural",
        "notice_period_days": 21,
        "required_notice_language_summary": "NY Real Property Law Section 235-b guarantees the Implied Warranty of Habitability, covering structural integrity and water leaks. Notice must report leakage or collapse hazard.",
        "escalation_path": "HP Action in Housing Court, code inspection, or withholding rent to be deposited in a dedicated bank escrow account.",
        "source_citation": "NY Real Property Law § 235-b",
        "source_url": "https://www.nysenate.gov/legislation/laws/RPN/235-B"
    },
    {
        "jurisdiction_name": "new_york",
        "issue_type": "pest",
        "notice_period_days": 14,
        "required_notice_language_summary": "NYC Local Law 55 of 2018 obligates landlords to eradicate pests like cockroaches, mice, and rats using integrated pest management.",
        "escalation_path": "311 complaint, DHCR rent reduction application for decrease in services, or HP Action.",
        "source_citation": "NYC Admin. Code § 27-2017.1",
        "source_url": "https://www1.nyc.gov/"
    },
    {
        "jurisdiction_name": "new_york",
        "issue_type": "lock/security",
        "notice_period_days": 3,
        "required_notice_language_summary": "NY Multiple Dwelling Law Section 50-a requires self-closing, self-locking doors and intercommunication systems for buildings with 8+ apartments.",
        "escalation_path": "HP Action in Housing Court, HPD complaint, or civil damages lawsuit.",
        "source_citation": "NY Multiple Dwelling Law § 50-a",
        "source_url": "https://www.nysenate.gov/"
    },

    # Texas
    {
        "jurisdiction_name": "texas",
        "issue_type": "heat",
        "notice_period_days": 7,
        "required_notice_language_summary": "Texas Property Code Section 92.056 states that a landlord must repair a condition that materially affects the physical health or safety of an ordinary tenant within a reasonable time, presumed to be 7 days.",
        "escalation_path": "File suit in Justice Court (JP Court) for repair order, lease termination, or damages. Tenant may also use repair-and-deduct in narrow circumstances under Section 92.0561.",
        "source_citation": "TX Property Code § 92.056",
        "source_url": "https://statutes.capitol.texas.gov/Docs/PR/htm/PR.92.htm"
    },
    {
        "jurisdiction_name": "texas",
        "issue_type": "mold",
        "notice_period_days": 7,
        "required_notice_language_summary": "Texas Property Code Section 92.056 covers mold if it materially affects the physical health or safety of an ordinary tenant.",
        "escalation_path": "Local health inspector filing, Justice Court lawsuit, or lease termination.",
        "source_citation": "TX Property Code § 92.056",
        "source_url": "https://statutes.capitol.texas.gov/Docs/PR/htm/PR.92.htm"
    },
    {
        "jurisdiction_name": "texas",
        "issue_type": "structural",
        "notice_period_days": 7,
        "required_notice_language_summary": "Texas Property Code Section 92.056 covers structural issues, such as roof leaks or foundation problems, that affect physical safety.",
        "escalation_path": "Justice Court lawsuit, building inspector filing, or lease termination.",
        "source_citation": "TX Property Code § 92.056",
        "source_url": "https://statutes.capitol.texas.gov/Docs/PR/htm/PR.92.htm"
    },
    {
        "jurisdiction_name": "texas",
        "issue_type": "pest",
        "notice_period_days": 7,
        "required_notice_language_summary": "Under Texas case law and Section 92.056, heavy pest infestations that affect health/safety must be addressed. Notice must state the health risks.",
        "escalation_path": "Justice Court lawsuit or lease termination.",
        "source_citation": "TX Property Code § 92.056",
        "source_url": "https://statutes.capitol.texas.gov/Docs/PR/htm/PR.92.htm"
    },
    {
        "jurisdiction_name": "texas",
        "issue_type": "lock/security",
        "notice_period_days": 3,
        "required_notice_language_summary": "Texas Property Code Section 92.153 requires landlords to install security devices (deadbolts, keyless bolting devices) without request. Repairs must be made within a reasonable time.",
        "escalation_path": "Unilateral lease termination, file suit in JP court, or repair and deduct.",
        "source_citation": "TX Property Code § 92.153 & § 92.162",
        "source_url": "https://statutes.capitol.texas.gov/Docs/PR/htm/PR.92.htm"
    },

    # Florida
    {
        "jurisdiction_name": "florida",
        "issue_type": "heat",
        "notice_period_days": 7,
        "required_notice_language_summary": "Florida Statutes Section 83.51 requires the landlord to comply with building, housing, and health codes. The notice must specify the noncompliance.",
        "escalation_path": "Withhold rent (with 7-day notice) under Florida Statutes Section 83.56, or terminate the rental agreement.",
        "source_citation": "FL Statutes § 83.51 & § 83.56",
        "source_url": "http://www.leg.state.fl.us/statutes/"
    },
    {
        "jurisdiction_name": "florida",
        "issue_type": "mold",
        "notice_period_days": 7,
        "required_notice_language_summary": "Florida Statutes Section 83.51 require landlords to maintain clean and sanitary conditions, covering severe mold that violates local codes.",
        "escalation_path": "7-day notice to withhold rent or lease termination.",
        "source_citation": "FL Statutes § 83.51 & § 83.56",
        "source_url": "http://www.leg.state.fl.us/statutes/"
    },
    {
        "jurisdiction_name": "florida",
        "issue_type": "structural",
        "notice_period_days": 7,
        "required_notice_language_summary": "Florida Statutes Section 83.51 requires the landlord to maintain roofs, windows, doors, and all other structural components in good repair.",
        "escalation_path": "Withhold rent, file building code complaint, or terminate lease.",
        "source_citation": "FL Statutes § 83.51(1)(a)",
        "source_url": "http://www.leg.state.fl.us/statutes/"
    },
    {
        "jurisdiction_name": "florida",
        "issue_type": "pest",
        "notice_period_days": 7,
        "required_notice_language_summary": "Florida Statutes Section 83.51(2)(a) requires the landlord to make reasonable provisions for the extermination of rats, mice, roaches, and bedbugs.",
        "escalation_path": "7-day notice to withhold rent or lease termination.",
        "source_citation": "FL Statutes § 83.51(2)(a)",
        "source_url": "http://www.leg.state.fl.us/statutes/"
    },
    {
        "jurisdiction_name": "florida",
        "issue_type": "lock/security",
        "notice_period_days": 7,
        "required_notice_language_summary": "Florida Statutes Section 83.51 requires locks on doors and windows to be kept in good working order.",
        "escalation_path": "7-day notice to terminate lease, or file civil suit for damages.",
        "source_citation": "FL Statutes § 83.51(1)(b)",
        "source_url": "http://www.leg.state.fl.us/statutes/"
    },

    # Illinois
    {
        "jurisdiction_name": "illinois",
        "issue_type": "heat",
        "notice_period_days": 3,
        "required_notice_language_summary": "Under Chicago Residential Landlord and Tenant Ordinance (RLTO) or Illinois statewide laws, heat must be provided. Notice must state the emergency nature of no heat.",
        "escalation_path": "Under Chicago RLTO Section 5-12-110, tenant can procure heat and deduct, sue for damages, or withhold portion of rent if landlord doesn't fix in 72 hours.",
        "source_citation": "Chicago RLTO § 5-12-110(g)",
        "source_url": "https://www.chicago.gov/"
    },
    {
        "jurisdiction_name": "illinois",
        "issue_type": "mold",
        "notice_period_days": 14,
        "required_notice_language_summary": "Illinois Implied Warranty of Habitability covers health hazards like severe mold. Notice must describe mold location and health impacts.",
        "escalation_path": "Code enforcement complaint, rent withholding, or lawsuit for breach of warranty.",
        "source_citation": "IL Warranty of Habitability (Common Law)",
        "source_url": "https://www.illinoislegalaid.org/"
    },
    {
        "jurisdiction_name": "illinois",
        "issue_type": "structural",
        "notice_period_days": 14,
        "required_notice_language_summary": "Chicago RLTO Section 5-12-110 requires the landlord to maintain floors, walls, ceilings, and roofs in good repair. Notice must detail the structural defect.",
        "escalation_path": "File complaint with Chicago Building Department, withhold rent, or terminate lease.",
        "source_citation": "Chicago RLTO § 5-12-110",
        "source_url": "https://www.chicago.gov/"
    },
    {
        "jurisdiction_name": "illinois",
        "issue_type": "pest",
        "notice_period_days": 14,
        "required_notice_language_summary": "Chicago RLTO mandates extermination of rodents and insects. The tenant must notify the landlord of pest activity.",
        "escalation_path": "Chicago 311 code enforcement complaint, rent reduction, or repair and deduct.",
        "source_citation": "Chicago RLTO § 5-12-110(a)",
        "source_url": "https://www.chicago.gov/"
    },
    {
        "jurisdiction_name": "illinois",
        "issue_type": "lock/security",
        "notice_period_days": 14,
        "required_notice_language_summary": "Chicago RLTO requires deadbolts on entry doors. Notice must describe the security failure.",
        "escalation_path": "File building code complaint, terminate lease, or repair-and-deduct.",
        "source_citation": "Chicago RLTO § 5-12-110(f)",
        "source_url": "https://www.chicago.gov/"
    },

    # Washington
    {
        "jurisdiction_name": "washington",
        "issue_type": "heat",
        "notice_period_days": 1, # RCW 59.18.070 (1) specifies 24 hours for heat or hot/cold water
        "required_notice_language_summary": "Under RCW 59.18.070, the landlord must commence repairs on heating or water systems within 24 hours of written notice.",
        "escalation_path": "File code inspection request with city, terminate tenancy immediately via RCW 59.18.090, or use Repair-and-Deduct under RCW 59.18.100.",
        "source_citation": "RCW 59.18.070(1)",
        "source_url": "https://app.leg.wa.gov/rcw/default.aspx?cite=59.18.070"
    },
    {
        "jurisdiction_name": "washington",
        "issue_type": "mold",
        "notice_period_days": 10,
        "required_notice_language_summary": "RCW 59.18.060 requires landlords to control mold. Written notice must describe the mold condition.",
        "escalation_path": "Code enforcement, lease termination, or repair-and-deduct after 10 days.",
        "source_citation": "RCW 59.18.060 & RCW 59.18.070(3)",
        "source_url": "https://app.leg.wa.gov/rcw/default.aspx?cite=59.18.070"
    },
    {
        "jurisdiction_name": "washington",
        "issue_type": "structural",
        "notice_period_days": 2, # RCW 59.18.070 (2) specifies 48 hours for structural/hazards
        "required_notice_language_summary": "Under RCW 59.18.070(2), the landlord must commence repairs on structural elements or major hazards within 48 hours.",
        "escalation_path": "Code inspection request, lease termination, or escrow filing.",
        "source_citation": "RCW 59.18.070(2)",
        "source_url": "https://app.leg.wa.gov/rcw/default.aspx?cite=59.18.070"
    },
    {
        "jurisdiction_name": "washington",
        "issue_type": "pest",
        "notice_period_days": 10,
        "required_notice_language_summary": "RCW 59.18.060 requires extermination unless caused by tenant. General notice period is 10 days.",
        "escalation_path": "Code inspection, lease termination, or repair-and-deduct.",
        "source_citation": "RCW 59.18.060(4) & RCW 59.18.070(3)",
        "source_url": "https://app.leg.wa.gov/rcw/default.aspx?cite=59.18.070"
    },
    {
        "jurisdiction_name": "washington",
        "issue_type": "lock/security",
        "notice_period_days": 10,
        "required_notice_language_summary": "RCW 59.18.060(6) requires working locks on all entry doors and windows.",
        "escalation_path": "Code enforcement, lease termination, or repair-and-deduct.",
        "source_citation": "RCW 59.18.060(6) & RCW 59.18.070(3)",
        "source_url": "https://app.leg.wa.gov/rcw/default.aspx?cite=59.18.070"
    }
]

def seed_db():
    print("Initializing Database...")
    init_db()
    db = SessionLocal()
    try:
        # Check if rules already exist to prevent duplicate seeding
        existing = db.query(JurisdictionRule).first()
        if existing:
            print("Rules already seeded in database.")
            return

        print("Seeding jurisdiction rules...")
        for rule_data in RULES_SEED:
            rule = JurisdictionRule(**rule_data)
            db.add(rule)
        db.commit()
        print("Database seeded successfully.")
    except Exception as e:
        print(f"Error seeding database: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    seed_db()
