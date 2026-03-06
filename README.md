# Clara Answers — Automation Pipeline

> Demo Call → Retell Agent Draft → Onboarding Update → Agent Revision
> Zero-cost · n8n · Python · Docker

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                     PIPELINE A — Demo Call                          │
│                                                                     │
│  Transcript (.txt) ──► extract_memo.py ──► account_memo.json (v1)  │
│                               │                                     │
│                               ▼                                     │
│                    generate_agent_spec.py ──► agent_spec.json (v1) │
│                               │                                     │
│                               ▼                                     │
│                     Task Tracker (Asana / Notion)                   │
└─────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────┐
│                   PIPELINE B — Onboarding Call                      │
│                                                                     │
│  Transcript (.txt) ──► extract_memo.py ──► v2 memo (merged)        │
│                               │                                     │
│                               ▼                                     │
│                    generate_agent_spec.py ──► agent_spec.json (v2) │
│                               │                                     │
│                               ▼                                     │
│                    generate_changelog.py ──► changelog.json/.md    │
└─────────────────────────────────────────────────────────────────────┘

Orchestrated by: n8n (Docker) — webhooks + executeCommand nodes
LLM: Groq free tier (llama3-70b) OR local Ollama OR rule-based fallback
Storage: Local JSON files in /outputs/accounts/<account_id>/v1 and v2
```

---

## Data Flow

```
dataset/
  demo/
    <account>_demo.txt       ─── Pipeline A ──► outputs/accounts/<id>/v1/
  onboarding/
    <account>_onboarding.txt ─── Pipeline B ──► outputs/accounts/<id>/v2/

outputs/accounts/<account_id>/
  v1/
    account_memo.json        (extracted from demo call)
    agent_spec.json          (generated Retell agent draft)
  v2/
    account_memo.json        (merged: demo + onboarding)
    agent_spec.json          (updated agent spec)
    changelog.json           (structured diff)
    changelog.md             (human-readable diff)
```

---

## Prerequisites

- Docker + Docker Compose (https://docs.docker.com/get-docker/)
- Python 3.10+ (for running scripts locally, optional if using Docker)
- A free Groq API key (https://console.groq.com) — **OR** local Ollama — **OR** no LLM (rule-based fallback)

---

## Quick Start

### 1. Clone and configure

```bash
git clone <your-repo-url>
cd clara-pipeline

cp .env.example .env
# Edit .env — set GROQ_API_KEY if using Groq
```

### 2. Start n8n

```bash
docker compose up -d n8n
```

Open n8n at: **http://localhost:5678**
Login: `admin` / `claraadmin` (or whatever you set in `.env`)

### 3. Import the workflow

1. In n8n UI: **Settings** → **Import from file**
2. Upload: `workflows/clara_pipeline.n8n.json`
3. Click **Save** and **Activate**

### 4. Prepare your dataset

```
dataset/
  demo/
    company_a_demo.txt
    company_b_demo.txt
    ...
  onboarding/
    company_a_onboarding.txt
    company_b_onboarding.txt
    ...
```

Naming convention: `<account_id>_demo.txt` and `<account_id>_onboarding.txt`
The `<account_id>` part (before `_demo`/`_onboarding`) links the pair.

### 5. Run the batch pipeline

**Option A — via n8n UI:**
1. Open workflow → Find **"Batch: Cron / Manual Trigger"** node
2. Click **Execute Node**

**Option B — directly via Python:**
```bash
# With Docker (recommended)
docker exec clara-n8n python3 /app/scripts/batch_process.py --dataset-dir /app/dataset

# Or locally
OUTPUTS_DIR=./outputs/accounts GROQ_API_KEY=your_key python3 scripts/batch_process.py
```

**Option C — single account:**
```bash
python3 scripts/batch_process.py --account-id acme_fire_protection
```

---

## Running Individual Pipeline Steps

### Pipeline A: Demo → v1

```bash
# Step 1: Extract memo
python3 scripts/extract_memo.py dataset/demo/acme_fire_protection_demo.txt \
  --type demo --account-id acme_fire_protection

# Step 2: Generate agent spec
python3 scripts/generate_agent_spec.py acme_fire_protection --version v1
```

### Pipeline B: Onboarding → v2

```bash
# Step 1: Extract + merge memo
python3 scripts/extract_memo.py dataset/onboarding/acme_fire_protection_onboarding.txt \
  --type onboarding --account-id acme_fire_protection

# Step 2: Generate updated agent spec
python3 scripts/generate_agent_spec.py acme_fire_protection --version v2

# Step 3: Generate changelog
python3 scripts/generate_changelog.py --account-id acme_fire_protection
```

---

## LLM Configuration

Set `LLM_BACKEND` in `.env`:

| Value | Description | Cost |
|-------|-------------|------|
| `groq` | Groq API — llama3-70b-8192 (default) | Free (14,400 req/day) |
| `ollama` | Local Ollama instance | Free |
| `rule_based` | Pattern matching, no LLM | Free, always works |

### Using Groq (recommended)
1. Sign up at https://console.groq.com — no credit card
2. Create an API key
3. Set `GROQ_API_KEY=your_key_here` in `.env`

### Using Ollama (offline)
```bash
# Uncomment ollama service in docker-compose.yml, then:
docker compose up -d ollama
docker exec clara-ollama ollama pull llama3
# Set LLM_BACKEND=ollama in .env
```

---

## Dashboard

```bash
python3 scripts/dashboard.py
# Open http://localhost:8080
```

Shows all accounts, v1/v2 memos, and visual diff of changelogs.

---

## Retell Integration

### Free tier (manual import)
See `docs/retell_import_guide.md` for step-by-step instructions.

### With API access
```bash
export RETELL_API_KEY=your_key
python3 scripts/retell_import.py acme_fire_protection --version v1
python3 scripts/retell_import.py acme_fire_protection --version v2  # after onboarding
```

---

## n8n Webhook API

Once the workflow is active, trigger pipelines via HTTP:

### Demo call
```bash
curl -X POST http://localhost:5678/webhook/clara/demo \
  -H "Content-Type: application/json" \
  -d '{"account_id": "acme_fire_protection", "transcript_path": "/app/dataset/demo/acme_fire_protection_demo.txt"}'
```

### Onboarding call
```bash
curl -X POST http://localhost:5678/webhook/clara/onboarding \
  -H "Content-Type: application/json" \
  -d '{"account_id": "acme_fire_protection", "transcript_path": "/app/dataset/onboarding/acme_fire_protection_onboarding.txt"}'
```

---

## Output File Reference

### `account_memo.json`
| Field | Description |
|-------|-------------|
| `account_id` | Stable identifier derived from filename |
| `company_name` | Extracted company name |
| `business_hours` | `{days, start, end, timezone}` |
| `office_address` | Physical address |
| `services_supported` | List of service types |
| `emergency_definition` | What qualifies as an emergency |
| `emergency_routing_rules` | `{primary_contact, order, fallback}` |
| `non_emergency_routing_rules` | Non-emergency handling |
| `call_transfer_rules` | `{timeout_seconds, retries, message_on_fail}` |
| `integration_constraints` | ServiceTrade / CRM rules |
| `after_hours_flow_summary` | After-hours behavior summary |
| `office_hours_flow_summary` | Business hours behavior summary |
| `questions_or_unknowns` | Missing/ambiguous fields flagged |
| `notes` | Short notes |
| `_version` | `v1` or `v2` |
| `_call_type` | `demo` or `onboarding` |
| `_extraction_method` | `groq`, `ollama`, or `rule_based` |

### `agent_spec.json`
| Field | Description |
|-------|-------------|
| `agent_name` | Display name for Retell |
| `version` | v1 or v2 |
| `voice` | Voice ID and style |
| `system_prompt` | Full generated conversation prompt |
| `key_variables` | Structured variables for Retell dynamic config |
| `tool_invocation_placeholders` | Transfer, ticket creation placeholders |
| `call_transfer_protocol` | Transfer method, timeout, retry, fail message |
| `fallback_protocol` | What to do when all transfers fail |
| `conversation_rules` | Hard rules for agent behavior |
| `integration_constraints` | Constraints passed from memo |
| `questions_or_unknowns` | Outstanding questions at time of generation |

---

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `GROQ_API_KEY` | If using Groq | — | Groq API key |
| `LLM_BACKEND` | No | `groq` | `groq` / `ollama` / `rule_based` |
| `OLLAMA_URL` | If Ollama | `http://localhost:11434` | Ollama endpoint |
| `OUTPUTS_DIR` | No | `./outputs/accounts` | Where to write outputs |
| `DATASET_DIR` | No | `./dataset` | Where to read transcripts |
| `N8N_USER` | No | `admin` | n8n UI username |
| `N8N_PASSWORD` | No | `claraadmin` | n8n UI password |
| `TASK_TRACKER_WEBHOOK_URL` | No | — | Asana/Notion webhook |
| `TASK_TRACKER_API_KEY` | No | — | Task tracker API key |
| `RETELL_API_KEY` | No | — | Retell API key (if available) |

---

## Known Limitations

1. **Rule-based extraction accuracy**: Without a good LLM, extraction is pattern-based. It works well for structured transcripts but may miss nuanced details in natural conversation. Groq (free) dramatically improves this.

2. **Transcript-only**: Audio transcription is not included. If you have audio files, transcribe them first with [Whisper](https://github.com/openai/whisper) (free, local): `whisper audio.mp3 --output_format txt`

3. **n8n executeCommand**: Requires Python 3 to be available inside the n8n container. The docker-compose.yml installs it on startup. If it fails, use the `python-worker` service: `docker compose --profile python-worker up`.

4. **Retell API**: Free Retell tier may not expose programmatic agent creation. Use the manual import guide (`docs/retell_import_guide.md`) or the `retell_import.py` script if you have API access.

5. **Idempotency**: Running the batch twice is safe — it overwrites files but does not duplicate task tracker items (though it will create a new tracker item per run if connected).

---

## What I Would Improve with Production Access

1. **Streaming LLM extraction** with structured output / JSON schema enforcement (Groq supports this)
2. **Whisper auto-transcription** step before extraction for audio inputs
3. **Retell webhook listener** to capture real call outcomes and auto-update memos
4. **Supabase or Postgres** for proper versioned storage with row-level locking
5. **Conflict resolution UI** — flag ambiguous onboarding changes for human review before applying
6. **Confidence scoring** per extracted field — fields below threshold go to `questions_or_unknowns`
7. **Asana task lifecycle** — auto-close task when v2 is generated and approved
8. **Email/Slack notification** when v2 agent spec is ready for Retell import

---

## Project Structure

```
clara-pipeline/
├── docker-compose.yml          ← n8n + Python worker
├── .env.example                ← All env vars documented
├── workflows/
│   └── clara_pipeline.n8n.json ← n8n workflow export (import this)
├── scripts/
│   ├── extract_memo.py         ← Pipeline A+B: transcript → memo JSON
│   ├── generate_agent_spec.py  ← Memo → Retell agent spec JSON
│   ├── generate_changelog.py   ← v1 vs v2 diff and changelog
│   ├── batch_process.py        ← Run all 10 files end-to-end
│   ├── retell_import.py        ← Optional: push spec to Retell API
│   └── dashboard.py            ← Local web UI to view outputs
├── dataset/
│   ├── demo/                   ← Put demo transcripts here (*.txt)
│   └── onboarding/             ← Put onboarding transcripts here (*.txt)
├── outputs/
│   ├── accounts/
│   │   └── <account_id>/
│   │       ├── v1/
│   │       │   ├── account_memo.json
│   │       │   └── agent_spec.json
│   │       └── v2/
│   │           ├── account_memo.json
│   │           ├── agent_spec.json
│   │           ├── changelog.json
│   │           └── changelog.md
│   └── logs/
│       └── batch_run_<timestamp>.json
├── docs/
│   └── retell_import_guide.md  ← Manual Retell setup steps
└── README.md
```
