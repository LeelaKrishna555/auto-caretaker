# Submission Write-Up: Auto Caretaker

## Problem Statement
Owning and maintaining a vehicle can be stressful, confusing, and time-consuming. When warning lights appear on the dashboard, drivers often do not know whether they can safely continue driving or if they need immediate service. Furthermore, scheduling diagnostic or repair appointments at local service shops involves tedious back-and-forth communication. 

**Auto Caretaker** addresses this need by providing an automated, secure, and intelligent virtual concierge. It diagnoses vehicle warning codes or symptoms immediately, offers verified service slot availability, schedules bookings, and incorporates a safety checkpoint to protect user data and restrict dangerous query topics.

## Solution Architecture

```mermaid
graph TD
    START["__START__"] --> SC["Security Checkpoint<br>(PII Scrub + Injection Check)"]
    SC -- "clean" --> ORCH["Orchestrator Node<br>(Coordinates queries)"]
    SC -- "SECURITY_EVENT" --> SR["Security Rejection<br>(Alert display)"]
    ORCH -- "needs_approval" --> HITL["Human Approval Node<br>(RequestInput confirmation)"]
    ORCH -- "direct_response" --> FO["Final Output"]
    HITL --> FO
    SR --> FO

    subgraph MCP Server [MCP Tools (mcp_server.py)]
        T1["get_vehicle_diagnostics"]
        T2["check_calendar_availability"]
        T3["book_service_slot"]
    end

    ORCH -. "AgentTool" .-> DA["diagnostic_agent"]
    ORCH -. "AgentTool" .-> SA["scheduler_agent"]
    DA --> T1
    SA --> T2
    SA --> T3
```

## Concepts Used

1. **ADK Workflow:** Implemented as a graph-based state machine in [agent.py](file:///c:/Users/konal/OneDrive/Documents/Kaggle%20AI_Agents/adk-workspace/auto-caretaker/app/agent.py#L225-L241). It defines explicit nodes and edges to govern request processing flow, ensuring deterministic routing.
2. **LlmAgent:** Used for orchestrating user queries and acting as domain-specific specialists ([agent.py:L49-L85](file:///c:/Users/konal/OneDrive/Documents/Kaggle%20AI_Agents/adk-workspace/auto-caretaker/app/agent.py#L49-L85)).
3. **AgentTool:** Used by the orchestrator agent to seamlessly delegate tasks to sub-agents ([agent.py:L103-L106](file:///c:/Users/konal/OneDrive/Documents/Kaggle%20AI_Agents/adk-workspace/auto-caretaker/app/agent.py#L103-L106)).
4. **MCP Server:** Constructed in [mcp_server.py](file:///c:/Users/konal/OneDrive/Documents/Kaggle%20AI_Agents/adk-workspace/auto-caretaker/app/mcp_server.py) using the Model Context Protocol Python SDK, exposing system tools like diagnostic libraries and calendar scheduling.
5. **Security Checkpoint:** Implemented as a workflow node to scrub personal identifier data (PII), block prompt injections, check safety restrictions, and output audit logs ([agent.py:L113-L173](file:///c:/Users/konal/OneDrive/Documents/Kaggle%20AI_Agents/adk-workspace/auto-caretaker/app/agent.py#L113-L173)).
6. **Agents CLI:** Utilized for scaffolding (`agents-cli scaffold`), dependency sync, and local playground serving (`agents-cli playground` via Makefile).

## Security Design

- **PII Scrubbing:** Automatically redacts phone numbers, emails, and license plates using regular expressions. This ensures that sensitive information is never leaked or forwarded to downstream LLM requests.
- **Prompt Injection Prevention:** Intercepts system jailbreaks (e.g., "ignore instructions") and blocks execution at the gateway.
- **Domain-Specific Check:** Checks for unsafe or illegal vehicle modification queries (e.g., bypassing emission controls, tampering with odometer values) and rejects execution.
- **JSON Audit Logs:** Every query records a structured audit log containing analysis results and severities (`INFO`, `WARNING`, `CRITICAL`), written to `stdout` and saved to `ctx.state`.

## MCP Server Design

Exposes three specific tools over a stdio transport:
1. `get_vehicle_diagnostics`: Resolves symptoms or OBD-II codes (like `P0300`) to diagnostic definitions, potential causes, and urgency ratings.
2. `check_calendar_availability`: Queries available time slots for service appointments on a given date.
3. `book_service_slot`: Performs reservations and outputs confirmation details.

## Human-in-the-Loop (HITL) Flow

Booking vehicle services requires commitment and validation. To prevent accidental bookings:
1. When `scheduler_agent` books a slot, it saves the pending information into the session state under `pending_appointment`.
2. The workflow transitions to the `human_approval` node ([agent.py:L182-L219](file:///c:/Users/konal/OneDrive/Documents/Kaggle%20AI_Agents/adk-workspace/auto-caretaker/app/agent.py#L182-L219)), yielding a `RequestInput` interrupt event.
3. Execution pauses until the user explicitly confirms or cancels the booking in the playground UI. Once approved, the appointment is committed to `confirmed_appointments` in the state.

## Demo Walkthrough

1. **Troubleshooting Lights:** The user inputs a message about a warning light (e.g., check engine). The orchestrator routes the request to the diagnostic specialist, which queries the database and gives clear instructions.
2. **Scheduling a Service:** The user requests to book a diagnostic check. The assistant checks slot availability, lets the user choose, and initiates booking.
3. **Approving Booking:** The UI pauses, rendering a prompt. Clicking confirmation approves the booking and updates the state.

## Impact & Value Statement

Auto Caretaker provides a single point of intelligence for vehicle maintenance. By combining instant diagnostics with automated booking and human validation, it reduces the friction of auto care. Car owners receive peace of mind, and repair shops benefit from pre-qualified, structured service bookings.
