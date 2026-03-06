#!/usr/bin/env python3
"""
Clara Answers - Batch Processor
Runs the full pipeline on all demo + onboarding call pairs.
Usage:
  python batch_process.py --dataset-dir ./dataset
  python batch_process.py --dataset-dir ./dataset --dry-run

Expected dataset structure:
  dataset/
    demo/
      company_a_demo.txt
      company_b_demo.txt
      ...
    onboarding/
      company_a_onboarding.txt
      company_b_onboarding.txt
      ...

OR flat structure with naming convention:
  dataset/
    company_a_demo.txt
    company_a_onboarding.txt
    ...
"""

import json
import os
import sys
import argparse
import traceback
from pathlib import Path
from datetime import datetime

# Add scripts dir to path
sys.path.insert(0, str(Path(__file__).parent))

from extract_memo import process_file, derive_account_id, OUTPUTS_DIR
from generate_agent_spec import generate_spec

DATASET_DIR = Path(os.environ.get("DATASET_DIR", "./dataset"))
LOG_DIR     = Path(os.environ.get("OUTPUTS_DIR", "./outputs")) / "logs"


def find_transcript_pairs(dataset_dir: Path) -> list[dict]:
    """
    Auto-discover demo/onboarding pairs from a dataset directory.
    Supports both nested (demo/ onboarding/) and flat structures.
    """
    pairs = {}

    def register(path: Path, call_type: str):
        stem = path.stem.lower()
        # Remove call type suffix to get account key
        key = stem.replace("_demo", "").replace("_onboarding", "").replace("-demo", "").replace("-onboarding", "")
        key = key.replace(" demo", "").replace(" onboarding", "")
        if key not in pairs:
            pairs[key] = {"demo": None, "onboarding": None, "account_id": key}
        pairs[key][call_type] = str(path)

    # Try nested structure first
    demo_dir = dataset_dir / "demo"
    onb_dir  = dataset_dir / "onboarding"

    if demo_dir.exists():
        for f in sorted(demo_dir.glob("*.txt")):
            register(f, "demo")
    if onb_dir.exists():
        for f in sorted(onb_dir.glob("*.txt")):
            register(f, "onboarding")

    # Also scan root for flat structure
    for f in sorted(dataset_dir.glob("*.txt")):
        fname_l = f.name.lower()
        if "demo" in fname_l:
            register(f, "demo")
        elif "onboarding" in fname_l:
            register(f, "onboarding")

    return list(pairs.values())


def run_pipeline_for_pair(pair: dict, dry_run: bool = False) -> dict:
    account_id = pair["account_id"]
    result = {
        "account_id": account_id,
        "demo_status": "skipped",
        "onboarding_status": "skipped",
        "errors": [],
    }

    # --- Pipeline A: Demo ---
    if pair.get("demo"):
        print(f"\n[Pipeline A] Processing demo for: {account_id}")
        if not dry_run:
            try:
                process_file(pair["demo"], "demo", account_id_override=account_id)
                generate_spec(account_id, "v1")
                result["demo_status"] = "success"
            except Exception as e:
                result["demo_status"] = "error"
                result["errors"].append(f"Demo error: {str(e)}")
                print(f"[ERROR] Demo failed for {account_id}: {e}", file=sys.stderr)
                traceback.print_exc()
        else:
            print(f"  [DRY RUN] Would process: {pair['demo']}")
            result["demo_status"] = "dry_run"
    else:
        result["errors"].append("No demo transcript found")

    # --- Pipeline B: Onboarding ---
    if pair.get("onboarding"):
        print(f"\n[Pipeline B] Processing onboarding for: {account_id}")
        if not dry_run:
            try:
                process_file(pair["onboarding"], "onboarding", account_id_override=account_id)
                generate_spec(account_id, "v2")
                result["onboarding_status"] = "success"
            except Exception as e:
                result["onboarding_status"] = "error"
                result["errors"].append(f"Onboarding error: {str(e)}")
                print(f"[ERROR] Onboarding failed for {account_id}: {e}", file=sys.stderr)
                traceback.print_exc()
        else:
            print(f"  [DRY RUN] Would process: {pair['onboarding']}")
            result["onboarding_status"] = "dry_run"
    else:
        print(f"[WARN] No onboarding transcript for {account_id}")
        result["errors"].append("No onboarding transcript found")

    return result


def write_summary(results: list, run_id: str):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    summary = {
        "run_id": run_id,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "total": len(results),
        "success": sum(1 for r in results if r["demo_status"] == "success"),
        "errors": sum(1 for r in results if "error" in [r["demo_status"], r["onboarding_status"]]),
        "results": results,
    }
    log_path = LOG_DIR / f"batch_run_{run_id}.json"
    log_path.write_text(json.dumps(summary, indent=2))
    print(f"\n[OK] Batch summary saved: {log_path}")
    return summary


def main():
    parser = argparse.ArgumentParser(description="Clara Answers - Batch Processor")
    parser.add_argument("--dataset-dir", default=str(DATASET_DIR), help="Path to dataset directory")
    parser.add_argument("--dry-run", action="store_true", help="Show what would run without executing")
    parser.add_argument("--account-id", help="Process only a specific account")
    args = parser.parse_args()

    dataset_path = Path(args.dataset_dir)
    if not dataset_path.exists():
        print(f"[ERROR] Dataset directory not found: {dataset_path}", file=sys.stderr)
        print("Creating sample dataset structure for demonstration...")
        create_sample_dataset(dataset_path)

    pairs = find_transcript_pairs(dataset_path)

    if args.account_id:
        pairs = [p for p in pairs if p["account_id"] == args.account_id]

    if not pairs:
        print("[WARN] No transcript pairs found. Check dataset directory structure.")
        print("Expected: demo/*.txt and onboarding/*.txt OR *_demo.txt and *_onboarding.txt")
        sys.exit(1)

    print(f"\n{'='*60}")
    print(f"Clara Answers Batch Pipeline")
    print(f"Dataset: {dataset_path}")
    print(f"Pairs found: {len(pairs)}")
    print(f"Dry run: {args.dry_run}")
    print(f"{'='*60}")

    for p in pairs:
        print(f"  - {p['account_id']}: demo={'✓' if p['demo'] else '✗'} | onboarding={'✓' if p['onboarding'] else '✗'}")

    results = []
    for pair in pairs:
        r = run_pipeline_for_pair(pair, dry_run=args.dry_run)
        results.append(r)

    run_id = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    summary = write_summary(results, run_id)

    print(f"\n{'='*60}")
    print(f"BATCH COMPLETE")
    print(f"  Total:   {summary['total']}")
    print(f"  Success: {summary['success']}")
    print(f"  Errors:  {summary['errors']}")
    print(f"{'='*60}")


def create_sample_dataset(dataset_path: Path):
    """Create sample dataset with realistic transcripts for testing."""
    (dataset_path / "demo").mkdir(parents=True, exist_ok=True)
    (dataset_path / "onboarding").mkdir(parents=True, exist_ok=True)

    samples = [
        {
            "name": "acme_fire_protection",
            "demo": """
Sales Rep: Hi, thanks for joining us today. Can you tell me about your business?
Client: Sure, I'm John Smith from Acme Fire Protection. We do fire suppression systems, 
sprinkler installation and maintenance, and fire alarm monitoring for commercial clients 
in the Dallas area.
Sales Rep: What's your biggest pain point with incoming calls right now?
Client: We get emergency calls at all hours. Our admin can't handle the volume, 
and after hours calls go to voicemail. We lose jobs that way.
Sales Rep: What counts as an emergency for you?
Client: Active sprinkler discharge, fire alarm activation, anything that's actively going off.
Sales Rep: And where are you located?
Client: We're at 1450 Commerce Drive, Dallas, Texas. We're open Monday through Friday.
Sales Rep: This is where Clara can really help you — routing those emergency calls 24/7.
""",
            "onboarding": """
Onboarding Specialist: Let's finalize your Clara configuration. 
First, what are your exact business hours?
Client: Monday through Friday, 8am to 5pm Central time.
Onboarding: And the after-hours emergency contact?
Client: Call our dispatch line at 214-555-0198. If no answer in 30 seconds, try Mike at 214-555-0147.
Onboarding: Any integration constraints we should know about?
Client: Yes — never create sprinkler jobs in ServiceTrade automatically. 
Those need human review first. Alarm jobs are fine to auto-create.
Onboarding: What should Clara say if the transfer fails completely?
Client: Tell them we're paging our on-call technician and they'll be called back within 15 minutes.
Onboarding: Perfect. Anything else?
Client: Non-emergency after hours — just take a message, we'll call back next business day.
""",
        },
        {
            "name": "guardian_electrical",
            "demo": """
Sales Rep: Thanks for taking the time today. Tell me about Guardian Electrical.
Client: We're a commercial electrical contractor based in Phoenix, Arizona. 
Sarah Chen speaking. We handle everything from panel upgrades to emergency electrical failures.
Sales Rep: How are you handling calls currently?
Client: Badly. We have one receptionist who is overwhelmed. Emergency calls after hours 
just ring out. We've definitely lost customers because of it.
Sales Rep: What would qualify as an emergency for your customers?
Client: Power outage, electrical fire risk, anything sparking or burning smell, 
total loss of power to a commercial facility.
Sales Rep: Do you use any field service software?
Client: Yes, we use ServiceTrade for job management.
""",
            "onboarding": """
Onboarding: What are Guardian Electrical's business hours?
Client: Monday through Friday, 7am to 6pm Mountain Standard Time. 
We don't observe daylight saving, so it's always MST.
Onboarding: Emergency routing?
Client: Primary is our operations line: 602-555-0211. 
If busy or no answer after 45 seconds, escalate to Sarah Chen personally at 602-555-0199.
Onboarding: Any ServiceTrade constraints?
Client: For emergencies, go ahead and create the job in ServiceTrade automatically. 
For non-emergency after-hours, just take a message — don't create jobs.
Onboarding: Transfer fail message?
Client: Say that our emergency response team has been notified and will contact them 
within 20 minutes.
Onboarding: Office address?
Client: 875 North Industrial Parkway, Phoenix, AZ 85021.
""",
        },
        {
            "name": "metro_hvac_services",
            "demo": """
Sales Rep: Welcome! Who am I speaking with?
Client: This is David Park, operations manager at Metro HVAC Services in Chicago.
Sales Rep: What services do you offer?
Client: Commercial HVAC installation, maintenance contracts, emergency repair, 
and refrigeration systems for restaurants and grocery stores.
Sales Rep: What's driving your interest in AI answering?
Client: We have 24/7 emergency coverage for our refrigeration clients. 
A freezer failure at a grocery store is a real emergency — thousands in inventory at risk.
Sales Rep: So emergencies would be refrigeration failures?
Client: Yes, plus HVAC complete failures in summer or winter when it's life-safety.
Heating failure below zero, cooling failure above 95 degrees.
""",
            "onboarding": """
Onboarding: Let's lock in the details. Business hours?
Client: Monday through Saturday, 7am to 7pm Central time.
Onboarding: Emergency contacts?
Client: Our 24/7 dispatch is 312-555-0155. That's the primary for all emergencies.
If no answer within 30 seconds, call our emergency cell pool at 312-555-0177.
Onboarding: For the refrigeration emergencies, what should Clara collect?
Client: Name, number, address, and specifically ask what type of equipment failed 
and the current temperature reading if they have it.
Onboarding: What about non-emergency after hours?
Client: Standard HVAC maintenance requests — take a message for next business day.
But refrigeration issues after hours always get treated as emergency regardless.
Onboarding: Any no-gos?
Client: Don't schedule inspections automatically. All scheduling goes through our ops team.
""",
        },
        {
            "name": "pacific_alarm_systems",
            "demo": """
Sales Rep: Hi, thanks for meeting today. Can you introduce your company?
Client: Pacific Alarm Systems, based in Seattle. I'm Tom Rivera, founder.
We install and monitor fire and security alarm systems for commercial properties.
Sales Rep: Tell me about your call challenges.
Client: Alarm activations need immediate response. We also get a lot of 
test calls and false alarms that clog up our lines.
Sales Rep: How do you differentiate real emergencies from false alarms?
Client: If the property is occupied and the alarm is active, it's real.
If it's a scheduled test, it's logged but not urgent.
Sales Rep: What do you currently use for job management?
Client: We're evaluating ServiceTrade. Not fully on it yet.
""",
            "onboarding": """
Onboarding: What are your final business hours?
Client: Monday through Friday, 8am to 5pm Pacific time.
Onboarding: Emergency routing procedure?
Client: All alarm activations go to our central station at 206-555-0133.
If no answer in 20 seconds, our duty manager Lisa at 206-555-0144.
Onboarding: You mentioned ServiceTrade evaluation — what's the status?
Client: We went live last month. Go ahead and create monitoring tickets for emergencies.
Do not create tickets for scheduled tests.
Onboarding: Address?
Client: 2200 First Avenue South, Suite 400, Seattle, WA 98134.
Onboarding: Transfer failure protocol?
Client: Tell them our central station has been alerted and a technician will 
contact them within 10 minutes for verified emergencies.
""",
        },
        {
            "name": "sunbelt_fire_suppression",
            "demo": """
Sales Rep: Good afternoon! Tell me about Sunbelt Fire Suppression.
Client: We're based in Atlanta, Georgia. Lisa Johnson here, VP of operations.
We do kitchen suppression systems for restaurants, commercial fire suppression,
and we also handle Ansul system maintenance.
Sales Rep: What's your current call handling like?
Client: Our office manager handles everything. When she's out, chaos happens.
Sales Rep: What situations do customers call about urgently?
Client: Suppression system discharge, kitchen fires, system malfunctions during service.
Restaurant clients are especially nervous about system failures during dinner rush.
""",
            "onboarding": """
Onboarding: Let's finalize Sunbelt's configuration. Business hours?
Client: Monday through Friday, 7:30am to 5:30pm Eastern time.
Onboarding: Emergency contact chain?
Client: Call our service hotline first: 404-555-0122.
Backup is our senior tech Robert at 404-555-0188.
Final escalation to me, Lisa, at 404-555-0199.
Onboarding: What's the timeout between each escalation attempt?
Client: Try each number for 30 seconds before moving to the next.
Onboarding: ServiceTrade usage?
Client: Yes, we're fully on ServiceTrade. Create suppression emergency jobs automatically.
For Ansul maintenance requests — do not auto-create, those need proper scoping.
Onboarding: Address?
Client: 3400 Peachtree Road NE, Atlanta, GA 30326.
Onboarding: After-hours non-emergency?
Client: Take name, number, system type, and tell them we'll call back first thing morning.
""",
        },
    ]

    for s in samples:
        demo_path = dataset_path / "demo" / f"{s['name']}_demo.txt"
        onb_path  = dataset_path / "onboarding" / f"{s['name']}_onboarding.txt"
        demo_path.write_text(s["demo"].strip())
        onb_path.write_text(s["onboarding"].strip())
        print(f"[SAMPLE] Created: {demo_path.name} + {onb_path.name}")

    print(f"\n[OK] Sample dataset created at: {dataset_path}")


if __name__ == "__main__":
    main()
