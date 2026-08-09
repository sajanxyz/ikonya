# IKONYA

IKONYA is a local AI operating-system runtime. A health-aware Gemini model router interprets natural
language, but it never receives direct authority to execute Python or control
Windows. Every external operation passes through a typed capability registry,
risk policy, confirmation gate, executor, recovery manager, and local audit.

## Phase 2 execution architecture

```mermaid
flowchart LR
    U["User request"] --> P["Gemini semantic planner"]
    P --> V["Plan validation + capability registry"]
    V --> A["Risk and trust authorization"]
    A -->|"Medium / high risk"| C["Human confirmation"]
    A -->|"Allowed"| E["Plan executor"]
    C --> E
    E --> R["Bounded recovery manager"]
    E --> T["Action + recovery audit"]
    E --> M["Execution skill memory"]
    U --> CM["Conversation memory"]
    M --> CM
```

- The planner can select only capabilities in `core/capabilities.py`.
- Unknown tools, malformed arguments, invalid dependencies, and invented
  capability names are rejected before execution.
- Low-risk actions run directly. Medium-risk actions require confirmation
  unless the user explicitly grants a 30-day, per-capability trust permission.
  High and critical actions always require confirmation.
- Idempotent actions can receive bounded retries. Non-idempotent actions never
  receive an automatic retry after an uncertain result.
- Every action and recovery decision is stored locally in `data/ikonya.db`.

## Configure Gemini

Create `.env` from `.env.example`:

```env
GEMINI_API_KEYS=first_google_ai_studio_key,second_google_ai_studio_key
IKONYA_MODEL_PRIMARY=gemini-3.6-flash
IKONYA_MODEL_REASONING=gemini-3.5-flash
IKONYA_MODEL_ENGINEERING=gemini-2.5-pro
IKONYA_MODEL_FAST=gemini-3.5-flash-lite
IKONYA_MODEL_EMBEDDING=gemini-embedding-2
```

`GEMINI_API_KEYS` accepts any number of comma-separated keys. Each key is
validated against Gemini's available-model list, health-scored, usage-tracked,
and automatically bypassed on quota, rate-limit, authentication, or temporary
service failures. `GEMINI_API_KEY` remains supported for a one-key setup.

## Model routing

| Workload | Preferred model | Fallback order |
| --- | --- | --- |
| Conversation and tool-use planning | `gemini-3.6-flash` | 3.5 Flash → 2.5 Flash → Flash-Lite |
| Deep reasoning, debugging, research | `gemini-3.5-flash` | 3.6 Flash → 2.5 Pro → 2.5 Flash |
| Architecture and security engineering | `gemini-2.5-pro` | 3.5 Flash → 3.6 Flash → 2.5 Flash |
| Classification, extraction, summaries | `gemini-3.5-flash-lite` | 2.5 Flash-Lite → 3.1 Flash-Lite → 3.6 Flash |
| Durable memory embeddings | `gemini-embedding-2` | Deterministic local embedding continuity |

`data/ikonya.db` retains only key fingerprints—never API keys—along with
per-model request, success/failure, and token totals. A quota or service
failure cools down the affected key and tries the next healthy key; an invalid
key is disabled without interrupting other keys.

## Run and verify

```powershell
pip install -r requirements.txt
python main.py --text "Open calculator"
python -m unittest discover -s tests -v
```

The voice loop is started by running `python main.py` after its optional audio
and Windows desktop dependencies are installed.
