import os
import json
import logging
import warnings
# Ignore deprecation warnings from google.generativeai package
warnings.filterwarnings("ignore", category=FutureWarning, module="google.generativeai")
import google.generativeai as genai
from ..mcp_client import query_mcp_server

logger = logging.getLogger("intake_agent")

MANDATORY_DISCLAIMER = (
    "This is an AI-generated draft, not legal advice. Review before sending. "
    "Consult a tenant rights organization or attorney for complex cases."
)

class IntakeAgent:
    """
    Intake Agent interviews the tenant about their repair issue, classifies severity,
    identifies jurisdiction, calls MCP server for notice rules, and drafts the initial notice.
    """
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY")
        if self.api_key:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel("gemini-2.5-flash")
        else:
            self.model = None
            logger.warning("Gemini API key not configured. Using rule-based fallback for Intake Agent.")

    def _load_skill(self, jurisdiction: str) -> str:
        """Loads the jurisdiction-specific skill markdown file (progressive disclosure)."""
        if not jurisdiction:
            return ""
        
        # Normalize name
        norm = jurisdiction.lower().strip().replace(" ", "_")
        if norm in ["ca", "california", "los_angeles"]:
            norm = "california"
        elif norm in ["ny", "nyc", "new_york", "new_york_city"]:
            norm = "new_york"
        elif norm in ["tx", "texas", "austin"]:
            norm = "texas"
        elif norm in ["fl", "florida", "miami"]:
            norm = "florida"
        elif norm in ["il", "illinois", "chicago"]:
            norm = "illinois"
        elif norm in ["wa", "washington", "seattle"]:
            norm = "washington"
            
        skill_path = os.path.abspath(os.path.join(
            os.path.dirname(__file__), "..", "..", "skills", norm, "SKILL.md"
        ))
        
        if os.path.exists(skill_path):
            try:
                with open(skill_path, "r", encoding="utf-8") as f:
                    return f.read()
            except Exception as e:
                logger.error(f"Error loading skill file at {skill_path}: {e}")
        return ""

    async def run_chat(self, history: list, new_message: str, jurisdiction_detected: str = None) -> dict:
        """
        Runs the conversational intake flow with the tenant.
        Returns a dict with:
          - reply (str): message to display to tenant
          - severity (str): classified severity (Emergency, Urgent, Standard)
          - jurisdiction (str): normalized jurisdiction
          - issue_type (str): pest, mold, heat, etc.
          - ready_to_draft (bool): is all details collected
        """
        # Load skill guide if we know the jurisdiction
        skill_content = self._load_skill(jurisdiction_detected) if jurisdiction_detected else ""
        
        system_instruction = f"""
You are the Intake Agent for RepairClock. Your task is to interview the tenant about their repair issues.
You must gather the following key information:
1. What is broken?
2. How long has it been broken?
3. Has the landlord been notified before?
4. Tenant's city and state (jurisdiction).
5. Do they have any evidence/photos? (Just ask them if they have any, simulated).

Instructions:
- Be warm, reassuring, and clear. Dealing with landlord issues is highly stressful.
- Classify the severity of the issue:
  - Emergency: Safety-critical (e.g. no heat in winter, active gas/water leaks, no lock on entry doors).
  - Urgent: Major issues (e.g. active mold growth, minor pests, non-functioning appliances).
  - Standard: Normal repairs (e.g. dripping faucet, broken interior doors).
- Classify the issue type: "heat", "mold", "structural", "pest", or "lock/security".
- If the tenant states they are in an unsupported jurisdiction (i.e. not CA, NY, TX, FL, IL, or WA), respond gracefully, citing that RepairClock only supports CA, NY, TX, FL, IL, and WA, and refuse to proceed.
- Once you have enough details (what is broken, how long, landlord notified, jurisdiction, severity, issue type), set ready_to_draft to true.

{skill_content if skill_content else "No jurisdiction skill loaded yet. Ask where they are located."}

You MUST output your response in valid JSON format. Follow this schema exactly:
{{
  "reply": "Your next conversational message to the user.",
  "severity": "Emergency" | "Urgent" | "Standard" | null,
  "jurisdiction": "california" | "new_york" | "texas" | "florida" | "illinois" | "washington" | null,
  "issue_type": "heat" | "mold" | "structural" | "pest" | "lock/security" | null,
  "ready_to_draft": true | false
}}
"""
        # Build prompt messages
        prompt_msgs = [{"role": "system", "content": system_instruction}]
        for h in history:
            prompt_msgs.append({"role": h["role"], "content": h["content"]})
        prompt_msgs.append({"role": "user", "content": new_message})

        if not self.model:
            # Fallback when Gemini API is unavailable (rule-based mock)
            return self._fallback_chat(new_message, history, jurisdiction_detected)

        try:
            # Use gemini-2.5-flash with structured output
            chat_context = ""
            for m in prompt_msgs:
                chat_context += f"{m['role'].upper()}: {m['content']}\n\n"
            
            response = self.model.generate_content(
                chat_context + "\nOutput your JSON response now:",
                generation_config={"response_mime_type": "application/json"}
            )
            data = json.loads(response.text.strip())
            return data
        except Exception as e:
            logger.error(f"Error calling Gemini: {e}")
            return self._fallback_chat(new_message, history, jurisdiction_detected)

    def _fallback_chat(self, new_message: str, history: list, current_j: str) -> dict:
        """Offline fallback parsing user message to proceed without API key."""
        msg = new_message.lower()
        
        # Simple parser
        severity = "Standard"
        issue_type = "structural"
        jurisdiction = current_j or "california"
        
        if "heat" in msg or "cold" in msg or "freeze" in msg:
            severity = "Emergency"
            issue_type = "heat"
        elif "mold" in msg:
            severity = "Urgent"
            issue_type = "mold"
        elif "bug" in msg or "pest" in msg or "rat" in msg or "mice" in msg or "roach" in msg:
            severity = "Urgent"
            issue_type = "pest"
        elif "lock" in msg or "security" in msg or "key" in msg:
            severity = "Emergency"
            issue_type = "lock/security"
        elif "leak" in msg or "roof" in msg or "crack" in msg or "structural" in msg:
            severity = "Urgent"
            issue_type = "structural"
            
        # Parse jurisdiction using word boundaries to prevent substring matching bugs (e.g. 'wa' matching 'walls')
        import re
        jurisdiction_mappings = [
            ("california", "california"), ("ca", "california"),
            ("new york", "new_york"), ("ny", "new_york"), ("nyc", "new_york"),
            ("texas", "texas"), ("tx", "texas"),
            ("florida", "florida"), ("fl", "florida"),
            ("illinois", "illinois"), ("il", "illinois"),
            ("washington", "washington"), ("wa", "washington")
        ]
        for pattern, j_val in jurisdiction_mappings:
            if re.search(r'\b' + re.escape(pattern) + r'\b', msg):
                jurisdiction = j_val

                    
        # Check if they mentions unsupported jurisdiction
        if "ohio" in msg or "boston" in msg or "massachusetts" in msg or "oregon" in msg:
            return {
                "reply": "I'm sorry, but RepairClock currently only supports California, New York, Texas, Florida, Illinois, and Washington. I cannot generate drafts for other jurisdictions at this time.",
                "severity": None,
                "jurisdiction": None,
                "issue_type": None,
                "ready_to_draft": False
            }

        # Count history turns to simulate intake
        turns = len([h for h in history if h["role"] == "user"])
        if turns < 3:
            questions = [
                "Which state or city are you located in, and is it heat, mold, pest, or structural related?",
                "How long has this issue been going on, and have you already notified your landlord?",
                "Could you please share your full name, email, and the property address so we can prepare the notice?"
            ]
            next_q = questions[turns]
            return {
                "reply": f"Thank you for sharing. {next_q}",
                "severity": severity,
                "jurisdiction": jurisdiction,
                "issue_type": issue_type,
                "ready_to_draft": False
            }
        
        return {
            "reply": "I have gathered all the necessary details. I will now generate your Notice to Repair letter.",
            "severity": severity,
            "jurisdiction": jurisdiction,
            "issue_type": issue_type,
            "ready_to_draft": True
        }

    async def draft_notice(self, case_info: dict) -> str:
        """
        Drafts the "Notice to Repair" letter using rules fetched exclusively from the MCP server.
        """
        jurisdiction = case_info.get("jurisdiction")
        issue_type = case_info.get("issue_type")
        
        # EXCLUSIVE RULE LOOKUP: MUST call the MCP server
        mcp_rules = await query_mcp_server("get_notice_period", {
            "jurisdiction": jurisdiction,
            "issue_type": issue_type
        })
        
        if not mcp_rules or not mcp_rules.get("success"):
            error_msg = mcp_rules.get("error", "Unsupported jurisdiction.")
            return f"Error: {error_msg}. RepairClock cannot draft a notice for this case."
            
        notice_days = mcp_rules["notice_period_days"]
        statute = mcp_rules["source_citation"]
        req_lang = mcp_rules["required_notice_language_summary"]
        
        prompt = f"""
You are the Intake Agent for RepairClock. Your task is to draft a formal "Notice to Repair" letter based on the following case information and rules.

Case Information:
- Tenant Name: {case_info.get('tenant_name')}
- Property Address: {case_info.get('property_address')}
- Jurisdiction: {case_info.get('jurisdiction')}
- Issue Description: {case_info.get('issue_description')}
- Classified Severity: {case_info.get('severity')}

Rules (from Jurisdiction Rules database):
- Required Notice Period: {notice_days} days
- Required Legal Citation: {statute}
- Required Notice Details: {req_lang}

Instructions:
1. Address the landlord professionally.
2. State the tenant name and property address clearly.
3. Describe the repair issue in details, highlighting the date it started.
4. Cite the official statute ({statute}) and state that the landlord has {notice_days} days to begin or complete repairs as required by law.
5. Do NOT invent any laws or dates.
6. The letter MUST end with the following mandatory disclaimer EXACTLY:
"{MANDATORY_DISCLAIMER}"

Draft the notice letter now:
"""
        if not self.model:
            # Fallback offline generator
            return f"""FORMAL NOTICE TO REPAIR
Date: [Current Date]

To: Landlord/Property Manager
Property Address: {case_info.get('property_address')}

Dear Landlord,

This letter constitutes formal written notice that the following condition exists in the apartment of tenant {case_info.get('tenant_name')}:
{case_info.get('issue_description')}

Under {statute}, you are required to maintain a habitable dwelling. Specifically: {req_lang}. You have {notice_days} days to repair this condition. If this issue is not resolved, I reserve the right to escalate this matter to local code enforcement or pursue other legal remedies.

Sincerely,
{case_info.get('tenant_name')}

----------------------------------------------------------------------
{MANDATORY_DISCLAIMER}
"""

        try:
            response = self.model.generate_content(prompt)
            return response.text.strip()
        except Exception as e:
            logger.error(f"Error drafting notice with Gemini: {e}")
            return f"Error drafting letter: {e}"
