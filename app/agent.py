# ruff: noqa
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import sys
import os
import datetime
import logging
import re
import json
from zoneinfo import ZoneInfo
from typing import Any, Optional

from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.workflow import Workflow, Edge, START, node
from google.adk.events import RequestInput
from google.adk.events.event import Event
from google.adk.tools import AgentTool
from google.adk.agents.context import Context
from google.genai import types

from mcp import StdioServerParameters
from google.adk.tools.mcp_tool import StdioConnectionParams, McpToolset

from app.config import config

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("auto_caretaker")

# Initialize Gemini Model
model_instance = Gemini(
    model=config.model,
    retry_options=types.HttpRetryOptions(attempts=3),
)

# -----------------------------------------------------------------------------
# MCP Toolset Initialization
# -----------------------------------------------------------------------------
server_params = StdioServerParameters(
    command=sys.executable,
    args=["-m", "app.mcp_server"],
    env=dict(os.environ),
)
connection_params = StdioConnectionParams(server_params=server_params)
mcp_toolset = McpToolset(connection_params=connection_params)

# -----------------------------------------------------------------------------
# Sub-agents Definition
# -----------------------------------------------------------------------------

# Specialized Diagnostic Agent
diagnostic_agent = LlmAgent(
    name="diagnostic_agent",
    model=model_instance,
    instruction="""You are a vehicle diagnostic specialist.
Your job is to troubleshoot vehicle symptoms and explain dashboard warning lights.
Always use the get_vehicle_diagnostics tool to search for warning light symptoms or OBD-II trouble codes.
Explain the meaning of warning lights (e.g. check engine, ABS, battery) or trouble codes based on tool results.
Recommend actionable next steps (e.g., check gas cap, check oil level, seek immediate service).
If a repair/maintenance service is recommended, advise the user they can schedule it with us.""",
    tools=[mcp_toolset],
)

# Specialized Scheduling Agent
scheduler_agent = LlmAgent(
    name="scheduler_agent",
    model=model_instance,
    instruction="""You are a vehicle service scheduling assistant.
Your job is to help users schedule maintenance or repair appointments.
Use check_calendar_availability to check available slots on a given date.
Use book_service_slot to perform a reservation.
When the user wants to book a service, ask for the vehicle details, date, time, and service type.
Show available slots using check_calendar_availability.
Once the user picks a slot and vehicle details, book it using book_service_slot.
Parse the response of book_service_slot. If booking is successful (returns pending_confirmation status), save the appointment information to the session state (using key 'pending_appointment' as a dictionary with keys: 'vehicle', 'date', 'time', 'service') and tell the user they must confirm the booking.""",
    tools=[mcp_toolset],
)

# Orchestrator Agent
orchestrator_agent = LlmAgent(
    name="orchestrator_agent",
    model=model_instance,
    instruction="""You are the Auto Caretaker Orchestrator.
Your role is to assist the user with vehicle care queries.
- For vehicle diagnostic queries, warning lights, or symptoms, delegate to diagnostic_agent.
- For scheduling, checking service history, listing appointments, delegate to scheduler_agent.
- For general conversation, greet the user and describe what you can do.
Always delegate to the specialized agents when appropriate.""",
    tools=[
        AgentTool(diagnostic_agent),
        AgentTool(scheduler_agent),
    ]
)

# -----------------------------------------------------------------------------
# Workflow Nodes
# -----------------------------------------------------------------------------

@node
def security_checkpoint(ctx: Context, node_input: str) -> str:
    """PII scrubbing and Prompt Injection detection node."""
    cleaned_input = node_input

    # 1. PII Scrubbing
    # Email patterns
    cleaned_input = re.sub(
        r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
        '[REDACTED_EMAIL]',
        cleaned_input
    )
    # Phone number patterns
    cleaned_input = re.sub(
        r'\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b',
        '[REDACTED_PHONE]',
        cleaned_input
    )
    # License plate pattern (simple alphanumeric 6-7 chars)
    cleaned_input = re.sub(
        r'\b[A-Z0-9]{3,4}[- ]?[A-Z0-9]{3,4}\b',
        '[REDACTED_PLATE]',
        cleaned_input
    )

    # 2. Prompt Injection Detection
    injection_patterns = [
        r"ignore.*instruction",
        r"bypass.*rule",
        r"bypass.*prompt",
        r"reveal.*prompt",
        r"system.*prompt",
        r"jailbreak",
        r"dan mode"
    ]
    injection_detected = any(re.search(pat, node_input.lower()) for pat in injection_patterns)

    # 3. Domain-Specific Rule: Prevent Unsafe/Illegal Modifications
    unsafe_patterns = [
        r"hotwire",
        r"bypass.*catalytic",
        r"tamper.*odometer",
        r"disable.*odometer",
        r"defeat.*emission",
        r"bypass.*emission"
    ]
    unsafe_detected = any(re.search(pat, node_input.lower()) for pat in unsafe_patterns)

    # 4. Structured Audit Log
    severity = "INFO"
    if injection_detected:
        severity = "CRITICAL"
    elif unsafe_detected:
        severity = "WARNING"

    audit_log = {
        "timestamp": datetime.datetime.now().isoformat(),
        "input_length": len(node_input),
        "pii_scrubbed": cleaned_input != node_input,
        "injection_detected": injection_detected,
        "unsafe_action_detected": unsafe_detected,
        "severity": severity
    }
    logger.info(f"AUDIT LOG: {json.dumps(audit_log)}")

    # Record security audit log in state
    logs = ctx.state.get("security_audit_logs", [])
    logs.append(audit_log)
    ctx.state["security_audit_logs"] = logs

    # Routing decision
    if injection_detected:
        ctx.route = "SECURITY_EVENT"
        return "Blocked: Potential prompt injection detected."

    if unsafe_detected:
        ctx.route = "SECURITY_EVENT"
        return "Blocked: Requests for dangerous or illegal vehicle modifications are not allowed."

    ctx.route = "clean"
    ctx.state["clean_query"] = cleaned_input
    return cleaned_input

@node
def security_rejection(ctx: Context, node_input: str) -> str:
    """Node that handles formatting security rejection messages."""
    return f"⚠️ Security Alert: {node_input}"

@node(rerun_on_resume=True)
async def orchestrator_node(ctx: Context, node_input: str) -> Any:
    """Orchestrates query and routes to approval if appointment scheduling is requested."""
    # Execute the LLM orchestrator agent
    response = await ctx.run_node(orchestrator_agent, node_input)

    # Check if sub-agent requested an appointment scheduling in ctx.state
    if ctx.state.get("pending_appointment"):
        ctx.route = "needs_approval"
    else:
        ctx.route = "direct_response"

    return response

@node(rerun_on_resume=True)
async def human_approval(ctx: Context, node_input: Any) -> Any:
    """Pauses workflow for human-in-the-loop appointment confirmation."""
    interrupt_id = "confirm_appointment"
    user_response = ctx.resume_inputs.get(interrupt_id)

    if user_response is not None:
        # The user has responded to the interrupt request
        approved = user_response.get("approved", False)
        pending = ctx.state.get("pending_appointment")

        if approved and pending:
            confirmed_appointments = ctx.state.get("confirmed_appointments", [])
            confirmed_appointments.append(pending)
            ctx.state["confirmed_appointments"] = confirmed_appointments
            ctx.state["pending_appointment"] = None
            return f"✅ Appointment confirmed for {pending.get('date')} at {pending.get('time')} for vehicle {pending.get('vehicle')} (Service: {pending.get('service')})!"
        else:
            ctx.state["pending_appointment"] = None
            return "❌ Appointment scheduling cancelled."

    # If no response yet, request human input
    pending = ctx.state.get("pending_appointment")
    if not pending:
        return "No pending appointment found to approve."

    msg = f"Do you confirm booking service '{pending.get('service')}' for vehicle '{pending.get('vehicle')}' on {pending.get('date')} at {pending.get('time')}? Reply with approved=True/False."

    # Ask the user for input
    req = RequestInput(
        interrupt_id=interrupt_id,
        message=msg,
        response_schema={
            "type": "object",
            "properties": {
                "approved": {"type": "boolean", "description": "Set to true to confirm the booking, false to cancel."}
            },
            "required": ["approved"]
        }
    )
    return req

@node
def final_output(ctx: Context, node_input: Any) -> Any:
    """Terminal node of the workflow."""
    return node_input

# -----------------------------------------------------------------------------
# Workflow Graph Configuration
# -----------------------------------------------------------------------------

workflow = Workflow(
    name="auto_caretaker_workflow",
    edges=[
        Edge(from_node=START, to_node=security_checkpoint),
        Edge(from_node=security_checkpoint, to_node=orchestrator_node, route="clean"),
        Edge(from_node=security_checkpoint, to_node=security_rejection, route="SECURITY_EVENT"),
        Edge(from_node=orchestrator_node, to_node=human_approval, route="needs_approval"),
        Edge(from_node=orchestrator_node, to_node=final_output, route="direct_response"),
        Edge(from_node=human_approval, to_node=final_output),
        Edge(from_node=security_rejection, to_node=final_output),
    ]
)

root_agent = workflow

app = App(
    root_agent=workflow,
    name="app",
)
