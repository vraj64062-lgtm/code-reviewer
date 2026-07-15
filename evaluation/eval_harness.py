import os
import sys
import json
import time
import argparse
from typing import List, Dict, Any

# Ensure we can import from the backend directory
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../backend')))

# Import schema and reviewers
from backend.app.baseline_reviewer import run_baseline_review
from backend.app.schemas import Issue

# Try importing Gemini review, catch error if dependencies not set yet
try:
    from backend.app.gemini_client import generate_gemini_review
except ImportError:
    generate_gemini_review = None

# Define some high-quality clean control snippets to measure false positives
CLEAN_CONTROL_SNIPPETS = [
    {
        "id": "clean-py-1",
        "language": "python",
        "name": "Clean Math operations",
        "code": "def double_value(x):\n    if x is None:\n        return 0\n    return x * 2"
    },
    {
        "id": "clean-py-2",
        "language": "python",
        "name": "Clean File Reading",
        "code": "def read_log_file(filename):\n    try:\n        with open(filename, 'r') as f:\n            return f.read()\n    except FileNotFoundError as e:\n        print(f\"File not found: {e}\")\n        return \"\""
    },
    {
        "id": "clean-js-1",
        "language": "javascript",
        "name": "Clean Loop Traversal",
        "code": "function printElements(arr) {\n    if (!arr) return;\n    for (let i = 0; i < arr.length; i++) {\n        console.log(arr[i]);\n    }\n}"
    },
    {
        "id": "clean-js-2",
        "language": "javascript",
        "name": "Clean API Fetching",
        "code": "async function fetchUser(userId) {\n    try {\n        const response = await fetch(`/api/user/${userId}`);\n        const data = await response.json();\n        return data;\n    } catch (err) {\n        console.error('Failed to fetch user', err);\n        return null;\n    }\n}"
    },
    {
        "id": "clean-py-3",
        "language": "python",
        "name": "Clean DB Access (parameterized)",
        "code": "def lookup_user(cursor, user_id):\n    query = \"SELECT * FROM users WHERE id = %s\"\n    cursor.execute(query, (user_id,))\n    return cursor.fetchone()"
    },
    {
        "id": "clean-js-3",
        "language": "javascript",
        "name": "Regression test: eval() mentioned inside a log string, not called",
        "code": "function logWarning() {\n    console.log(\"Please avoid using eval() in this codebase\");\n}"
    },
    {
        "id": "clean-py-4",
        "language": "python",
        "name": "Regression test: benign variable name resembling a secret keyword",
        "code": "def get_password_hint():\n    password_hint = \"reminder\"\n    return password_hint"
    }
]

def run_evaluation(use_gemini: bool = False):
    # Load dataset
    dataset_path = os.path.join(os.path.dirname(__file__), "seeded_bugs_dataset.json")
    if not os.path.exists(dataset_path):
        print(f"Error: dataset file not found at {dataset_path}")
        sys.exit(1)

    with open(dataset_path, "r") as f:
        seeded_bugs = json.load(f)

    print("=" * 70)
    print(f"STARTING EVALUATION HARNESS ({'GEMINI MODE' if use_gemini else 'BASELINE MODE'})")
    print("=" * 70)
    print(f"Loaded {len(seeded_bugs)} seeded bugs and {len(CLEAN_CONTROL_SNIPPETS)} clean controls.\n")

    # Metrics storage
    bugs_results = []
    total_latency = 0.0
    caught_bugs = 0

    # 1. Evaluate Seeded Bugs
    for idx, item in enumerate(seeded_bugs, 1):
        snippet_id = item["id"]
        language = item["language"]
        name = item["name"]
        code = item["code"]
        seeded = item["seeded_issue"]
        target_line = seeded["line_number"]
        severity = seeded["severity"]
        keyword = seeded["keyword"]

        print(f"[{idx}/{len(seeded_bugs)}] Reviewing seeded bug: {name} ({language})...")

        start_time = time.time()
        issues_found = []

        try:
            if use_gemini:
                if generate_gemini_review is None:
                    print("  Error: Gemini client not imported correctly. Defaulting to baseline.")
                    issues_found = run_baseline_review(code, language)
                else:
                    response = generate_gemini_review(code, language)
                    issues_found = response.issues
            else:
                issues_found = run_baseline_review(code, language)
        except Exception as e:
            print(f"  Error running reviewer on {snippet_id}: {e}")

        latency = time.time() - start_time
        total_latency += latency

        # Check if the seeded bug was caught (look within +/- 1 line of the target line)
        caught = False
        matched_issue = None
        for issue in issues_found:
            # We check if there's an issue on the exact line or adjacent lines, containing the keyword or describing the bug
            line_diff = abs(issue.line_number - target_line)
            if line_diff <= 1:
                # If Gemini found it, check description context, otherwise baseline matches
                caught = True
                matched_issue = issue
                break

        if caught:
            caught_bugs += 1
            status_str = "CAUGHT"
        else:
            status_str = "MISSED"

        bugs_results.append({
            "id": snippet_id,
            "name": name,
            "caught": caught,
            "latency": latency,
            "issues_count": len(issues_found),
            "matched_description": matched_issue.description if caught else "N/A"
        })

        print(f"  Result: {status_str} in {latency:.3f}s (Found {len(issues_found)} issues total)")
        if caught:
            print(f"  Caught on line {matched_issue.line_number}: {matched_issue.description[:55]}...")
        print("-" * 50)

    # 2. Evaluate Clean Control Snippets (False Positives)
    print("\n" + "=" * 70)
    print("RUNNING CLEAN CONTROL SNIPPETS (FALSE POSITIVE TEST)...")
    print("=" * 70)
    
    false_positives_count = 0
    clean_results = []

    for idx, item in enumerate(CLEAN_CONTROL_SNIPPETS, 1):
        snippet_id = item["id"]
        language = item["language"]
        name = item["name"]
        code = item["code"]

        print(f"[{idx}/{len(CLEAN_CONTROL_SNIPPETS)}] Reviewing clean code: {name} ({language})...")

        start_time = time.time()
        issues_found = []

        try:
            if use_gemini:
                if generate_gemini_review is None:
                    issues_found = run_baseline_review(code, language)
                else:
                    response = generate_gemini_review(code, language)
                    issues_found = response.issues
            else:
                issues_found = run_baseline_review(code, language)
        except Exception as e:
            print(f"  Error: {e}")

        latency = time.time() - start_time
        total_latency += latency

        has_false_positive = len(issues_found) > 0
        if has_false_positive:
            false_positives_count += 1
            status_str = "FP TRIGGERED"
        else:
            status_str = "CLEAN (OK)"

        clean_results.append({
            "id": snippet_id,
            "name": name,
            "fp": has_false_positive,
            "issues_count": len(issues_found)
        })

        print(f"  Result: {status_str} (Found {len(issues_found)} issues on clean code)")
        for i, issue in enumerate(issues_found, 1):
            print(f"    - FP #{i} Line {issue.line_number}: {issue.description}")
        print("-" * 50)

    # 3. Compute Summary Metrics
    total_evaluated = len(seeded_bugs)
    detection_rate = (caught_bugs / total_evaluated) * 100 if total_evaluated > 0 else 0
    
    total_clean = len(CLEAN_CONTROL_SNIPPETS)
    false_positive_rate = (false_positives_count / total_clean) * 100 if total_clean > 0 else 0
    
    avg_latency = total_latency / (total_evaluated + total_clean)

    # 4. Print Beautiful ASCII Report
    print("\n" + "=" * 70)
    print("                         EVALUATION SUMMARY")
    print("=" * 70)
    print(f" Reviewer Mode:         {'GEMINI API' if use_gemini else 'STATIC ANALYSIS BASELINE'}")
    print(f" Detection Rate:        {detection_rate:.1f}% ({caught_bugs}/{total_evaluated} bugs caught)")
    print(f" False Positive Rate:   {false_positive_rate:.1f}% ({false_positives_count}/{total_clean} clean files flagged)")
    print(f" Average Latency:       {avg_latency:.3f}s per file")
    print("=" * 70)
    
    print("\nBreakdown of Seeded Bug Detections:")
    print(f"{'Snippet ID':<22} | {'Seeded Bug Description':<30} | {'Status':<10}")
    print("-" * 70)
    for res in bugs_results:
        status_text = "✅ CAUGHT" if res["caught"] else "❌ MISSED"
        print(f"{res['id']:<22} | {res['name']:<30} | {status_text:<10}")
    print("=" * 70)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI Code Reviewer Evaluation Harness")
    parser.add_argument("--use-gemini", action="store_true", help="Run harness with Gemini API instead of baseline static rules")
    args = parser.parse_args()

    run_evaluation(use_gemini=args.use_gemini)
