#!/usr/bin/env python3
"""
Clara Answers - Retell Agent Importer
Imports a generated agent spec into Retell via API.
Only works if you have Retell API access.
If not, use docs/retell_import_guide.md for manual import.
"""

import json
import os
import sys
import argparse
import urllib.request
from pathlib import Path

RETELL_API_KEY = os.environ.get("RETELL_API_KEY", "")
OUTPUTS_DIR    = Path(os.environ.get("OUTPUTS_DIR", "./outputs/accounts"))
RETELL_BASE    = "https://api.retellai.com"


def retell_request(method: str, endpoint: str, payload: dict = None) -> dict:
    url = f"{RETELL_BASE}{endpoint}"
    data = json.dumps(payload).encode() if payload else None
    req  = urllib.request.Request(
        url, data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {RETELL_API_KEY}",
        },
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        raise RuntimeError(f"Retell API error {e.code}: {body}")


def spec_to_retell_payload(spec: dict) -> dict:
    """Convert our agent spec to Retell's create-agent payload format."""
    kv = spec.get("key_variables", {})
    return {
        "agent_name": spec.get("agent_name"),
        "voice_id": spec.get("voice", {}).get("voice_id", "11labs-Rachel"),
        "response_engine": {
            "type": "retell-llm",
            "llm_websocket_url": None,   # will be set by Retell
        },
        "language": "en-US",
        "llm_websocket_url": None,
        "general_prompt": spec.get("system_prompt"),
        "general_tools": [
            {
                "type": "transfer_call",
                "name": "transfer_call",
                "description": "Transfer the call to the appropriate team member",
                "transfer_destination": {
                    "type": "phone_number",
                    "number": kv.get("emergency_primary_contact") or "",
                }
            }
        ],
        "begin_message": f"Thank you for calling {kv.get('company_name', 'our company')}. My name is Clara. How can I help you today?",
        "fallback_voice_ids": [],
        "responsiveness": 1.0,
        "interruption_sensitivity": 0.8,
        "enable_backchannel": True,
        "backchannel_frequency": 0.7,
        "reminder_trigger_ms": 10000,
        "reminder_max_count": 2,
        "normalize_for_speech": True,
        "metadata": {
            "account_id": spec.get("account_id"),
            "version": spec.get("version"),
            "generated_by": "clara-answers-pipeline",
        }
    }


def import_agent(account_id: str, version: str = "v1") -> dict:
    if not RETELL_API_KEY:
        print("[ERROR] RETELL_API_KEY not set. Cannot import to Retell.", file=sys.stderr)
        print("See docs/retell_import_guide.md for manual import instructions.")
        sys.exit(1)

    spec_path = OUTPUTS_DIR / account_id / version / "agent_spec.json"
    if not spec_path.exists():
        raise FileNotFoundError(f"Agent spec not found: {spec_path}")

    spec = json.loads(spec_path.read_text())
    payload = spec_to_retell_payload(spec)

    # Check if agent already exists for this account+version
    retell_meta_path = OUTPUTS_DIR / account_id / version / "retell_agent_id.json"

    if retell_meta_path.exists():
        existing = json.loads(retell_meta_path.read_text())
        agent_id = existing.get("agent_id")
        if agent_id:
            print(f"[INFO] Updating existing Retell agent: {agent_id}")
            result = retell_request("PATCH", f"/update-agent/{agent_id}", payload)
        else:
            result = retell_request("POST", "/create-agent", payload)
    else:
        print(f"[INFO] Creating new Retell agent for {account_id} {version}")
        result = retell_request("POST", "/create-agent", payload)

    # Save the Retell agent ID
    retell_meta = {
        "account_id": account_id,
        "version": version,
        "agent_id": result.get("agent_id"),
        "retell_response": result,
    }
    retell_meta_path.write_text(json.dumps(retell_meta, indent=2))
    print(f"[OK] Retell agent created/updated: {result.get('agent_id')}")
    print(f"[OK] Metadata saved: {retell_meta_path}")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clara Answers - Retell Importer")
    parser.add_argument("account_id", help="Account ID")
    parser.add_argument("--version", default="v1", choices=["v1", "v2"])
    args = parser.parse_args()
    result = import_agent(args.account_id, args.version)
    print(json.dumps(result, indent=2))
