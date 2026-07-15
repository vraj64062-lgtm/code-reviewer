import os
import logging
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from .schemas import ReviewRequest, ReviewResponse
from .baseline_reviewer import run_baseline_review
from .gemini_client import generate_gemini_review

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("code_reviewer_api")

app = FastAPI(
    title="AI Code Review Assistant API",
    description="Backend API for reviewing code files and diffs using Gemini or baseline static rules.",
    version="1.0.0"
)

# Enable CORS for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # For demo/Vercel/local flexibility
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
def health_check():
    """Health check endpoint for deployment validation."""
    return {
        "status": "ok",
        "api_key_configured": "GEMINI_API_KEY" in os.environ,
        "mode": "hybrid_reviewer"
    }

@app.post("/review", response_model=ReviewResponse)
async def review_code(request: ReviewRequest):
    """
    Review code input for bugs, security vulnerabilities, and style issues.
    Gracefully falls back to baseline rule-based reviewer if Gemini fails or is unconfigured.
    """
    code = request.code
    language = request.language
    context = request.context
    
    logger.info(f"Received review request for language: {language}")
    
    # 1. Try Gemini review if API key is present
    api_key = os.environ.get("GEMINI_API_KEY")
    if api_key and api_key != "MY_GEMINI_API_KEY":
        try:
            logger.info("Attempting Gemini API code review...")
            response = generate_gemini_review(code, language, context)
            logger.info(f"Gemini API review successful. Found {len(response.issues)} issues.")
            return response
        except Exception as e:
            logger.error(f"Gemini code review failed, falling back to static baseline: {e}")
    else:
        logger.info("GEMINI_API_KEY is not set. Using static baseline reviewer.")

    # 2. Fallback / Baseline Mode
    try:
        logger.info("Running baseline static analysis...")
        issues = run_baseline_review(code, language)
        logger.info(f"Baseline static analysis complete. Found {len(issues)} issues.")
        return ReviewResponse(issues=issues)
    except Exception as e:
        logger.critical(f"Baseline reviewer also failed! Exception: {e}")
        # Even if baseline fails, return an empty issue set instead of 500ing to preserve absolute reliability
        return ReviewResponse(issues=[])
