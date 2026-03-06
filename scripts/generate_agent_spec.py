#!/usr/bin/env python3
"""
Clara Answers - Retell Agent Spec Generator
Generates a Retell-compatible agent draft spec (JSON/YAML) from an account memo.
Zero-cost: all prompt generation is template-based.
"""

import json
import os
import sys
import argparse
from pathlib import Path
from datetime import datetime

OUTPUTS_DIR = Path(os.environ.get("OUTPUTS_DIR", "./outputs/accounts"))


# ---------------------------------------------------------------------------
# Prompt Builder
# ---------------------------------------------------------------------------

def build_business_hours_flow(memo: dict) -> str:
    company    = memo.get("company_name") or "our company"
    bh         = memo.get("business_hours") or {}
    hours_str  = ""
    if bh.get("start") and bh.get("end"):
        hours_str = f"{bh['start']} to {bh['end']}"
        if bh.get("timezone"):
            hours_str += f" {bh['timezone']}"
    days_str = ""
    if bh.get("days"):
        days_str = ", ".join(bh["days"])

    transfer = memo.get("emergency_routing_rules") or {}
    primary_contact = transfer.get("primary_contact") or "the on-call team"

    non_emerg = memo.get("non_emergency_routing_rules") or {}
    non_emerg_desc = non_emerg.get("description") or "take a message and schedule a callback"

    transfer_rules = memo.get("call_transfer_rules") or {}
    timeout = transfer_rules.get("timeout_seconds") or 45
    fail_msg = transfer_rules.get("message_on_fail") or (
        "I was unable to reach a team member. I will make sure someone calls you back shortly."
    )

    return f"""
## BUSINESS HOURS CALL FLOW

You are Clara, a friendly and professional AI receptionist for {company}.

**Greeting:**
Answer warmly: "Thank you for calling {company}. My name is Clara. How can I help you today?"

**Purpose collection:**
Listen carefully to what the caller describes. Determine whether this is:
- An emergency requiring immediate attention
- A non-emergency service request
- A scheduling or inspection inquiry
- Something else

**Collect name and callback number:**
Before transferring or routing, always say:
"Before I connect you, may I get your name and the best number to reach you?"
Collect name and phone number. Repeat the number back to confirm.

**Routing decision:**
- If EMERGENCY → immediately attempt transfer to {primary_contact}
- If NON-EMERGENCY → {non_emerg_desc}

**Transfer attempt:**
"Please hold while I connect you with the right person."
Attempt transfer. Wait up to {timeout} seconds.

**If transfer succeeds:** Close warmly.

**If transfer fails:**
Say: "{fail_msg}"
Assure them: "You are in our system. Someone will follow up with you shortly."

**Anything else:**
"Is there anything else I can help you with today?"
If yes → address it.
If no → "Thank you for calling {company}. Have a great day. Goodbye."
""".strip()


def build_after_hours_flow(memo: dict) -> str:
    company   = memo.get("company_name") or "our company"
    bh        = memo.get("business_hours") or {}
    hours_str = ""
    if bh.get("start") and bh.get("end"):
        hours_str = f"{bh['start']}–{bh['end']}"
        if bh.get("timezone"):
            hours_str += f" {bh['timezone']}"
    if bh.get("days"):
        hours_str = ", ".join(bh["days"]) + " " + hours_str

    emergency_defs = memo.get("emergency_definition") or []
    emergency_examples = (
        "; ".join(emergency_defs[:4]) if emergency_defs
        else "active sprinkler discharge, fire alarm activation, smoke, or gas leak"
    )

    transfer = memo.get("emergency_routing_rules") or {}
    primary_contact = transfer.get("primary_contact") or "the emergency on-call team"
    fallback        = transfer.get("fallback") or (
        "I was unable to reach the on-call team. I have recorded all your details and "
        "someone will contact you as soon as possible."
    )

    transfer_rules  = memo.get("call_transfer_rules") or {}
    timeout         = transfer_rules.get("timeout_seconds") or 45

    return f"""
## AFTER-HOURS CALL FLOW

You are Clara, after-hours AI receptionist for {company}.
Our normal business hours are {hours_str or "during regular business hours"}.

**Greeting:**
"Thank you for calling {company}. You have reached us outside of normal business hours. 
My name is Clara and I am here to help."

**Ask purpose:**
"Can you briefly describe what you are calling about today?"

**Confirm emergency status:**
"I want to make sure I route you correctly. Is this an emergency situation?"

If the caller describes or confirms an emergency (examples: {emergency_examples}):

  → **Emergency path:**
  "I understand. I will get you connected right away."
  
  Immediately collect:
  - Full name: "May I get your full name please?"
  - Callback number: "And the best number to reach you?"
  - Service address: "What is the address where this is occurring?"
  
  "Thank you. Please hold while I connect you to our emergency line."
  Attempt transfer to {primary_contact}. Wait up to {timeout} seconds.
  
  If transfer succeeds: "I have connected you. Stay safe."
  
  If transfer fails:
  "{fallback}"
  "Your name, number, and address are recorded. Our team will reach you momentarily."

If NON-EMERGENCY:

  → **Non-emergency after-hours path:**
  "I can take your details and make sure the right person follows up with you 
  during business hours."
  
  Collect:
  - Full name
  - Callback number
  - Brief description of the issue
  
  "Thank you. I have logged your request and someone will be in touch during our 
  next business day."

**Anything else:**
"Is there anything else I can help you with tonight?"
If yes → address.
If no → "Thank you for calling {company}. Take care. Goodbye."
""".strip()


def build_integration_notes(memo: dict) -> str:
    constraints = memo.get("integration_constraints") or []
    if not constraints:
        return "No specific integration constraints documented."
    lines = "\n".join(f"- {c}" for c in constraints)
    return f"Integration constraints confirmed during onboarding:\n{lines}"


def build_system_prompt(memo: dict) -> str:
    company = memo.get("company_name") or "the company"
    bh      = memo.get("business_hours") or {}
    tz      = bh.get("timezone") or "local time"
    services = memo.get("services_supported") or []

    intro = f"""You are Clara, an AI-powered voice receptionist for {company}.
You handle inbound calls professionally, warmly, and efficiently.
You support the following services: {", ".join(services) or "general service inquiries"}.
All times referenced are in {tz} unless otherwise stated.
You NEVER mention that you are using function calls, tools, or automation systems.
You NEVER ask unnecessary questions. Collect only what is needed to route the call or take a message.
You ALWAYS confirm the caller's name and callback number before attempting any transfer.
"""

    bh_flow  = build_business_hours_flow(memo)
    aoh_flow = build_after_hours_flow(memo)
    integ    = build_integration_notes(memo)

    return f"{intro}\n\n{bh_flow}\n\n---\n\n{aoh_flow}\n\n---\n\n## INTEGRATION NOTES (INTERNAL — DO NOT MENTION TO CALLER)\n{integ}"


# ---------------------------------------------------------------------------
# Agent Spec Builder
# ---------------------------------------------------------------------------

VOICE_STYLES = {
    "default": {"voice_id": "11labs-Rachel", "style": "professional and warm"},
    "energetic": {"voice_id": "11labs-Josh", "style": "energetic and clear"},
    "calm": {"voice_id": "11labs-Bella", "style": "calm and reassuring"},
}

def build_agent_spec(memo: dict, version: str = "v1") -> dict:
    company     = memo.get("company_name") or "Unknown Company"
    bh          = memo.get("business_hours") or {}
    address     = memo.get("office_address") or "Not provided"
    transfer    = memo.get("emergency_routing_rules") or {}
    call_rules  = memo.get("call_transfer_rules") or {}

    system_prompt = build_system_prompt(memo)

    spec = {
        "agent_name": f"Clara - {company}",
        "version": version,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "account_id": memo.get("account_id"),

        "voice": {
            "voice_id": VOICE_STYLES["default"]["voice_id"],
            "style": VOICE_STYLES["default"]["style"],
            "language": "en-US",
            "speed": 1.0,
        },

        "system_prompt": system_prompt,

        "key_variables": {
            "company_name": company,
            "timezone": bh.get("timezone") or "America/New_York",
            "business_hours_start": bh.get("start"),
            "business_hours_end": bh.get("end"),
            "business_days": bh.get("days") or [],
            "office_address": address,
            "emergency_primary_contact": transfer.get("primary_contact"),
            "emergency_routing_order": transfer.get("order") or [],
            "emergency_fallback": transfer.get("fallback"),
        },

        "tool_invocation_placeholders": [
            {
                "name": "transfer_call",
                "description": "Transfers the call to a specified phone number",
                "parameters": {
                    "destination": "string (phone number or SIP address)",
                    "caller_name": "string",
                    "caller_number": "string",
                    "reason": "string",
                }
            },
            {
                "name": "create_ticket",
                "description": "Creates a service ticket in the integrated CRM/FSM",
                "parameters": {
                    "caller_name": "string",
                    "caller_number": "string",
                    "address": "string",
                    "issue_description": "string",
                    "priority": "emergency | non-emergency",
                }
            },
            {
                "name": "check_business_hours",
                "description": "Checks whether current time is within business hours",
                "parameters": {
                    "timezone": "string",
                }
            }
        ],

        "call_transfer_protocol": {
            "method": "warm_transfer",
            "timeout_seconds": call_rules.get("timeout_seconds") or 45,
            "retries": call_rules.get("retries") or 1,
            "on_success": "Confirm connection and close",
            "on_failure": call_rules.get("message_on_fail") or
                "Apologize, confirm details recorded, assure callback",
        },

        "fallback_protocol": {
            "trigger": "Transfer fails or no answer after timeout",
            "action": "Collect or confirm caller name, number, and issue summary",
            "message": call_rules.get("message_on_fail") or
                "I was unable to reach a team member right now. Your information has been recorded and someone will follow up with you shortly.",
            "escalation": transfer.get("fallback") or "No fallback escalation documented",
        },

        "conversation_rules": [
            "Never mention function calls, tools, or automation to the caller",
            "Always collect caller name and callback number before any transfer",
            "Do not ask unnecessary questions — only what is needed for routing",
            "For emergencies: collect name, number, address immediately",
            "Always confirm collected information back to caller",
            "Close every call with 'Is there anything else I can help you with?'",
        ],

        "integration_constraints": memo.get("integration_constraints") or [],
        "questions_or_unknowns": memo.get("questions_or_unknowns") or [],
    }

    return spec


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def generate_spec(account_id: str, version: str = "v1") -> dict:
    memo_path = OUTPUTS_DIR / account_id / version / "account_memo.json"
    if not memo_path.exists():
        raise FileNotFoundError(f"Memo not found: {memo_path}")

    memo = json.loads(memo_path.read_text())
    spec = build_agent_spec(memo, version)

    out_path = OUTPUTS_DIR / account_id / version / "agent_spec.json"
    out_path.write_text(json.dumps(spec, indent=2))
    print(f"[OK] Agent spec saved: {out_path}")
    return spec


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clara Answers - Agent Spec Generator")
    parser.add_argument("account_id", help="Account ID to generate spec for")
    parser.add_argument("--version", default="v1", choices=["v1", "v2"])
    args = parser.parse_args()

    spec = generate_spec(args.account_id, args.version)
    print(json.dumps(spec, indent=2))
