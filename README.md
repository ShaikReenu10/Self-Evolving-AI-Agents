# LS-CM Self-Evolving AI Debugger

**LS-CM (Long-Short Collaborative Memory)** is a self-evolving AI debugging platform that automates software testing, fault localization, and patch generation around a frozen LLM backbone.

The architecture integrates three cooperating memory and decision components:
- **STM (Short-Term Memory)**: Query-conditioned hybrid code retrieval blending sparse BM25 (`rank-bm25`) and dense semantic embeddings with rank normalization.
- **LTM (Long-Term Memory)**: PPO-inspired policy learning that discovers which debugging strategies (e.g., stack trace tracing, hypothesis-driven exploration, boundary analysis) succeed over episodes, employing a log-usage exploration bonus and epsilon-greedy exploration.
- **SECE (Self-Evolving Context Engineering)**: Upper Confidence Bound (UCB1) multi-armed bandit controller that dynamically adapts prompt templates based on real-world execution feedback.
- **Unified Patch Synthesis & Validation**: Generates patch proposals with unified diffs, applies them safely with verbatim matching and automatic `.bak` backups, and re-executes tests to verify fixes.

---

## 🌟 Core Feature: Clean-Repository 0% Baseline Handling

A critical behavioral requirement of LS-CM is explicit **Clean-Repository Handling**:

> **The Problem with Naive AI Debuggers:**
> When an agent scans a clean codebase (all tests pass, no bugs exist), traditional metrics misleadingly report a **100% success rate**, creating false positives in benchmark reporting.

LS-CM prevents this by actively detecting clean scans:
1. All repository tests pass (`status == 'passed'`).
2. AND fault localization confidence is below threshold (`< 0.15`) OR the LLM explicitly concludes `"no_bug_found": true`.

When a clean scan occurs:
- `episode.is_clean_scan = True`
- `episode.status = 'clean'`
- `episode.reward = 0.0`
- `episode.fault_confidence = 0.0`
- No spurious `FaultLocalization` records are created.
- **Policy Protection**: Clean scans **do not update** LTM strategy policy or SECE bandit weights, ensuring neutral checks do not degrade learned debugging strategies.

### Metrics State Matrix

| Repository State | Success Rate Display | Average Reward Display | Localization Display |
|---|---|---|---|
| **Clean (No bugs detected)** | `0% — Clean` badge | `0.0` / `0%` | `✅ No faults detected — repository is clean` |
| **Buggy, Successfully Fixed** | `100%` | `> 0.0` | `conf > 0` |
| **Buggy, Unresolved** | `0%` | `< 0.0` | `conf > 0` |

---

## 🏗️ Architecture Overview

```text
       ┌─────────────────────────────────────────────────────────────┐
       │                 User / Admin Web Interface                  │
       │    Dashboard  •  Debug Console  •  Architecture Inspector   │
       └──────────────────────────────┬──────────────────────────────┘
                                      │
       ┌──────────────────────────────▼──────────────────────────────┐
       │                      Flask 3.0 Core                         │
       │           Authentication  •  Safe File Extraction           │
       └───────┬──────────────────────┬──────────────────────┬───────┘
               │                      │                      │
       ┌───────▼────────┐     ┌───────▼────────┐     ┌───────▼────────┐
       │   STM Layer    │     │   LTM Layer    │     │   SECE Layer   │
       │  Hybrid BM25 + │     │ Softmax Policy │     │  UCB1 Bandit   │
       │ Dense Encoder  │     │   + Expl. Bonus│     │ Prompt Control │
       └───────┬────────┘     └───────┬────────┘     └───────┬────────┘
               └──────────────────────┼──────────────────────┘
                                      │
                       ┌──────────────▼──────────────┐
                       │      Frozen LLM Backbone     │
                       │   Groq API / Llama 3.3 70B   │
                       │    (Zero-Dep Fallback)      │
                       └──────────────┬──────────────┘
                                      │
               ┌──────────────────────┼──────────────────────┐
               │                      │                      │
       ┌───────▼────────┐     ┌───────▼────────┐     ┌───────▼────────┐
       │  Localization  │     │ Patch Proposal │     │  Test Runner   │
       │ Suspiciousness │     │  Unified Diff  │     │ Subprocess     │
       │ Scoring [0, 1] │     │ (.bak Rollback)│     │ Isolation      │
       └────────────────┘     └────────────────┘     └───────┬────────┘
                                                             │
                                              ┌──────────────▼────────┐
                                              │    Reward Function    │
                                              │ Execution + Churn +   │
                                              │ Confidence Feedback   │
                                              └───────────────────────┘
```

---

## ⚙️ Tech Stack

- **Backend**: Python 3.10+, Flask 3.1, Flask-SQLAlchemy 3.1, SQLite
- **LLM Backbone**: Groq API (`llama-3.3-70b-versatile` default) with local offline fallback
- **Information Retrieval**: `rank-bm25` (sparse) + TF-IDF cosine / GraphCodeBERT dense embeddings
- **Test Runner**: Sandboxed subprocess runner supporting `pytest`, `unittest`, `Maven`, `Gradle`, `npm`, `go test`, `cargo`
- **Frontend**: Jinja2 templates, Bootstrap 5, Chart.js, Bootstrap Icons
- **Security**: Allowlisted test execution, path traversal sanitization, session-based admin authorization

---

## 📋 Environment Variables

Create a `.env` file in the root directory (or copy from `.env.example`):

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | `dev-only-change-me` | Secret key for Flask session signing |
| `GROQ_API_KEY` | `""` | Groq API key (optional; offline fallback used if empty) |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | LLM model identifier |
| `RETRIEVAL_ALPHA` | `0.5` | Dense vs sparse STM mix (0 = BM25 only, 1 = dense only) |
| `USE_EMBEDDINGS` | `false` | Enable dense model embeddings (GraphCodeBERT) |
| `TEST_TIMEOUT` | `120` | Maximum subprocess execution duration (seconds) |
| `DEMO_MODE` | `true` | Enables interactive demo features and testing assists |
| `ALLOW_PATCH_APPLY`| `true` | Enables admin-controlled patch application and rollback |
| `ADMIN_USERNAME` | `admin` | Initial seeded administrator username |
| `ADMIN_PASSWORD` | `admin12345` | Initial seeded administrator password |

---

## 🚀 Quickstart & Installation

### 1. Clone & Set Up Virtual Environment

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure Environment

```powershell
copy .env.example .env
```

Edit `.env` to supply your `GROQ_API_KEY` (if using Groq LLM) or leave blank to test the offline fallback.

### 3. Launch Flask Server

```powershell
python app.py
```

The application starts on `http://127.0.0.1:5000` and automatically:
- Initializes SQLite database tables (`database/app.db`)
- Seeds the 10 core debugging strategies and 6 adaptive prompt templates
- Seeds the administrator account (`admin` / `admin12345`)

---

## 🧭 Application Usage Guide

### 1. Uploading a Repository
- Navigate to **Repositories** (`/repositories`).
- Upload a `.zip` archive containing your codebase.
- The system safe-extracts the archive (checking against directory traversal), parses source files (`.py`, `.js`, `.ts`, `.java`, `.go`, etc.), generates syntactic code chunks, and auto-detects the test framework.

### 2. Interactive Debugging (`/debug`)
- Select your indexed repository.
- Enter a bug description, stack trace, and optional failing test name.
- Click **Run LS-CM Agent**:
  1. **STM** retrieves relevant code chunks using BM25 + dense scoring.
  2. **LTM** policy selects the optimal debugging strategy.
  3. **SECE** multi-armed bandit selects the prompt configuration.
  4. The LLM generates root-cause analysis, fault localization, and candidate code patch.
  5. The test suite is executed.
  6. The execution-grounded reward is calculated and visualized.

### 3. Clean-Repository State Demonstration
- Upload a clean repository where all tests pass and no bug is present (e.g., `tests/test_clean_repo.py`).
- Run the agent against it.
- **Result**:
  - The alert banner displays: `✅ Repository is clean — no bugs detected. Tests: passed | Confidence: 0% | Reward: 0%`.
  - The Dashboard displays `0%` Average Reward, `0%` Localization Confidence, and "No faults detected".

### 4. Patch Application & Rollback
- If a patch is proposed for a buggy repository:
  - Click **Apply Patch & Re-test** (available to administrators).
  - The system backs up the target file to `{file}.bak` and applies the patch.
  - Subprocess tests are immediately re-run.
  - If tests pass, the episode status flips to `success`.
  - Click **Revert** at any time to restore the `.bak` backup.

### 5. Admin Panel (`/admin/dashboard` & `/admin/test-execution`)
- Sign in at `/admin/login` (`admin` / `admin12345`).
- Monitor system-wide scan metrics, inspect episodes, and review patch application logs.
- Clean episodes are visually marked with a green `CLEAN` badge with patch buttons suppressed.

---

## 🧪 Running the Test Suite

Run the full automated test suite with pytest:

```powershell
.venv\Scripts\pytest -v
```

### Verified Test Cases:
1. `tests/test_clean_repo.py`: Verifies clean repository detection, 0% metrics, and LTM/SECE weight preservation.
2. `tests/test_patch.py`: Validates unified diff generation, verbatim file replacement, `.bak` file backup, test re-execution, status flip to `success`, rollback, and route permissions.
3. `tests/test_admin.py`: Enforces authorization boundaries for the control plane.
4. `tests/test_core.py`: Tests command allowlist security, AST/heuristic chunking, hybrid retrieval, and test runner autodetection.
5. `tests/test_workflow.py`: Exercises the end-to-end repository ingestion, STM retrieval, LTM selection, Groq/offline analysis, and reward calculation pipeline.

---

## 📡 API Reference

| Endpoint | Method | Description |
|---|---|---|
| `/api/repository/upload` | `POST` | Upload and chunk ZIP repository |
| `/api/bug/create` | `POST` | Create a bug report for an indexed repository |
| `/api/agent/run` | `POST` | Execute the full LS-CM debugging pipeline |
| `/api/patch/apply/<id>` | `POST` | Apply candidate patch, backup `.bak`, and re-test (Admin) |
| `/api/patch/revert/<id>` | `POST` | Restore `.bak` backup file (Admin) |
| `/api/dashboard/stats` | `GET` | Returns aggregated metrics, including clean scan counts |
| `/api/dashboard/rewards` | `GET` | Returns historical episode rewards (0.0 for clean scans) |
| `/api/dashboard/localization`| `GET` | Returns suspicious file localizations (empty for clean scans) |
| `/api/dashboard/strategies` | `GET` | Returns LTM strategy usage and average reward statistics |
| `/api/dashboard/prompts` | `GET` | Returns SECE prompt usage and bandit statistics |
| `/api/architecture/results` | `GET` | Returns latest episode memory & execution telemetry |

🔗 **Live Demo:** 
https://self-evolving-ai-agents.onrender.com
