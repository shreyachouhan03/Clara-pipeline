#!/usr/bin/env python3
"""
Clara Answers - Account Memo Extractor
Extracts structured account memo JSON from call transcripts using
rule-based extraction + free LLM API (Groq free tier or Ollama local).
Zero-cost compliant.
"""

import json
import os
import re
import sys
import argparse
import hashlib
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_MODEL   = "llama3-70b-8192"          # Groq free tier model
OLLAMA_URL   = os.environ.get("OLLAMA_URL", "http://localhost:11434")
LLM_BACKEND  = os.environ.get("LLM_BACKEND", "groq")  # "groq" | "ollama" | "rule_based"

OUTPUTS_DIR  = Path(os.environ.get("OUTPUTS_DIR", "./outputs/accounts"))

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def derive_account_id(text: str, filename: str = "") -> str:
    """Derive a stable account_id from filename or text hash."""
    if filename:
        stem = Path(filename).stem
        # Remove common suffixes
        stem = re.sub(r'[_-]?(demo|onboarding|call|recording|transcript)', '', stem, flags=re.IGNORECASE)
        slug = re.sub(r'[^a-z0-9]', '_', stem.lower()).strip('_')
        if slug:
            return slug
    return "acct_" + hashlib.md5(text[:500].encode()).hexdigest()[:8]


def call_groq(prompt: str) -> str:
    """Call Groq LLM (free tier)."""
    import urllib.request
    payload = {
        "model": GROQ_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
        "max_tokens": 2048,
    }
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {GROQ_API_KEY}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read())
    return data["choices"][0]["message"]["content"]


def call_ollama(prompt: str) -> str:
    """Call local Ollama instance."""
    import urllib.request
    payload = {"model": "llama3", "prompt": prompt, "stream": False}
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/generate",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read())
    return data.get("response", "")


def call_llm(prompt: str) -> str:
    if LLM_BACKEND == "groq" and GROQ_API_KEY:
        return call_groq(prompt)
    elif LLM_BACKEND == "ollama":
        return call_ollama(prompt)
    else:
        return ""   # Falls back to rule-based


# ---------------------------------------------------------------------------
# LLM Extraction Prompt
# ---------------------------------------------------------------------------

EXTRACTION_SYSTEM_PROMPT = """
You are a structured data extractor for Clara Answers, an AI voice agent platform serving service trade businesses.

Extract ONLY what is EXPLICITLY stated in the transcript. Do NOT invent or assume missing details.
If a field is not mentioned, leave it as null or an empty list.
Add truly missing required details to "questions_or_unknowns".

Return a single valid JSON object with EXACTLY these fields:
{
  "company_name": "string or null",
  "business_hours": {
    "days": ["Monday","Tuesday",...] or null,
    "start": "HH:MM" or null,
    "end": "HH:MM" or null,
    "timezone": "string or null"
  },
  "office_address": "string or null",
  "services_supported": ["list of services mentioned"],
  "emergency_definition": ["list of what qualifies as emergency"],
  "emergency_routing_rules": {
    "primary_contact": "name/number or null",
    "order": ["step 1", "step 2", ...],
    "fallback": "string or null"
  },
  "non_emergency_routing_rules": {
    "description": "string or null",
    "actions": ["list of actions"]
  },
  "call_transfer_rules": {
    "timeout_seconds": null or integer,
    "retries": null or integer,
    "message_on_fail": "string or null"
  },
  "integration_constraints": ["list of integration rules or constraints"],
  "after_hours_flow_summary": "string or null",
  "office_hours_flow_summary": "string or null",
  "questions_or_unknowns": ["list of missing or ambiguous fields"],
  "notes": "short string or null"
}

Return only the JSON object. No explanation, no markdown, no preamble.
""".strip()


def extract_with_llm(transcript: str, account_id: str) -> dict:
    prompt = EXTRACTION_SYSTEM_PROMPT + f"\n\nTRANSCRIPT:\n{transcript[:12000]}"
    raw = call_llm(prompt)
    if not raw:
        return None
    # Strip possible markdown fences
    raw = re.sub(r"^```[a-z]*\n?", "", raw.strip())
    raw = re.sub(r"```$", "", raw.strip())
    try:
        data = json.loads(raw)
        data["account_id"] = account_id
        return data
    except json.JSONDecodeError as e:
        print(f"[WARN] JSON parse error: {e}\nRaw: {raw[:300]}", file=sys.stderr)
        return None


# ---------------------------------------------------------------------------
# Rule-Based Extraction (zero-cost fallback)
# ---------------------------------------------------------------------------

DAY_NAMES = ["monday","tuesday","wednesday","thursday","friday","saturday","sunday"]

def rule_extract_days(text: str):
    found = [d.capitalize() for d in DAY_NAMES if d in text.lower()]
    if "weekday" in text.lower() or "monday through friday" in text.lower() or "mon-fri" in text.lower():
        found = ["Monday","Tuesday","Wednesday","Thursday","Friday"]
    return found or None

def rule_extract_hours(text: str):
    patterns = [
        r'(\d{1,2}(?::\d{2})?\s*(?:am|pm))\s*(?:to|-|through|until)\s*(\d{1,2}(?::\d{2})?\s*(?:am|pm))',
        r'(\d{1,2}:\d{2})\s*(?:to|-)\s*(\d{1,2}:\d{2})',
    ]
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            return m.group(1).strip(), m.group(2).strip()
    return None, None

def rule_extract_timezone(text: str):
    tz_map = {
        "eastern": "America/New_York", "est": "America/New_York", "edt": "America/New_York",
        "central": "America/Chicago", "cst": "America/Chicago", "cdt": "America/Chicago",
        "mountain": "America/Denver", "mst": "America/Denver",
        "pacific": "America/Los_Angeles", "pst": "America/Los_Angeles", "pdt": "America/Los_Angeles",
    }
    text_l = text.lower()
    for key, val in tz_map.items():
        if key in text_l:
            return val
    return None

def rule_extract_company(text: str):
    patterns = [
        # "I'm John Smith from Acme Fire Protection"
        r"I'm\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\s+from\s+([A-Z][A-Za-z0-9\s&,'.-]{2,40})(?:\.|,|\s+We|\s+I|\s+Our|$)",
        # "this is / calling from / we are CompanyName"
        r"(?:this is|calling from|we are)\s+([A-Z][A-Za-z0-9\s&,'.-]{2,40})",
        # generic "from CompanyName"
        r"from\s+([A-Z][A-Za-z0-9\s&,'.-]{2,40})(?:\.|,|\s+We|\s+I|\s+Our|$)",
        r"^([A-Z][A-Za-z0-9\s&,'.-]{2,40})(?:\s+is|\s+has|\s+provides)",
    ]
    for p in patterns:
        m = re.search(p, text, re.MULTILINE)
        if m:
            name = m.group(1).strip().rstrip('.,')
            if len(name) > 2:
                return name
    return None

def rule_extract_services(text: str):
    service_keywords = [
        "fire protection", "sprinkler", "alarm", "hvac", "electrical",
        "inspection", "maintenance", "monitoring", "suppression",
        "extinguisher", "backflow", "emergency service",
    ]
    return [s for s in service_keywords if s in text.lower()]

def rule_extract_emergencies(text: str):
    emergency_keywords = [
        "sprinkler leak", "fire alarm", "active fire", "flooding", "gas leak",
        "system failure", "smoke", "emergency", "urgent", "critical",
    ]
    return [e for e in emergency_keywords if e in text.lower()]

def rule_extract_address(text: str):
    m = re.search(r'\d{1,5}\s+[A-Z][a-z]+(?:\s+[A-Za-z]+){1,4},\s*[A-Z][a-z]+', text)
    if m:
        return m.group(0)
    return None

def rule_extract_phone(text: str):
    m = re.search(r'\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}', text)
    return m.group(0) if m else None

def rule_extract_integration_constraints(text: str):
    constraints = []
    patterns = [
        r"never\s+([^.!?\n]{5,80})",
        r"do not\s+([^.!?\n]{5,80})",
        r"don't\s+([^.!?\n]{5,80})",
        r"must not\s+([^.!?\n]{5,80})",
    ]
    for p in patterns:
        for m in re.finditer(p, text, re.IGNORECASE):
            constraints.append(m.group(0).strip().rstrip('.,'))
    return constraints[:5]  # Cap to avoid noise

def rule_based_extract(transcript: str, account_id: str) -> dict:
    start, end = rule_extract_hours(transcript)
    phone = rule_extract_phone(transcript)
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
            "primary_contact": phone,
            "order": [],
            "fallback": None,
        },
        "non_emergency_routing_rules": {
            "description": None,
            "actions": [],
        },
        "call_transfer_rules": {
            "timeout_seconds": None,
            "retries": None,
            "message_on_fail": None,
        },
        "integration_constraints": rule_extract_integration_constraints(transcript),
        "after_hours_flow_summary": None,
        "office_hours_flow_summary": None,
        "questions_or_unknowns": [],
        "notes": "Extracted via rule-based fallback. LLM not available.",
    }


def extract_memo(transcript: str, account_id: str) -> dict:
    """Try LLM extraction, fall back to rule-based."""
    memo = extract_with_llm(transcript, account_id)
    if memo:
        memo["account_id"] = account_id
        memo["_extraction_method"] = LLM_BACKEND
        return memo
    print("[INFO] Falling back to rule-based extraction", file=sys.stderr)
    memo = rule_based_extract(transcript, account_id)
    memo["_extraction_method"] = "rule_based"
    return memo


# ---------------------------------------------------------------------------
# Memo Merging (v1 -> v2)
# ---------------------------------------------------------------------------

def deep_merge(base: dict, updates: dict) -> tuple[dict, list]:
    """
    Merge updates into base. Returns (merged_dict, changelog_entries).
    Only overwrites non-null, non-empty values from updates.
    """
    merged = dict(base)
    changes = []

    for key, new_val in updates.items():
        if key in ("account_id", "_extraction_method", "_version", "_created_at", "_updated_at"):
            continue
        old_val = base.get(key)

        if new_val is None or new_val == [] or new_val == {}:
            continue  # Skip empty updates — don't erase confirmed data

        if isinstance(new_val, dict) and isinstance(old_val, dict):
            sub_merged, sub_changes = deep_merge(old_val, new_val)
            if sub_changes:
                merged[key] = sub_merged
                changes.extend([f"{key}.{c}" for c in sub_changes])
        elif new_val != old_val:
            merged[key] = new_val
            changes.append(f"{key}: '{old_val}' → '{new_val}'")

    return merged, changes


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def process_file(input_path: str, call_type: str, account_id_override: str = None) -> dict:
    """
    Process a single transcript file.
    call_type: "demo" | "onboarding"
    Returns the memo dict.
    """
    path = Path(input_path)
    transcript = path.read_text(encoding="utf-8", errors="replace")
    account_id = account_id_override or derive_account_id(transcript, path.name)

    version_dir_v1 = OUTPUTS_DIR / account_id / "v1"
    version_dir_v2 = OUTPUTS_DIR / account_id / "v2"
    memo_path_v1   = version_dir_v1 / "account_memo.json"

    if call_type == "demo":
        memo = extract_memo(transcript, account_id)
        memo["_version"]    = "v1"
        memo["_call_type"]  = "demo"
        memo["_created_at"] = datetime.utcnow().isoformat() + "Z"
        version_dir_v1.mkdir(parents=True, exist_ok=True)
        memo_path_v1.write_text(json.dumps(memo, indent=2))
        print(f"[OK] Demo memo saved: {memo_path_v1}")
        return memo

    elif call_type == "onboarding":
        # Load v1 or start fresh
        if memo_path_v1.exists():
            base_memo = json.loads(memo_path_v1.read_text())
        else:
            print(f"[WARN] No v1 memo found for {account_id}. Creating from onboarding only.", file=sys.stderr)
            base_memo = {"account_id": account_id}

        update_memo = extract_memo(transcript, account_id)
        merged, changes = deep_merge(base_memo, update_memo)
        merged["_version"]    = "v2"
        merged["_call_type"]  = "onboarding"
        merged["_updated_at"] = datetime.utcnow().isoformat() + "Z"

        version_dir_v2.mkdir(parents=True, exist_ok=True)
        memo_path_v2 = version_dir_v2 / "account_memo.json"
        memo_path_v2.write_text(json.dumps(merged, indent=2))
        print(f"[OK] Onboarding memo saved: {memo_path_v2}")

        # Write changelog
        changelog = {
            "account_id": account_id,
            "from_version": "v1",
            "to_version": "v2",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "changes": changes if changes else ["No field-level changes detected"],
        }
        changelog_path = version_dir_v2 / "changelog.json"
        changelog_path.write_text(json.dumps(changelog, indent=2))
        print(f"[OK] Changelog saved: {changelog_path}")
        return merged

    else:
        raise ValueError(f"Unknown call_type: {call_type}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clara Answers - Memo Extractor")
    parser.add_argument("input", help="Path to transcript .txt file")
    parser.add_argument("--type", choices=["demo","onboarding"], required=True, help="Call type")
    parser.add_argument("--account-id", help="Override account_id")
    args = parser.parse_args()

    result = process_file(args.input, args.type, args.account_id)
    print(json.dumps(result, indent=2))