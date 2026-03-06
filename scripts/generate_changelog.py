#!/usr/bin/env python3
"""
Clara Answers - Diff Viewer & Changelog Generator
Generates human-readable changelogs comparing v1 and v2 memo/agent specs.
"""

import json
import os
import sys
import argparse
from pathlib import Path
from datetime import datetime

OUTPUTS_DIR = Path(os.environ.get("OUTPUTS_DIR", "./outputs/accounts"))


def flatten(obj, prefix=""):
    """Flatten nested dict to dot-notation keys."""
    items = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            new_key = f"{prefix}.{k}" if prefix else k
            if isinstance(v, (dict, list)):
                items.update(flatten(v, new_key))
            else:
                items[new_key] = v
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            new_key = f"{prefix}[{i}]"
            if isinstance(v, (dict, list)):
                items.update(flatten(v, new_key))
            else:
                items[new_key] = v
    else:
        items[prefix] = obj
    return items


def diff_dicts(v1: dict, v2: dict, ignore_keys: set = None) -> dict:
    """Returns structured diff between two dicts."""
    ignore = ignore_keys or {
        "_version", "_created_at", "_updated_at", "_call_type",
        "_extraction_method", "generated_at", "version"
    }

    f1 = flatten(v1)
    f2 = flatten(v2)

    all_keys = set(f1.keys()) | set(f2.keys())
    added    = {}
    removed  = {}
    changed  = {}
    unchanged = {}

    for k in sorted(all_keys):
        # Skip internal meta keys
        if any(k.startswith(ign) or k == ign for ign in ignore):
            continue

        if k in f2 and k not in f1:
            if f2[k] not in (None, [], {}, ""):
                added[k] = f2[k]
        elif k in f1 and k not in f2:
            removed[k] = f1[k]
        elif f1[k] != f2[k]:
            changed[k] = {"from": f1[k], "to": f2[k]}
        else:
            unchanged[k] = f1[k]

    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "unchanged_count": len(unchanged),
    }


def generate_markdown_changelog(account_id: str, diff: dict, timestamp: str) -> str:
    lines = [
        f"# Changelog: {account_id}",
        f"",
        f"**Generated:** {timestamp}",
        f"**Transition:** v1 (demo) → v2 (onboarding)",
        f"",
    ]

    if diff["changed"]:
        lines.append("## 🔄 Updated Fields")
        lines.append("")
        for field, change in diff["changed"].items():
            lines.append(f"### `{field}`")
            lines.append(f"- **Before (v1):** `{change['from']}`")
            lines.append(f"- **After (v2):** `{change['to']}`")
            lines.append("")
    else:
        lines.append("## 🔄 Updated Fields\n\nNo field-level changes detected.\n")

    if diff["added"]:
        lines.append("## ✅ Newly Confirmed Fields")
        lines.append("")
        for field, value in diff["added"].items():
            lines.append(f"- **`{field}`:** `{value}`")
        lines.append("")

    if diff["removed"]:
        lines.append("## ❌ Removed Fields")
        lines.append("")
        for field, value in diff["removed"].items():
            lines.append(f"- **`{field}`:** was `{value}`")
        lines.append("")

    lines.append(f"## 📊 Summary")
    lines.append(f"- Fields changed: {len(diff['changed'])}")
    lines.append(f"- Fields added: {len(diff['added'])}")
    lines.append(f"- Fields removed: {len(diff['removed'])}")
    lines.append(f"- Fields unchanged: {diff['unchanged_count']}")
    lines.append("")

    return "\n".join(lines)


def generate_changelog_for_account(account_id: str):
    account_dir = OUTPUTS_DIR / account_id
    v1_memo = account_dir / "v1" / "account_memo.json"
    v2_memo = account_dir / "v2" / "account_memo.json"
    v1_spec = account_dir / "v1" / "agent_spec.json"
    v2_spec = account_dir / "v2" / "agent_spec.json"

    if not v1_memo.exists():
        print(f"[WARN] v1 memo missing for {account_id}", file=sys.stderr)
        return
    if not v2_memo.exists():
        print(f"[WARN] v2 memo missing for {account_id} — onboarding not yet processed", file=sys.stderr)
        return

    m1 = json.loads(v1_memo.read_text())
    m2 = json.loads(v2_memo.read_text())
    memo_diff = diff_dicts(m1, m2)

    spec_diff = {}
    if v1_spec.exists() and v2_spec.exists():
        s1 = json.loads(v1_spec.read_text())
        s2 = json.loads(v2_spec.read_text())
        # Only diff key_variables for readability
        spec_diff = diff_dicts(
            s1.get("key_variables", {}),
            s2.get("key_variables", {}),
        )

    timestamp = datetime.utcnow().isoformat() + "Z"

    # Write JSON changelog
    changelog_json = {
        "account_id": account_id,
        "timestamp": timestamp,
        "from_version": "v1",
        "to_version": "v2",
        "memo_diff": memo_diff,
        "agent_spec_key_variables_diff": spec_diff,
    }
    json_path = account_dir / "v2" / "changelog.json"
    json_path.write_text(json.dumps(changelog_json, indent=2))
    print(f"[OK] JSON changelog: {json_path}")

    # Write markdown changelog
    md_content = generate_markdown_changelog(account_id, memo_diff, timestamp)
    md_path = account_dir / "v2" / "changelog.md"
    md_path.write_text(md_content)
    print(f"[OK] Markdown changelog: {md_path}")

    return changelog_json


def generate_all_changelogs():
    if not OUTPUTS_DIR.exists():
        print(f"[ERROR] Outputs dir not found: {OUTPUTS_DIR}", file=sys.stderr)
        sys.exit(1)

    accounts = [d for d in OUTPUTS_DIR.iterdir() if d.is_dir() and d.name != "logs"]
    print(f"[INFO] Generating changelogs for {len(accounts)} accounts...")

    for account_dir in sorted(accounts):
        generate_changelog_for_account(account_dir.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clara Answers - Changelog Generator")
    parser.add_argument("--account-id", help="Generate changelog for specific account only")
    args = parser.parse_args()

    if args.account_id:
        generate_changelog_for_account(args.account_id)
    else:
        generate_all_changelogs()
