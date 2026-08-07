# IKONYA

IKONYA is a local AI operating-system runtime. Gemini interprets natural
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
GEMINI_API_KEY=your_google_ai_studio_key
IKONYA_GEMINI_MODEL=gemini-flash-latest
```

The legacy key name `gemini-flash-latest` remains supported for this existing
workspace, but `GEMINI_API_KEY` is the preferred configuration name.

## Run and verify

```powershell
pip install -r requirements.txt
python main.py --text "Open calculator"
python -m unittest discover -s tests -v
```

The voice loop is started by running `python main.py` after its optional audio
and Windows desktop dependencies are installed.
