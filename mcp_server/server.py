import os
import sqlite3
import json
import logging
from mcp.server.fastmcp import FastMCP

# Setup logging to stderr because stdio transport uses stdin/stdout for JSON-RPC
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("jurisdiction-rules-server")

mcp = FastMCP("Jurisdiction Rules Server")

DEFAULT_DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend", "repair_clock.db"))

# High-fidelity fallback rule dataset in case SQLite DB isn't seeded/reachable yet
FALLBACK_RULES = {
    "california": {
        "heat": {
            "notice_period_days": 1, # Immediate emergency (usually 24 hours)
            "required_notice_language_summary": "Under CA Civil Code Section 1941.1 and 1942, landlord must maintain habitable heating facilities. Notice must state the lack of heat makes premises untenantable.",
            "escalation_path": "File complaint with local housing code enforcement agency (e.g., LAHD in Los Angeles), repair and deduct (up to one month's rent, max twice a year), or rent withholding.",
            "source_citation": "CA Civil Code § 1941.1, § 1942",
            "source_url": "https://leginfo.legislature.ca.gov/"
        },
        "mold": {
            "notice_period_days": 30,
            "required_notice_language_summary": "Under CA Health and Safety Code Section 17920.3, visible mold that endangers health must be remediated. Notice must specify mold locations.",
            "escalation_path": "Code enforcement agency inspection, rent escrow, or civil suit for breach of implied warranty of habitability.",
            "source_citation": "CA Health & Safety Code § 17920.3",
            "source_url": "https://leginfo.legislature.ca.gov/"
        },
        "structural": {
            "notice_period_days": 30,
            "required_notice_language_summary": "CA Civil Code § 1941.1 requires waterproofed walls/roof and intact windows/doors. Notice must cite specific structural defects.",
            "escalation_path": "Code enforcement inspection, repair-and-deduct, or civil lawsuit.",
            "source_citation": "CA Civil Code § 1941.1(a)",
            "source_url": "https://leginfo.legislature.ca.gov/"
        },
        "pest": {
            "notice_period_days": 14,
            "required_notice_language_summary": "Premises must be free from debris, filth, rubbish, garbage, rodents, and vermin. Notice must document infestation areas.",
            "escalation_path": "Local county health department report, code enforcement, or repair-and-deduct.",
            "source_citation": "CA Civil Code § 1941.1(a)(6)",
            "source_url": "https://leginfo.legislature.ca.gov/"
        },
        "lock/security": {
            "notice_period_days": 7,
            "required_notice_language_summary": "CA Civil Code § 1941.3 requires working deadbolt locks on main doors and window locks. Notice must specify broken/missing locks.",
            "escalation_path": "Police report if breach occurred, repair-and-deduct, or code enforcement.",
            "source_citation": "CA Civil Code § 1941.3",
            "source_url": "https://leginfo.legislature.ca.gov/"
        }
    },
    "new_york": {
        "heat": {
            "notice_period_days": 1, # NY Heat Season rules require immediate fix (24 hours)
            "required_notice_language_summary": "NY Real Property Law Section 235-b and NYC Housing Maintenance Code Section 27-2029 require landlords to maintain heat (min 68°F during day when outdoor temp < 55°F).",
            "escalation_path": "Call 311 (in NYC), file Tenant Harassment / Heat Complaint with DHCR, or initiate an HP Action in Housing Court.",
            "source_citation": "NY Real Property Law § 235-b, NYC HMC § 27-2029",
            "source_url": "https://www.nysenate.gov/legislation/laws/RPN/235-B"
        },
        "mold": {
            "notice_period_days": 14,
            "required_notice_language_summary": "NYC Local Law 55 of 2018 requires landlords to keep properties free of indoor mold. Notice must document mold presence.",
            "escalation_path": "File 311 complaint, HPD inspection, or file HP Action in NYC Housing Court.",
            "source_citation": "NYC Admin. Code § 27-2017.1 (Local Law 55)",
            "source_url": "https://www1.nyc.gov/site/hpd/services-and-information/tenant-rights-and-responsibilities.page"
        },
        "structural": {
            "notice_period_days": 21,
            "required_notice_language_summary": "Implied Warranty of Habitability (RPL 235-b) guarantees safe, livable structural conditions. Notice must describe leakage or damage.",
            "escalation_path": "File HP Action, code enforcement inspection, or rent withholding in escrow.",
            "source_citation": "NY Real Property Law § 235-b",
            "source_url": "https://www.nysenate.gov/legislation/laws/RPN/235-B"
        },
        "pest": {
            "notice_period_days": 14,
            "required_notice_language_summary": "NYC Local Law 55 of 2018 requires landlords to keep properties free of pests (mice, rats, cockroaches). Notice must detail infested spots.",
            "escalation_path": "File 311 complaint, DHCR rent reduction application for decrease in services, or HP Action.",
            "source_citation": "NYC Admin. Code § 27-2017.1",
            "source_url": "https://www1.nyc.gov/"
        },
        "lock/security": {
            "notice_period_days": 3,
            "required_notice_language_summary": "NY Multiple Dwelling Law Section 50-a requires working intercoms, self-closing doors, and heavy deadbolt locks.",
            "escalation_path": "HP Action in Housing Court, code inspection, or local police precinct notification.",
            "source_citation": "NY Multiple Dwelling Law § 50-a",
            "source_url": "https://www.nysenate.gov/"
        }
    }
}

def clean_name(val: str) -> str:
    """Helper to clean and normalize jurisdiction name for match lookup."""
    if not val:
        return ""
    val = val.lower().strip()
    # Handle New York, NY, NYC
    if val in ["ny", "nyc", "new york city", "new york state", "new_york", "new york"]:
        return "new_york"
    if val in ["ca", "california", "los angeles", "la", "san francisco", "sf"]:
        return "california"
    return val

def query_db(jurisdiction: str, issue_type: str) -> dict:
    """Queries the SQLite database for jurisdiction rules. Falls back to memory dict."""
    cleaned_j = clean_name(jurisdiction)
    cleaned_i = issue_type.lower().strip() if issue_type else "standard"
    
    db_path = os.environ.get("REPAIRCLOCK_DB_PATH", DEFAULT_DB_PATH)
    logger.info(f"Querying DB at {db_path} for {cleaned_j} / {cleaned_i}")
    
    if os.path.exists(db_path):
        try:
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            # Try to query the table
            cursor.execute("""
                SELECT notice_period_days, required_notice_language_summary, escalation_path, source_citation, source_url
                FROM jurisdiction_rules
                WHERE LOWER(jurisdiction_name) LIKE ? AND LOWER(issue_type) = ?
            """, (f"%{cleaned_j}%", cleaned_i))
            
            row = cursor.fetchone()
            conn.close()
            if row:
                logger.info("Found match in database.")
                return dict(row)
        except Exception as e:
            logger.error(f"Error querying database: {e}")
            
    # Fallback to local hardcoded set
    logger.info("Falling back to built-in rules dataset.")
    j_rules = FALLBACK_RULES.get(cleaned_j, {})
    # If exact issue not found, default to a standard/mold notice or first issue found, or return standard fallback
    if cleaned_i in j_rules:
        return j_rules[cleaned_i]
    
    # Try finding any issue as fallback
    if j_rules:
        return list(j_rules.values())[0]
        
    return {}

@mcp.tool()
def get_notice_period(jurisdiction: str, issue_type: str) -> str:
    """
    Get the legal notice period (in days) and required notice details for a given jurisdiction and issue type.
    
    Args:
        jurisdiction (str): The state or city (e.g., 'california', 'new_york').
        issue_type (str): The type of issue (e.g., 'heat', 'mold', 'structural', 'pest', 'lock/security').
    """
    rule = query_db(jurisdiction, issue_type)
    if not rule:
        return json.dumps({
            "success": False,
            "error": f"Jurisdiction '{jurisdiction}' is not supported at this time. Supported jurisdictions include California and New York."
        })
    
    return json.dumps({
        "success": True,
        "jurisdiction": jurisdiction,
        "issue_type": issue_type,
        "notice_period_days": rule["notice_period_days"],
        "required_notice_language_summary": rule["required_notice_language_summary"],
        "source_citation": rule["source_citation"],
        "source_url": rule["source_url"]
    })

@mcp.tool()
def get_escalation_path(jurisdiction: str, issue_type: str) -> str:
    """
    Get the escalation path (next legal tier) for a given jurisdiction and issue type if a landlord fails to respond.
    
    Args:
        jurisdiction (str): The state or city (e.g., 'california', 'new_york').
        issue_type (str): The type of issue (e.g., 'heat', 'mold', 'structural', 'pest', 'lock/security').
    """
    rule = query_db(jurisdiction, issue_type)
    if not rule:
        return json.dumps({
            "success": False,
            "error": f"Jurisdiction '{jurisdiction}' is not supported."
        })
        
    return json.dumps({
        "success": True,
        "jurisdiction": jurisdiction,
        "issue_type": issue_type,
        "escalation_path": rule["escalation_path"],
        "source_citation": rule["source_citation"],
        "source_url": rule["source_url"]
    })

if __name__ == "__main__":
    mcp.run()
