# RepairClock Fullstack AI Agent

> "Your landlord has a deadline. Now it has teeth."

**RepairClock** is a multi-agent AI system built to help tenants force landlords to resolve property repairs by tracking statutory notice deadlines and automatically generating legal escalations when landlords go silent.

This application is designed for mobile-first, comforting user experience while dealing with high-stress landlord-tenant disputes.

---

## 🛠️ Tech Stack
- **Frontend**: React + Tailwind CSS (Single Page Application, mobile-first, clean and reassuring warm pastel theme).
- **Backend**: FastAPI (Python) serving APIs and static files.
- **AI Engine**: Gemini API (via Google AI Studio / `gemini-2.5-flash` model).
- **Agent Architecture**: Code-first multi-agent system simulating Google Agent Development Kit (ADK) with progressive disclosure skills.
- **Database**: SQLite (`backend/repair_clock.db`) seeded with real US statutory rules.
- **Background Scheduler**: APScheduler locally (runs daily checking notice expiry, designed to migrate to Cloud Scheduler + Cloud Run Jobs).
- **Document Exporter**: PDF document generation using `reportlab`.
- **MCP Server**: Standalone Model Context Protocol (MCP) server `jurisdiction-rules-server` acting as the sole rules database provider for LLM agents.

---

## 🎓 Course Concepts Demonstrated

| Course Concept | Implementation File/Folder | Description |
| :--- | :--- | :--- |
| **Multi-agent System (ADK)** | [backend/agents/](file:///c:/Users/HP/OneDrive/Desktop/Repair%20Clock/backend/agents/) | 4 independent agents: Orchestrator (manages states), Intake (interviews & classifies), Watchdog (background schedules), and Escalation (drafts complaints). See state machine in [orchestrator.py](file:///c:/Users/HP/OneDrive/Desktop/Repair%20Clock/backend/agents/orchestrator.py). |
| **MCP Server** | [mcp_server/](file:///c:/Users/HP/OneDrive/Desktop/Repair%20Clock/mcp_server/) | Standalone process exposing `get_notice_period` and `get_escalation_path` tools, backed by SQLite. Agents call it via standard stdio transport as their ONLY way of reading rules. |
| **Agent Skills** | [skills/](file:///c:/Users/HP/OneDrive/Desktop/Repair%20Clock/skills/) | Progressive-disclosure pattern. The Intake Agent loads the specific `SKILL.md` (e.g. [california/SKILL.md](file:///c:/Users/HP/OneDrive/Desktop/Repair%20Clock/skills/california/SKILL.md)) depending on tenant's location, expanding its capabilities. |
| **Security & Guardrails** | [backend/agents/intake.py](file:///c:/Users/HP/OneDrive/Desktop/Repair%20Clock/backend/agents/intake.py) | Cites database-traceable statutes only; rejects unsupported states; injects mandatory legal disclaimers; gates all external submissions with manual "Approve" clicks. |
| **Deployability** | See deployment guides | Easily ready for containerized deploy on Google Cloud Run (backend & watchdog daemon) and Firebase Hosting (frontend). |

---

## 📂 Repository Structure

- `backend/`: FastAPI application server.
  - `agents/`: Implementation of the 4 agents (Orchestrator, Intake, Watchdog, Escalation).
  - `database.py`, `models.py`, `database_setup.py`: SQLite SQLAlchemy data layer and initial rules seed.
  - `mcp_client.py`: Class to spawn and invoke tools from the standalone MCP server.
- `mcp_server/`: Standalone FastMCP server script, README, and dependencies.
- `skills/`: Markdown skill sheets for seeded states (CA, NY, TX, FL, IL, WA).
- `frontend/`: Single Page HTML + React app templates & stylesheets.
- `tests/`: Automated evaluation script (`test_evals.py`) verifying guardrails.

---

## 🚀 Running Locally

### 1. Setup Environment
Ensure Python 3.10+ is installed. Clone the repository and configure your `.env` file:
```bash
# In the root directory
# Set your Gemini API key (optional - system falls back to mock logic if unset)
echo "GEMINI_API_KEY=your_key_here" > .env
```

### 2. Install Dependencies
Initialize virtual environment and install packages:
```bash
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Initialize & Seed Database
Build schemas and seed 6 states with real statutory regulations:
```bash
python backend/database_setup.py
```

### 4. Start the Application
Run the FastAPI backend server (which mounts and hosts the static React frontend at root `http://127.0.0.1:8000/`):
```bash
python backend/main.py
```
Open `http://127.0.0.1:8000/` in your browser.

---

## 🧪 Running Evaluations
A suite of 9 automated test scenarios verifies severity classification, rules lookup from the rules engine, disclaimer injection, and graceful unsupported location refusals:
```bash
pytest tests/test_evals.py
```
*(Or run `python tests/test_evals.py` to trigger direct prints)*.
