"""
Diagnostic script - prints Gemini's RAW response with no parsing applied,
so we can see exactly what format it's actually returning.

Usage (from the evaluation/ folder, with GEMINI_API_KEY already set):
    python debug_gemini.py
"""

import os

api_key = os.environ.get("GEMINI_API_KEY")
if not api_key:
    print("ERROR: GEMINI_API_KEY is not set in this session.")
    exit(1)

test_code = '''def process_data(data):
    try:
        return float(data) * 2.0
    except:
        return 0.0'''

prompt = f"""You are an elite automated Code Review Assistant. Your task is to perform a rigorous code review of the provided code snippet.
Analyze it for:
1. Bugs & Logic Errors: Off-by-one errors, infinite loops, variable shadowing, incorrect API usage, null pointers, race conditions.
2. Security Vulnerabilities: SQL injection, hardcoded credentials/secrets, path traversal, shell injections, unsafe functions, missing authentication.
3. Code Style & Best Practices: Unused imports, bad naming conventions, over-complicated code, mutable default parameters in Python, lack of context managers.
4. Actionable Suggestions: Performance bottlenecks, refactoring suggestions, better exception handling.

CRITICAL INSTRUCTIONS:
- You must ONLY flag genuine, high-fidelity issues. DO NOT invent problems or flag benign constructs. False positives destroy trust.
- Be precise with the line numbers. Line numbers are 1-indexed.
- Return the output in STRICT JSON matching this schema:
{{
  "issues": [
    {{
      "line_number": <int>,
      "severity": "<'bug' | 'security' | 'style' | 'suggestion'>",
      "description": "<string - concise, clear description of the issue>",
      "suggested_fix": "<string - concrete code replacement or detailed refactor>"
    }}
  ]
}}

Code Language: python
Additional Context: None provided

Source Code to Review:
```
{test_code}
```

Response JSON (do not include any conversational text or markdown blocks outside of the JSON payload):"""

print("=" * 70)
print("Trying modern google-genai SDK...")
print("=" * 70)
try:
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model='gemini-flash-latest',
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.1
        )
    )
    print("RAW RESPONSE TEXT:")
    print(repr(response.text))
    print()
    print("Full response object (first 2000 chars):")
    print(str(response)[:2000])
except Exception as e:
    print(f"google-genai SDK FAILED with: {type(e).__name__}: {e}")

print()
print("=" * 70)
print("Trying legacy google-generativeai SDK...")
print("=" * 70)
try:
    import google.generativeai as genai_legacy
    genai_legacy.configure(api_key=api_key)
    model = genai_legacy.GenerativeModel(
        model_name='gemini-flash-latest',
        generation_config={"response_mime_type": "application/json", "temperature": 0.1}
    )
    response = model.generate_content(prompt)
    print("RAW RESPONSE TEXT:")
    print(repr(response.text))
except Exception as e:
    print(f"google-generativeai legacy SDK FAILED with: {type(e).__name__}: {e}")
