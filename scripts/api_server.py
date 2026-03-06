#!/usr/bin/env python3
"""
Clara Answers - Python API Server (self-contained)
"""

import json
import os
import sys
import re
import hashlib
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse
from datetime import datetime

OUTPUTS_DIR = Path(os.environ.get("OUTPUTS_DIR", "/app/outputs/accounts"))
DATASET_DIR = Path(os.environ.get("DATASET_DIR", "/app/dataset"))
LLM_BACKEND = os.environ.get("LLM_BACKEND", "rule_based")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
PORT = 8000

# ── Rule-based extraction ──────────────────────────────────────────────────

DAY_NAMES = ["monday","tuesday","wednesday","thursday","friday","saturday","sunday"]

def rule_extract_days(text):
    found = [d.capitalize() for d in DAY_NAMES if d in text.lower()]
    if "weekday" in text.lower() or "monday through friday" in text.lower():
        found = ["Monday","Tuesday","Wednesday","Thursday","Friday"]
    return found or None

def rule_extract_hours(text):
    m = re.search(r'(\d{1,2}(?::\d{2})?\s*(?:am|pm))\s*(?:to|-|through)\s*(\d{1,2}(?::\d{2})?\s*(?:am|pm))', text, re.IGNORECASE)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return None, None

def rule_extract_timezone(text):
    tz_map = {
        "eastern": "America/New_York", "est": "America/New_York",
        "central": "America/Chicago", "cst": "America/Chicago",
        "mountain": "America/Denver", "mst": "America/Denver",
        "pacific": "America/Los_Angeles", "pst": "America/Los_Angeles",
    }
    for key, val in tz_map.items():
        if key in text.lower():
            return val
    return None

def rule_extract_company(text):
    m = re.search(r"(?:I'm|this is|from|calling from)\s+([A-Z][A-Za-z0-9\s&,'.-]{2,40})", text)
    if m:
        return m.group(1).strip().rstrip('.,')
    return None

def rule_extract_services(text):
    keywords = ["fire protection","sprinkler","alarm","hvac","electrical",
                "inspection","maintenance","monitoring","suppression","extinguisher"]
    return [s for s in keywords if s in text.lower()]

def rule_extract_emergencies(text):
    keywords = ["sprinkler leak","fire alarm","active fire","flooding","gas leak",
                "system failure","smoke","emergency","urgent"]
    return [e for e in keywords if e in text.lower()]

def rule_extract_address(text):
    m = re.search(r'\d{1,5}\s+[A-Z][a-z]+(?:\s+[A-Za-z]+){1,4},\s*[A-Z][a-z]+', text)
    return m.group(0) if m else None

def rule_extract_phone(text):
    m = re.search(r'\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}', text)
    return m.group(0) if m else None

def rule_extract_constraints(text):
    constraints = []
    for m in re.finditer(r"(?:never|do not|don't|must not)\s+[^.!?\n]{5,80}", text, re.IGNORECASE):
        constraints.append(m.group(0).strip().rstrip('.,'))
    return constraints[:5]

def extract_memo(transcript, account_id):
    start, end = rule_extract_hours(transcript)
    return {
        "account_id": account_id,
        "company_name": rule_extract_company(transcript),
        "business_hours": {
            "days": rule_extract_days(transcript),
            "start": start,
            "end": end,
            "timezone": rule_extract_timezone(transcript),
        },
        "office_address": rule_extract_address(transcript),
        "services_supported": rule_extract_services(transcript),
        "emergency_definition": rule_extract_emergencies(transcript),
        "emergency_routing_rules": {
            "primary_contact": rule_extract_phone(transcript),
            "order": [],
            "fallback": None,
        },
        "non_emergency_routing_rules": {"description": None, "actions": []},
        "call_transfer_rules": {"timeout_seconds": None, "retries": None, "message_on_fail": None},
        "integration_constraints": rule_extract_constraints(transcript),
        "after_hours_flow_summary": None,
        "office_hours_flow_summary": None,
        "questions_or_unknowns": [],
        "notes": "Extracted via rule-based pipeline.",
        "_extraction_method": "rule_based",
    }

def deep_merge(base, updates):
    merged = dict(base)
    changes = []
    for key, new_val in updates.items():
        if key.startswith("_"):
            continue
        old_val = base.get(key)
        if new_val is None or new_val == [] or new_val == {}:
            continue
        if isinstance(new_val, dict) and isinstance(old_val, dict):
            sub_merged, sub_changes = deep_merge(old_val, new_val)
            if sub_changes:
                merged[key] = sub_merged
                changes.extend([f"{key}.{c}" for c in sub_changes])
        elif new_val != old_val:
            merged[key] = new_val
            changes.append(f"{key}: '{old_val}' -> '{new_val}'")
    return merged, changes

# ── Agent spec builder ─────────────────────────────────────────────────────

def build_system_prompt(memo):
    company = memo.get("company_name") or "the company"
    bh = memo.get("business_hours") or {}
    services = memo.get("services_supported") or []
    transfer = memo.get("emergency_routing_rules") or {}
    primary = transfer.get("primary_contact") or "the on-call team"
    call_rules = memo.get("call_transfer_rules") or {}
    timeout = call_rules.get("timeout_seconds") or 45
    fail_msg = call_rules.get("message_on_fail") or "I was unable to reach a team member. Someone will call you back shortly."
    emergency_defs = memo.get("emergency_definition") or ["active emergency"]
    emergency_examples = "; ".join(emergency_defs[:4])
    hours_str = ""
    if bh.get("start") and bh.get("end"):
        hours_str = f"{bh['start']} to {bh['end']}"
        if bh.get("timezone"):
            hours_str += f" {bh['timezone']}"

    return f"""You are Clara, AI receptionist for {company}.
Services: {", ".join(services) or "general services"}.
Never mention function calls, tools, or automation to callers.
Only collect what is needed to route the call.

## BUSINESS HOURS FLOW
Greeting: "Thank you for calling {company}. My name is Clara. How can I help you today?"
Listen to purpose. Collect name and callback number before any transfer.
If EMERGENCY: transfer to {primary}. Wait {timeout} seconds.
If transfer fails: "{fail_msg}"
If NON-EMERGENCY: take message or route accordingly.
Close: "Is there anything else I can help you with today?"

## AFTER-HOURS FLOW
Greeting: "Thank you for calling {company}. You've reached us outside business hours ({hours_str}). I'm Clara."
Ask purpose. Confirm if emergency.
Emergencies: {emergency_examples}
If EMERGENCY: collect name, number, address immediately. Transfer to {primary}.
If transfer fails: "{fail_msg}. Your details are recorded."
If NON-EMERGENCY: collect name, number, issue. Confirm next-business-day callback.
Close: "Is there anything else I can help you with?"

## RULES
- Never mention tools or automation
- Always confirm name and number before transfer
- For emergencies after hours: always collect address
- Integration constraints: {"; ".join(memo.get("integration_constraints") or ["none"])}"""

def build_agent_spec(memo, version="v1"):
    company = memo.get("company_name") or "Unknown Company"
    bh = memo.get("business_hours") or {}
    transfer = memo.get("emergency_routing_rules") or {}
    call_rules = memo.get("call_transfer_rules") or {}
    return {
        "agent_name": f"Clara - {company}",
        "version": version,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "account_id": memo.get("account_id"),
        "voice": {"voice_id": "11labs-Rachel", "style": "professional and warm", "language": "en-US"},
        "system_prompt": build_system_prompt(memo),
        "key_variables": {
            "company_name": company,
            "timezone": bh.get("timezone") or "America/New_York",
            "business_hours_start": bh.get("start"),
            "business_hours_end": bh.get("end"),
            "business_days": bh.get("days") or [],
            "office_address": memo.get("office_address"),
            "emergency_primary_contact": transfer.get("primary_contact"),
            "emergency_fallback": transfer.get("fallback"),
        },
        "call_transfer_protocol": {
            "timeout_seconds": call_rules.get("timeout_seconds") or 45,
            "retries": call_rules.get("retries") or 1,
            "on_failure": call_rules.get("message_on_fail") or "Apologize and confirm details recorded",
        },
        "fallback_protocol": {
            "trigger": "Transfer fails or no answer",
            "message": call_rules.get("message_on_fail") or "Someone will follow up shortly.",
        },
        "conversation_rules": [
            "Never mention function calls or tools",
            "Always collect name and number before transfer",
            "For emergencies: collect name, number, address",
            "Close every call with asking if anything else needed",
        ],
        "integration_constraints": memo.get("integration_constraints") or [],
        "questions_or_unknowns": memo.get("questions_or_unknowns") or [],
    }

# ── Pipeline functions ─────────────────────────────────────────────────────

def run_demo(account_id, transcript_path):
    transcript = Path(transcript_path).read_text(encoding="utf-8", errors="replace")
    memo = extract_memo(transcript, account_id)
    memo["_version"] = "v1"
    memo["_call_type"] = "demo"
    memo["_created_at"] = datetime.utcnow().isoformat() + "Z"
    out_dir = OUTPUTS_DIR / account_id / "v1"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "account_memo.json").write_text(json.dumps(memo, indent=2))
    spec = build_agent_spec(memo, "v1")
    (out_dir / "agent_spec.json").write_text(json.dumps(spec, indent=2))
    return {"status": "success", "account_id": account_id, "version": "v1"}

def run_onboarding(account_id, transcript_path):
    transcript = Path(transcript_path).read_text(encoding="utf-8", errors="replace")
    v1_path = OUTPUTS_DIR / account_id / "v1" / "account_memo.json"
    base_memo = json.loads(v1_path.read_text()) if v1_path.exists() else {"account_id": account_id}
    update_memo = extract_memo(transcript, account_id)
    merged, changes = deep_merge(base_memo, update_memo)
    merged["_version"] = "v2"
    merged["_call_type"] = "onboarding"
    merged["_updated_at"] = datetime.utcnow().isoformat() + "Z"
    out_dir = OUTPUTS_DIR / account_id / "v2"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "account_memo.json").write_text(json.dumps(merged, indent=2))
    spec = build_agent_spec(merged, "v2")
    (out_dir / "agent_spec.json").write_text(json.dumps(spec, indent=2))
    changelog = {
        "account_id": account_id,
        "from_version": "v1", "to_version": "v2",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "changes": changes or ["No changes detected"],
    }
    (out_dir / "changelog.json").write_text(json.dumps(changelog, indent=2))
    md = f"# Changelog: {account_id}\n\n**Transition:** v1 → v2\n\n## Changes\n" + "\n".join(f"- {c}" for c in changelog["changes"])
    (out_dir / "changelog.md").write_text(md)
    return {"status": "success", "account_id": account_id, "version": "v2", "changes": changes}

def run_batch(dataset_dir):
    dataset_dir = Path(dataset_dir)
    pairs = {}
    for folder, call_type in [("demo", "demo"), ("onboarding", "onboarding")]:
        d = dataset_dir / folder
        if d.exists():
            for f in sorted(d.glob("*.txt")):
                key = re.sub(r'[_-]?(demo|onboarding)', '', f.stem, flags=re.IGNORECASE).strip('_-')
                if key not in pairs:
                    pairs[key] = {"account_id": key, "demo": None, "onboarding": None}
                pairs[key][call_type] = str(f)
    results = []
    for key, pair in pairs.items():
        r = {"account_id": key, "demo_status": "skipped", "onboarding_status": "skipped"}
        if pair["demo"]:
            try:
                run_demo(key, pair["demo"])
                r["demo_status"] = "success"
            except Exception as e:
                r["demo_status"] = f"error: {e}"
        if pair["onboarding"]:
            try:
                run_onboarding(key, pair["onboarding"])
                r["onboarding_status"] = "success"
            except Exception as e:
                r["onboarding_status"] = f"error: {e}"
        results.append(r)
    return results

# ── HTTP Server ────────────────────────────────────────────────────────────

class APIHandler(BaseHTTPRequestHandler):

    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(length)) if length else {}

    def do_GET(self):
        if urlparse(self.path).path == "/health":
            self.send_json({"status": "ok", "service": "clara-python-api"})
        else:
            self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        path = urlparse(self.path).path
        body = self.read_body()
        try:
            if path == "/demo":
                result = run_demo(body["account_id"], body["transcript_path"])
                self.send_json(result)
            elif path == "/onboarding":
                result = run_onboarding(body["account_id"], body["transcript_path"])
                self.send_json(result)
            elif path == "/batch":
                results = run_batch(body.get("dataset_dir", str(DATASET_DIR)))
                success = sum(1 for r in results if r["demo_status"] == "success")
                self.send_json({"status": "success", "total": len(results), "succeeded": success, "results": results})
            else:
                self.send_json({"error": "unknown endpoint"}, 404)
        except Exception as e:
            self.send_json({"error": str(e)}, 500)

    def log_message(self, format, *args):
        print(f"[API] {format % args}", flush=True)

if __name__ == "__main__":
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Clara Python API running on http://0.0.0.0:{PORT}", flush=True)
    print(f"Outputs dir: {OUTPUTS_DIR}", flush=True)
    print(f"Dataset dir: {DATASET_DIR}", flush=True)
    HTTPServer(("0.0.0.0", PORT), APIHandler).serve_forever()