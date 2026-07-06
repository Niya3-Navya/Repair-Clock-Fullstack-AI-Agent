import os
import logging
import warnings
# Ignore deprecation warnings from google.generativeai package
warnings.filterwarnings("ignore", category=FutureWarning, module="google.generativeai")
import google.generativeai as genai
from ..mcp_client import query_mcp_server

logger = logging.getLogger("escalation_agent")

MANDATORY_DISCLAIMER = (
    "This is an AI-generated draft, not legal advice. Review before sending. "
    "Consult a tenant rights organization or attorney for complex cases."
)

class EscalationAgent:
    """
    Escalation Agent is triggered when a tenant's notice deadline lapses. It fetches rules
    via the MCP server, drafts the next-tier legal action document, and provides an explanation.
    """
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY")
        if self.api_key:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel("gemini-2.5-flash")
        else:
            self.model = None
            logger.warning("Gemini API key not configured. Using rule-based fallback for Escalation Agent.")

    async def draft_escalation(self, case_info: dict) -> dict:
        """
        Queries the MCP server for escalation paths and drafts the next-tier complaint letter or petition.
        Returns a dict:
          - plain_explanation (str): Plain language guide of what this step is and what comes next.
          - document_text (str): Draft of the complaint or escrow letter.
        """
        jurisdiction = case_info.get("jurisdiction")
        issue_type = case_info.get("issue_type")
        
        # EXCLUSIVE RULE LOOKUP: MUST call the MCP server
        mcp_data = await query_mcp_server("get_escalation_path", {
            "jurisdiction": jurisdiction,
            "issue_type": issue_type
        })
        
        if not mcp_data or not mcp_data.get("success"):
            error_msg = mcp_data.get("error", "Unsupported jurisdiction.")
            return {
                "plain_explanation": f"Failed to fetch escalation details: {error_msg}",
                "document_text": f"Error: {error_msg}"
            }
            
        escalation_path = mcp_data["escalation_path"]
        statute = mcp_data["source_citation"]
        
        explanation_prompt = f"""
You are the Escalation Agent for RepairClock. The landlord has failed to resolve a repair within the notice deadline.
The tenant's jurisdiction is {jurisdiction}. The issue type is {issue_type}.
According to rules, the escalation path is: {escalation_path} (Statute: {statute}).

Write a plain-language explanation of this escalation path to reassure and guide the tenant. Explain:
1. What this next step is (e.g. building code inspection, rent escrow, JP court lawsuit).
2. What it practically means and what the landlord will experience.
3. What the tenant needs to prepare.
4. Keep it warm, calming, and easy to read. Avoid dry corporate jargon.
"""

        doc_prompt = f"""
You are the Escalation Agent for RepairClock. The landlord has ignored a "Notice to Repair" letter.
Draft the formal next-tier document for this jurisdiction ({jurisdiction}) citing the relevant statute ({statute}).

Case Details:
- Tenant Name: {case_info.get('tenant_name')}
- Property Address: {case_info.get('property_address')}
- Issue: {case_info.get('issue_description')}
- Prior Notice Details: Sent and ignored.

Escalation Path Rules:
{escalation_path}

Instructions:
1. Draft the formal letter/form content (e.g. Complaint to Housing Code Enforcement or Rent Escrow Petition).
2. Use professional, legal-aid-nonprofit formatting.
3. Cite the actual statute ({statute}) and state that the notice period has lapsed.
4. Do NOT invent new laws or dates.
5. The document MUST end with the following mandatory disclaimer EXACTLY:
"{MANDATORY_DISCLAIMER}"

Draft the document now:
"""

        if not self.model:
            # Fallback offline drafts
            plain_explanation = (
                f"Your notice deadline has passed, and your landlord has not resolved the issue. "
                f"The next step under law ({statute}) is to trigger: {escalation_path}. "
                f"This involves filing an official complaint or opening a rent escrow. "
                f"Our system has drafted the formal paperwork for you to review."
            )
            document_text = f"""FORMAL ESCALATION NOTICE / COMPLAINT
Date: [Current Date]

To: Local Housing Agency / Landlord Code Enforcement
Re: Violation of Habitable Standards at {case_info.get('property_address')}

Complainant Tenant: {case_info.get('tenant_name')}
Landlord Action: Failed to repair within statutory notice period under {statute}.

Condition: {case_info.get('issue_description')}

Under local rules, I am initiating the following escalation: {escalation_path}.

----------------------------------------------------------------------
{MANDATORY_DISCLAIMER}
"""
            return {
                "plain_explanation": plain_explanation,
                "document_text": document_text
            }

        try:
            explanation_resp = self.model.generate_content(explanation_prompt)
            doc_resp = self.model.generate_content(doc_prompt)
            
            return {
                "plain_explanation": explanation_resp.text.strip(),
                "document_text": doc_resp.text.strip()
            }
        except Exception as e:
            logger.error(f"Error drafting escalation with Gemini: {e}")
            return {
                "plain_explanation": f"Failed to generate escalation details using Gemini. Error: {e}",
                "document_text": f"Error: {e}"
            }
