import os
import json
import urllib.request
import urllib.parse
from typing import Dict, Any, List

def make_request(url: str, method: str = 'GET', headers: Dict[str, str] = None, data: Any = None) -> Any:
    """Helper to perform HTTP requests using standard urllib without external dependencies."""
    if headers is None:
        headers = {}
    
    req_data = None
    if data is not None:
        if isinstance(data, dict) or isinstance(data, list):
            req_data = json.dumps(data).encode('utf-8')
            headers['Content-Type'] = 'application/json'
        elif isinstance(data, str):
            req_data = data.encode('utf-8')
    
    req = urllib.request.Request(url, data=req_data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as response:
            res_data = response.read().decode('utf-8')
            if response.getheader('Content-Type', '').startswith('application/json') or res_data.strip().startswith('{') or res_data.strip().startswith('['):
                return json.loads(res_data)
            return res_data
    except urllib.error.HTTPError as e:
        print(f"HTTP Error: {e.code} - {e.reason}")
        try:
            print("Response body:", e.read().decode('utf-8'))
        except Exception:
            pass
        raise e
    except urllib.error.URLError as e:
        print(f"URL Error: {e.reason}")
        raise e

def main():
    print("Initializing Automated AI Code Review...")
    
    # 1. Read environment config
    github_token = os.environ.get("GITHUB_TOKEN")
    backend_url = os.environ.get("BACKEND_URL")
    gemini_api_key = os.environ.get("GEMINI_API_KEY")
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    repo = os.environ.get("GITHUB_REPOSITORY")
    
    if not github_token:
        print("CRITICAL: GITHUB_TOKEN environment variable is missing!")
        return
    if not backend_url:
        print("CRITICAL: BACKEND_URL environment variable is missing!")
        return
    if not event_path or not os.path.exists(event_path):
        print("CRITICAL: GITHUB_EVENT_PATH is missing or invalid! Are you sure this is a PR event?")
        return
        
    # Standard GitHub API Headers
    github_headers = {
        "Authorization": f"Bearer {github_token}",
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "ai-code-reviewer-action"
    }

    # 2. Parse GITHUB_EVENT_PATH to get Pull Request details
    with open(event_path, "r") as f:
        event_data = json.load(f)
        
    if "pull_request" not in event_data:
        print("This action is configured for pull_request events, but GITHUB_EVENT_PATH does not contain 'pull_request'. Exiting.")
        return
        
    pr_number = event_data["pull_request"]["number"]
    commit_sha = event_data["pull_request"]["head"]["sha"]
    print(f"PR Number: #{pr_number}")
    print(f"Target Repository: {repo}")
    print(f"Head Commit SHA: {commit_sha}")

    # 3. Get the list of files changed in the PR
    files_url = f"https://api.github.com/repos/{repo}/pulls/{pr_number}/files"
    print(f"Fetching changed files from: {files_url}")
    
    try:
        changed_files = make_request(files_url, headers=github_headers)
    except Exception as e:
        print(f"Failed to fetch files list from GitHub: {e}")
        return

    print(f"Found {len(changed_files)} changed files. Starting code reviews...")

    total_issues_found = 0
    all_comments = []

    # 4. Process each changed file
    for file_info in changed_files:
        filename = file_info["filename"]
        status = file_info["status"]
        patch = file_info.get("patch")
        
        # Skip removed files or empty patches
        if status == "removed" or not patch:
            print(f"Skipping {filename} (status: {status})")
            continue
            
        # Detect language
        _, ext = os.path.splitext(filename)
        ext = ext.lower()
        language = None
        if ext in ['.py']:
            language = 'python'
        elif ext in ['.js', '.jsx', '.ts', '.tsx']:
            language = 'javascript'
            
        if not language:
            print(f"Skipping {filename} (unsupported extension: {ext})")
            continue

        print(f"Reviewing {filename} ({language})...")

        # Fetch the complete raw file contents from GitHub
        raw_url = file_info["raw_url"]
        try:
            file_content = make_request(raw_url, headers=github_headers)
        except Exception as e:
            print(f"Failed to fetch raw content for {filename}: {e}")
            continue

        # Call the review backend API
        review_request_payload = {
            "code": file_content,
            "language": language,
            "context": f"PR #{pr_number} in {repo} for file {filename}"
        }
        
        backend_headers = {}
        if gemini_api_key:
            backend_headers["GEMINI_API_KEY"] = gemini_api_key

        try:
            review_api_url = f"{backend_url.rstrip('/')}/review"
            review_results = make_request(review_api_url, method='POST', headers=backend_headers, data=review_request_payload)
        except Exception as e:
            print(f"Failed to call review backend API for {filename}: {e}")
            continue

        issues = review_results.get("issues", [])
        print(f"Backend returned {len(issues)} issues for {filename}")

        # 5. Filter issues so we only comment on lines that exist in the PR patch (diff)
        # We parse the patch to see which line numbers are added/modified
        valid_lines = parse_added_lines_from_patch(patch)
        
        for issue in issues:
            line_no = issue.get("line_number")
            
            # Post comment either as inline comment (if in diff) or build a summary comment
            if line_no in valid_lines:
                severity = issue.get('severity', 'suggestion').upper()
                desc = issue.get('description', '')
                fix = issue.get('suggested_fix', '')
                
                comment_body = f"### 🔍 AI Review Assistant: [{severity}]\n\n{desc}"
                if fix:
                    comment_body += f"\n\n**Suggested Fix:**\n```\n{fix}\n```"
                
                all_comments.append({
                    "body": comment_body,
                    "path": filename,
                    "line": line_no,
                    "side": "RIGHT"  # Comments on the new version of the file
                })
                total_issues_found += 1
            else:
                print(f"  Note: Seeded or found issue on line {line_no} is outside the PR diff. Skipping inline comment.")

    # 6. Post comments back to GitHub PR
    if all_comments:
        print(f"Posting {len(all_comments)} inline review comments to PR #{pr_number}...")
        comments_url = f"https://api.github.com/repos/{repo}/pulls/{pr_number}/reviews"
        
        # We submit them as a single Pull Request Review to avoid spamming multiple single comment API calls
        review_payload = {
            "commit_id": commit_sha,
            "event": "COMMENT",
            "body": f"### 🛡️ Automated Code Review Completed!\n\nAI Code Review Assistant detected **{total_issues_found} potential issues** in the modified lines. Please review the inline comments below.",
            "comments": all_comments
        }
        
        try:
            make_request(comments_url, method='POST', headers=github_headers, data=review_payload)
            print("Successfully submitted PR review comments!")
        except Exception as e:
            print(f"Failed to submit PR review: {e}")
            # Try fallback: post a single general PR issue comment summing up findings
            fallback_url = f"https://api.github.com/repos/{repo}/issues/{pr_number}/comments"
            summary_body = f"### 🛡️ Automated Code Review Completed!\n\nAI Code Review Assistant completed checks, but encountered an error posting inline comments. It detected **{total_issues_found} issues** across changed files."
            try:
                make_request(fallback_url, method='POST', headers=github_headers, data={"body": summary_body})
                print("Fallback summary comment posted successfully.")
            except Exception as e2:
                print(f"Even fallback PR comment failed: {e2}")
    else:
        # Post a positive confirmation comment if no issues are found
        print("No issues detected in any of the modified PR lines!")
        no_issue_url = f"https://api.github.com/repos/{repo}/issues/{pr_number}/comments"
        no_issue_body = "### 🛡️ AI Code Review: LGTM! ✨\n\nAI Code Review Assistant completed checks. **No issues detected** on any of your modified lines. High-quality code!"
        try:
            make_request(no_issue_url, method='POST', headers=github_headers, data={"body": no_issue_body})
            print("Positive PR status comment posted.")
        except Exception as e:
            print(f"Failed to post positive PR status: {e}")

def parse_added_lines_from_patch(patch: str) -> List[int]:
    """
    Parses a GitHub unified diff patch to find which line numbers are newly added or modified.
    Returns a list of 1-indexed line numbers in the new file.
    """
    added_lines = []
    current_line_new = 0
    
    for line in patch.split('\n'):
        if line.startswith('@@'):
            # Parse the hunk header, e.g., @@ -1,4 +1,7 @@
            # We want the "+1,7" part which indicates the starting line and length in the new file
            parts = line.split(' ')
            new_file_part = parts[2] # "+1,7"
            if ',' in new_file_part:
                start_str, _ = new_file_part[1:].split(',')
            else:
                start_str = new_file_part[1:]
            current_line_new = int(start_str) - 1
        elif line.startswith('+') and not line.startswith('+++'):
            current_line_new += 1
            added_lines.append(current_line_new)
        elif line.startswith('-') and not line.startswith('---'):
            # Deletion, line number in new file doesn't advance
            pass
        else:
            # Unchanged context line, both old and new advance
            current_line_new += 1
            
    return added_lines

if __name__ == "__main__":
    main()
