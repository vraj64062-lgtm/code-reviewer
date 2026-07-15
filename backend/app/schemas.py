from pydantic import BaseModel, Field
from typing import List, Optional

class ReviewRequest(BaseModel):
    code: str = Field(..., description="The source code to be reviewed")
    language: str = Field(..., description="The programming language of the code, e.g., 'python', 'javascript'")
    context: Optional[str] = Field(None, description="Optional extra context (e.g. PR title, commit message)")

class Issue(BaseModel):
    line_number: int = Field(..., description="The line number where the issue is detected (1-indexed)")
    severity: str = Field(..., description="Severity of the issue: 'bug', 'security', 'style', or 'suggestion'")
    description: str = Field(..., description="Clear explanation of the problem")
    suggested_fix: str = Field(..., description="Code suggestion or actionable fix for the issue")

class ReviewResponse(BaseModel):
    issues: List[Issue] = Field(default_factory=list, description="List of issues detected in the code")
