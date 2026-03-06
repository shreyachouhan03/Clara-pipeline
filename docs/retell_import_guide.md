# Retell Agent Import Guide

## Overview
If Retell's free tier does not expose programmatic agent creation via API,
use this guide to manually import the generated agent spec into Retell's UI.

---

## Step 1: Get Your Agent Spec
After running the pipeline, your agent spec is at:
```
outputs/accounts/<account_id>/v1/agent_spec.json   ← after demo
outputs/accounts/<account_id>/v2/agent_spec.json   ← after onboarding
```

---

## Step 2: Log Into Retell
1. Go to https://www.retellai.com
2. Sign up for a free account
3. Navigate to **Agents** → **Create Agent**

---

## Step 3: Configure the Agent

### Agent Name
Copy from `agent_spec.json`:
```json
"agent_name": "Clara - Acme Fire Protection"
```

### Voice
From the spec:
```json
"voice": {
  "voice_id": "11labs-Rachel",
  "style": "professional and warm"
}
```
Select **Rachel** (ElevenLabs) or the closest available voice.

### System Prompt
1. Open `agent_spec.json`
2. Find the `"system_prompt"` field
3. Copy the entire prompt text (it is long — copy all of it)
4. Paste into Retell's **System Prompt** field

### Key Variables / Dynamic Variables
In Retell's variable configuration, add these from `key_variables`:

| Variable Name              | Value from spec                      |
|----------------------------|--------------------------------------|
| `company_name`             | `key_variables.company_name`         |
| `timezone`                 | `key_variables.timezone`             |
| `business_hours_start`     | `key_variables.business_hours_start` |
| `business_hours_end`       | `key_variables.business_hours_end`   |
| `emergency_primary_contact`| `key_variables.emergency_primary_contact` |
| `office_address`           | `key_variables.office_address`       |

### Call Transfer
Set up call transfer tool in Retell:
- Transfer timeout: see `call_transfer_protocol.timeout_seconds`
- On fail message: see `fallback_protocol.message`

---

## Step 4: Test the Agent
1. Use Retell's built-in test call feature
2. Test the business hours flow (greeting, name collection, transfer)
3. Test the after-hours flow (emergency confirm, address collection)

---

## Step 5: Versioning
- Label the agent in Retell with the version: e.g., `Clara - Acme v1`
- After onboarding, repeat with `v2` spec and label it `Clara - Acme v2`
- Keep both agents in Retell during transition

---

## Programmatic Import (When API Access is Available)
If you have Retell API access, use:

```bash
python3 scripts/retell_import.py --account-id <account_id> --version v1
```

This script reads the agent_spec.json and calls:
`POST https://api.retellai.com/create-agent`

Set your API key:
```bash
export RETELL_API_KEY=your_key_here
```
