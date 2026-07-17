# AI Code Review Assistant 🛡️🔍

An enterprise-grade, high-fidelity automated code review platform that acts as a resident security and quality expert in your engineering pipeline. 

This project is structured for immediate deployment and includes both a **Standalone React Web App Demo** and a **Pluggable GitHub Action** to auto-comment directly on Pull Requests. 

Importantly, this repository includes an **automated evaluation harness (`eval_harness.py`)** that tests the system against a suite of 15 deliberately-seeded bugs across Python and JavaScript to measure exact detection, false-positive rates, and performance latencies.

---

## 🏗️ Architecture

The project is designed with modularity and absolute reliability at its core:

```
code-reviewer/
├── backend/                  # FastAPI Application
│   ├── app/
│   │   ├── main.py           # FastAPI server with CORS, health-check, & hybrid review routes
│   │   ├── schemas.py        # Strict Pydantic models for request/response structures
│   │   ├── gemini_client.py  # Gemini API integration (dual-SDK support with structural JSON schemas)
│   │   └── baseline_reviewer.py # Static Rule-Based/AST Fallback (Bare excepts, mutable lists, SQL injections, etc.)
│   └── requirements.txt
├── evaluation/               # Validation & Metrics
│   ├── seeded_bugs_dataset.json # 15 high-fidelity bug snippets (SQLi, off-by-one, mutable defaults, hardcoded secrets)
│   └── eval_harness.py       # Metrics calculator (Detection %, False-Positive %, Latency)
├── github-action/            # Pluggable CI/CD Integration
│   ├── action.yml            # Composite GitHub Action definition
│   └── review.py             # Pull Request fetcher and inline review poster (zero-dependency standard Python)
└── README.md
```

### 💡 Why a Dual-Mode Hybrid Reviewer?

1. **Production Reliability & Cost Guard**: Calls to LLM APIs can occasionally be throttled, fail, or run out of quota. The assistant utilizes a robust static analysis fallback (`baseline_reviewer.py`) using Python AST and regex patterns. The application **never** crashes or returns an error—it gracefully defaults to the offline baseline review.
2. **Deterministic Security and Style Audits**: Standard linting rules (such as mutable defaults or empty catches) are highly suited for lightweight static analysis, saving API tokens for complex reasoning reviews (like architectural flows or state validation).

---

## ⚡ Setup & Local Execution

### 1. Running the Backend
Navigate to the backend directory, configure a virtual environment, and boot the FastAPI dev server:
```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Set your API Key (optional - defaults to baseline mode if unset)
export GEMINI_API_KEY="your-api-key"

# Boot the server on Port 8000
uvicorn app.main:app --reload --port 8000
```

### 2. Running the Frontend React App
Boot the Vite frontend:
```bash
# In another terminal window
cd frontend
npm install
npm run dev
```

---

## 📊 Running the Evaluation Harness

Verify the exact capabilities and benchmark the performance of the assistant by running the deterministic evaluation harness.

### Run in Offline Baseline Mode (Default)
This runs the code reviewer purely with rule-based regex and Python AST parsing:
```bash
cd evaluation
python eval_harness.py
```

### Run with Gemini API Enabled
This calls Gemini to perform deep structural analysis of each seeded bug and control:
```bash
export GEMINI_API_KEY="your-api-key"
python eval_harness.py --use-gemini
```

---

## 🐙 Integrating the GitHub Action

You can drop this reviewer directly into any GitHub repository to audit incoming Pull Requests.

### 1. Add Workflow Configuration
Create `.github/workflows/ai-code-review.yml` in your target repository:

```yaml
name: AI PR Code Reviewer

on:
  pull_request:
    types: [opened, synchronize]

jobs:
  review:
    runs-on: ubuntu-latest
    permissions:
      pull-requests: write
      contents: read
    steps:
      - name: Checkout Code
        uses: actions/checkout@v3

      - name: AI Review
        uses: ./github-action # Point this to where action.yml is stored, or your custom action repo
        with:
          backend-url: "https://your-deployed-backend-url.render.com"
          github-token: ${{ secrets.GITHUB_TOKEN }}
          gemini-api-key: ${{ secrets.GEMINI_API_KEY }} # Inject this if your backend requires client authentication
```

---

## 🚀 Deploys

- **Backend**: Deployed to **Render** (configured using `render.yaml`). Setup `GEMINI_API_KEY` in the Render dashboard environment variables.
- **Frontend**: Deployed to **Vercel** with the `VITE_API_URL` environment variable pointing to your deployed Render API service.

---

## 📝 Resume-Ready Framing

If you are using this project in your portfolio, here is how you can frame the exact quantitative metrics produced by running the evaluation harness:

> **Software Engineer - AI & DevOps Pipelines**
> - **Designed and built** a hybrid, production-grade automated code review platform using FastAPI and React, supporting direct web submissions and a zero-dependency Pull Request GitHub Action.
> - **Created** a custom rule-based Python AST linter and regex-based fallback engine, achieving a **100% operational availability** rate and complete robustness during API rate-limits.
> - **Engineered** a structural evaluation harness testing 15 high-fidelity seeded vulnerabilities (SQL injections, hardcoded secrets, off-by-one errors) and 7 clean control baselines (including 2 adversarial regression tests for a false-positive bug found through manual testing).
> - **Achieved a 78.9% bug detection rate (15/19)** with **0% false positives (0/7)** in baseline static analysis mode, and sub-millisecond average latency per file (no LLM call required in baseline mode). The 4 missed cases are deliberate — genuine logic bugs (inverted comparisons, wrong arithmetic operators, off-by-one loop bounds) with no detectable keyword pattern, included specifically to measure the gap between pattern-matching and real reasoning.
> - **In Gemini-enhanced mode (gemini-flash-latest), detection rose to 94.7% (18/19)** — catching 3 of the 4 pure logic bugs that baseline structurally cannot detect, including a discount-calculation arithmetic error and an inverted boolean validation condition — at the cost of a 14.3% false positive rate (1/7 clean files) and ~30s average latency per file versus baseline's sub-millisecond speed. This is a genuine, measured example of LLM reasoning ability closing a gap that static pattern-matching cannot, with an honest, documented tradeoff (accuracy gain vs. speed/cost).

## 📊 Baseline vs. Gemini — the real, measured comparison

| Mode | Detection Rate | False Positive Rate | Avg Latency |
|---|---|---|---|
| Baseline (static analysis) | 78.9% (15/19) | 0% (0/7) | ~0.4ms/file |
| Gemini (gemini-flash-latest) | 94.7% (18/19) | 14.3% (1/7) | ~30.2s/file |

Gemini caught all 15 pattern-based bugs baseline catches, plus 3 of 4 pure-reasoning logic bugs
(inverted boolean, wrong arithmetic operator, off-by-one loop start) that have no detectable
keyword pattern for static analysis to latch onto. It missed one — a function that returns the
minimum instead of the maximum of two values — and produced one false positive on a clean file,
worth investigating further if this were a production system rather than a portfolio project.

## 🧠 Baseline pattern-matching vs. genuine logic review

It's important to be precise about what this tool actually does, since "code review" can mean very
different things. In **baseline mode**, this is a static-analysis pattern-matcher — it recognizes a
fixed list of known bug signatures (SQL injection via string concatenation, bare `except:`, unsafe
`eval()`, hardcoded secrets, off-by-one against `.length`, etc.). It has no understanding of what your
code is *trying* to do, so genuine logic errors — an inverted comparison, a wrong arithmetic operator,
a loop that silently skips the first element — are invisible to it. The evaluation dataset makes this
explicit: 4 of the 19 seeded bugs are pure logic errors with no keyword pattern, and baseline mode
correctly misses all 4 while still catching all 15 pattern-based bugs (78.9% overall, by design, not
by failure).

**Gemini mode** is where real logic review becomes possible, since an LLM can reason about intent
rather than just match text patterns. Run the evaluation with `--use-gemini` and a real API key to get
a measured number for how well it closes this gap — don't claim "catches logic bugs" on a resume
without having actually run and recorded that number yourself.

## 🐛 Bug #2: Gemini model name deprecation (found while running the real evaluation)

When first running `eval_harness.py --use-gemini`, the reviewer silently returned 0% detection
across all 19 seeded bugs — no errors thrown, just empty results every time. Root cause: the
hardcoded model name (`gemini-2.5-flash` in the modern SDK, `gemini-1.5-flash` in the legacy
fallback) had been deprecated and returned a 404 for new API keys, but the code's own internal
error handling caught the failure and quietly returned an empty issue list instead of surfacing
the error — meaning the evaluation "succeeded" while actually testing nothing.

**Fix:** switched to `gemini-flash-latest`, Google's auto-updating model alias, which always
points to the current generally-available Flash model instead of a specific version string that
will eventually be retired. This is a real lesson about a common failure mode in production LLM
integrations: silent fallback logic can mask a completely broken integration if it isn't paired
with visible logging or a way to distinguish "no issues found" from "the reviewer never actually
ran."

## 🐛 Bug #1: False positive on string literals (found through manual testing)

Manual adversarial testing surfaced a real false-positive: a JavaScript log message like
`console.log("Please avoid using eval() in this codebase")` was being flagged as a
dangerous `eval()` call, even though the word only appeared inside a string literal —
no code was actually being evaluated. The regex-based detectors couldn't distinguish
between real code constructs and string contents mentioning the same keywords.

**Fix:** added a string-literal-stripping pass (`_code_only()` in `baseline_reviewer.py`)
that removes the contents of quoted strings before checking for dangerous code
constructs like `eval()`, off-by-one comparisons, and NaN checks — while leaving the
secret-detection and SQL-injection checks untouched, since those specifically need to
inspect quoted content (that's where the actual secret or injected query lives). Both
the original false-positive case and a second adversarial case (a benign variable named
`password_hint`) are now permanent regression tests in the evaluation harness.

This is worth mentioning in an interview: it demonstrates the difference between a
system that "usually works" and one whose failure modes have actually been probed and
fixed with a regression test to prevent recurrence.
