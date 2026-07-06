import os
import sys
import json
import logging
from mcp import StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp import ClientSession

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("mcp_client")

# Build target paths for server
SERVER_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "mcp_server", "server.py"))
# Ensure database path matches where the backend is running
DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "repair_clock.db"))

async def query_mcp_server(tool_name: str, arguments: dict) -> dict:
    """
    Connects to the jurisdiction-rules-server over stdio and executes the requested tool.
    This acts as the exclusive mechanism for Intake and Escalation Agents to read jurisdiction rules.
    """
    # Use the active python interpreter to run the server
    python_executable = sys.executable
    
    # Configure parameters to spawn the MCP server
    server_params = StdioServerParameters(
        command=python_executable,
        args=[SERVER_PATH],
        env={
            **os.environ,
            "REPAIRCLOCK_DB_PATH": DB_PATH
        }
    )
    
    logger.info(f"Connecting to MCP server at: {SERVER_PATH}")
    logger.info(f"Using DB_PATH: {DB_PATH}")
    
    try:
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                
                logger.info(f"Calling MCP tool: {tool_name} with args: {arguments}")
                result = await session.call_tool(tool_name, arguments)
                
                # Check for content list or error response
                if result and result.content:
                    text_content = result.content[0].text
                    logger.info(f"MCP server response: {text_content}")
                    return json.loads(text_content)
                else:
                    return {"success": False, "error": "Empty response from MCP server"}
    except Exception as e:
        logger.error(f"Error communicating with MCP server: {e}")
        return {"success": False, "error": f"Failed to connect to rules server: {str(e)}"}
