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

from mcp.server.fastmcp import FastMCP

# Create the FastMCP server instance
mcp = FastMCP("auto-caretaker-tools")

@mcp.tool()
def get_vehicle_diagnostics(issue_description: str) -> str:
    """Troubleshoot a vehicle dashboard warning light or diagnostic trouble code (OBD-II).

    Args:
        issue_description: Description of the warning light (e.g., check engine, ABS, battery) or OBD-II code (e.g., P0300).
    """
    desc = issue_description.lower().strip()
    
    if "p0300" in desc or "misfire" in desc:
        return (
            "Code P0300 detected: Random/Multiple Cylinder Misfire.\n"
            "Potential Causes: Worn spark plugs, failing ignition coils, or a vacuum leak.\n"
            "Urgency: Moderate. Avoid heavy acceleration. Recommend scheduling a tune-up/inspection."
        )
    elif "battery" in desc or "charge" in desc or "alternator" in desc:
        return (
            "Battery Warning Light detected: Charging system fault.\n"
            "Potential Causes: Failing alternator, bad battery, or damaged belt.\n"
            "Urgency: High. Drive immediately to a safe location or repair shop as the vehicle may die soon."
        )
    elif "abs" in desc or "brake" in desc:
        return (
            "ABS Warning Light detected: Anti-lock Braking System issue.\n"
            "Potential Causes: Faulty wheel speed sensor, low brake fluid, or ABS module failure.\n"
            "Urgency: Moderate. Standard braking will still function, but anti-lock control is disabled. Seek diagnostic service."
        )
    elif "engine" in desc or "check engine" in desc:
        return (
            "Check Engine Light detected: General engine emission/sensor fault.\n"
            "Potential Causes: Loose gas cap, faulty oxygen sensor, or catalytic converter issue.\n"
            "Urgency: Low-Moderate. If steady, check gas cap first. If flashing, stop driving immediately to prevent engine damage."
        )
    else:
        return (
            f"Diagnostic search for '{issue_description}': Generic vehicle warning alert.\n"
            "Recommendation: Connect an OBD-II scanner to extract specific trouble codes, or consult your vehicle owner's manual."
        )

@mcp.tool()
def check_calendar_availability(date: str) -> str:
    """Check available service appointment time slots for a specific date.

    Args:
        date: The date to check availability for (YYYY-MM-DD format).
    """
    # Simple mock availability
    return f"Available service slots for {date}: 9:00 AM, 11:30 AM, 2:00 PM, 4:30 PM."

@mcp.tool()
def book_service_slot(vehicle: str, date: str, time: str, service: str) -> str:
    """Schedule a service slot for a vehicle.

    Args:
        vehicle: Vehicle model/make (e.g., Honda Civic 2018).
        date: Appointment date (YYYY-MM-DD).
        time: Appointment time (e.g., 2:00 PM).
        service: Type of service (e.g., Oil Change, Diagnostic check).
    """
    import json
    booking_info = {
        "status": "pending_confirmation",
        "vehicle": vehicle,
        "date": date,
        "time": time,
        "service": service
    }
    return json.dumps(booking_info)

if __name__ == "__main__":
    mcp.run()
