# Daily Reflection Tree
### DT Fellowship Assignment — R1 System Entry

A deterministic end-of-day reflection tool. No LLM at runtime. Same answers always produce the same path.

---

## What's In This Repo

```
/tree/
  reflection-tree.json     ← The full decision tree (Part A — main deliverable)
  tree-diagram.mermaid     ← Visual diagram of all branches (Part A)

/agent/
  index.html               ← Web UI agent — open in browser (Part B)
  cli.py                   ← Python CLI agent — run in terminal (Part B)

/transcripts/
  persona-1-victor.md      ← Full run: internal / contribution / altrocentric
  persona-2-victim.md      ← Full run: external / entitlement / self-centric

write-up.md                ← Design rationale, 2 pages (Part A)
README.md                  ← This file
```

---

## How To Read The Tree

Open `tree/reflection-tree.json`. Every node has this structure:

```json
{
  "id": "A1_OPEN",
  "type": "question",
  "axis": 1,
  "text": "How did today actually go?",
  "options": [
    { "id": "A", "text": "...", "signal": "axis1:internal" },
    { "id": "B", "text": "...", "signal": "axis1:external" }
  ],
  "next": "A1_D1"
}
```

To trace a path manually:
1. Start at `START`
2. Follow `next` through each node
3. At `question` nodes — pick an option, note its `signal`, follow `next`
4. At `decision` nodes — evaluate `rules` against accumulated signals to find the branch
5. At all other nodes (`reflection`, `bridge`, `summary`) — follow `next` directly

Every path ends at `END`. No loops. No dead ends.

---

## How To Run The Web UI

**Option A — Local server (recommended):**
```bash
cd project-root
python -m http.server 8000
# Open http://localhost:8000/agent/index.html
```

**Option B — VS Code Live Server extension:**
Right-click `agent/index.html` → Open with Live Server

The web UI loads `tree/reflection-tree.json` automatically and validates it before starting the session.

---

## How To Run The CLI

Requirements: Python 3.10+, no external packages.

```bash
# From project root
python agent/cli.py

# Or specify tree path explicitly
python agent/cli.py --tree tree/reflection-tree.json
```

The CLI validates the tree on load. If any node references a missing ID, it reports the error and exits before the session begins.

---

## The Three Axes

| Axis | Spectrum | Psychology |
|---|---|---|
| 1 — Agency | Victim ↔ Victor | Rotter (1954) Locus of Control + Dweck (2006) Growth Mindset |
| 2 — Giving | Entitlement ↔ Contribution | Campbell (2004) Psychological Entitlement + Organ (1988) OCB |
| 3 — Frame | Self-Centric ↔ Altrocentric | Maslow (1969) Self-Transcendence + Batson (2011) Perspective-Taking |

---

## Node Count

| Type | Count | Minimum Required |
|---|---|---|
| start | 1 | 1 |
| question | 11 | 8+ |
| decision | 6 | 4+ |
| reflection | 6 | 4+ |
| bridge | 2 | 2+ |
| summary | 1 | 1+ |
| end | 1 | 1 |
| **Total** | **28** | **25+** |

---

## Guardrails Built In

**No LLM at runtime.** Neither agent makes any API call. Verified: grep both files for `fetch`, `openai`, `anthropic`, `requests` — none found outside the tree loader.

**Tree validated on load.** Both agents run structural checks before starting: broken node references, missing required types, questions with fewer than 2 options. Session won't start on an invalid tree.

**Deterministic routing.** Decision nodes evaluate simple conditionals — string equality and integer comparisons against tallied signals. Same answers always route to the same next node.

**Interpolation only.** Reflection and summary text uses `{nodeId.answer}` placeholders replaced from recorded answers. No text generation anywhere.