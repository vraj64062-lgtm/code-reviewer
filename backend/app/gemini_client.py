import os
import json
import logging
from typing import List
from .schemas import Issue, ReviewResponse

logger = logging.getLogger(__name__)

# We'll support both google-genai (the modern SDK) and google-generativeai (the older legacy SDK)
# as a robust dual-compatibility feature!

_has_google_genai = False
_has_google_generativeai = False

try:
    from google import genai
    from google.genai import types
    _has_google_genai = True
except ImportError:
    try:
        import google.generativeai as genai_legacy
        _has_google_generativeai = True
    except ImportError:
        pass

def generate_gemini_review(code: str, language: str, context: str = None) -> ReviewResponse:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable is not set")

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

Code Language: {language}
Additional Context: {context or 'None provided'}

Source Code to Review:
```
{code}
```

Response JSON (do not include any conversational text or markdown blocks outside of the JSON payload):"""

    # We will try modern google-genai first
    if _has_google_genai:
        try:
            logger.info("Using google-genai SDK for code review")
            # Set up client. Modern Client expects named api_key.
            client = genai.Client(api_key=api_key)
            response = client.models.generate_content(
                model='gemini-flash-latest', # auto-updating alias avoids hardcoding a model version that gets deprecated
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.1
                )
            )
            return parse_gemini_response(response.text)
        except Exception as e:
            logger.warning(f"Failed using google-genai client, trying legacy SDK if available. Error: {e}")

    # Fallback to google-generativeai legacy SDK
    if _has_google_generativeai:
        try:
            logger.info("Using google-generativeai legacy SDK for code review")
            genai_legacy.configure(api_key=api_key)
            model = genai_legacy.GenerativeModel(
                model_name='gemini-flash-latest',
                generation_config={"response_mime_type": "application/json", "temperature": 0.1}
            )
            response = model.generate_content(prompt)
            return parse_gemini_response(response.text)
        except Exception as e:
            logger.error(f"Failed using google-generativeai client. Error: {e}")
            raise e

    # If neither is imported, or both failed, raise error
    if not _has_google_genai and not _has_google_generativeai:
        raise ImportError("Neither google-genai nor google-generativeai package is installed.")
    else:
        raise RuntimeError("Failed to generate code review using Gemini API.")

def parse_gemini_response(text: str) -> ReviewResponse:
    if not text:
        return ReviewResponse(issues=[])

    clean_text = text.strip()
    # Strip markdown code blocks if any are present
    if clean_text.startswith("```"):
        # find index of first newline
        first_newline = clean_text.find('\n')
        if first_newline != -1:
            clean_text = clean_text[first_newline:].strip()
        if clean_text.endswith("```"):
            clean_text = clean_text[:-3].strip()
        # in case of ```json prefix
        if clean_text.startswith("json"):
            clean_text = clean_text[4:].strip()

    try:
        data = json.loads(clean_text)
        # Validate schema structure
        issues_list = []
        raw_issues = data.get("issues", [])
        for item in raw_issues:
            # Clean severity
            sev = item.get("severity", "suggestion").lower().strip()
            if sev not in ["bug", "security", "style", "suggestion"]:
                sev = "suggestion"

            issues_list.append(Issue(
                line_number=int(item.get("line_number", 1)),
                severity=sev,
                description=str(item.get("description", "Potential issue detected.")),
                suggested_fix=str(item.get("suggested_fix", ""))
            ))
        return ReviewResponse(issues=issues_list)
    except Exception as e:
        logger.error(f"Failed to parse Gemini JSON output: {e}. Raw content: {text}")
        raise ValueError(f"Gemini API returned an invalid JSON response structure: {e}")
