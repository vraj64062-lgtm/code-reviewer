import ast
import re
from typing import List
from .schemas import Issue

def analyze_python_ast(code: str) -> List[Issue]:
    issues = []
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        # If there's a syntax error, we don't crash, we return a syntax issue
        issues.append(Issue(
            line_number=e.lineno or 1,
            severity="bug",
            description=f"Syntax Error in Python code: {e.msg}",
            suggested_fix="Fix the Python syntax error."
        ))
        return issues

    # AST checks
    for node in ast.walk(tree):
        # 1. Bare Except
        if isinstance(node, ast.Try):
            for handler in node.handlers:
                if handler.type is None:
                    issues.append(Issue(
                        line_number=handler.lineno,
                        severity="security",
                        description="Bare 'except:' handler caught. This catches all exceptions including SystemExit and KeyboardInterrupt, hiding bugs.",
                        suggested_fix="Catch specific exceptions like 'except Exception:' or 'except ValueError:' instead."
                    ))

        # 2. Mutable default arguments
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for default in node.args.defaults:
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    issues.append(Issue(
                        line_number=node.lineno,
                        severity="bug",
                        description="Mutable default argument detected. Default arguments are evaluated once at function definition time, sharing state across calls.",
                        suggested_fix="Use 'None' as the default value and initialize the mutable object inside the function body (e.g., if arg is None: arg = [])."
                    ))

        # 3. Use of eval() or input() in eval
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == 'eval':
                issues.append(Issue(
                    line_number=node.lineno,
                    severity="security",
                    description="Use of 'eval()' is extremely dangerous as it can execute arbitrary code.",
                    suggested_fix="Use safer alternatives like 'ast.literal_eval()' or standard parsing libraries."
                ))

        # 4. Assert statements used for logic/security checks
        if isinstance(node, ast.Assert):
            issues.append(Issue(
                line_number=node.lineno,
                severity="security",
                description="Use of 'assert' statement for verification/security checks. Assertions can be globally disabled with the -O switch in production.",
                suggested_fix="Use standard 'if' conditions and raise appropriate exceptions (e.g. raise PermissionError) for access control."
            ))

    return issues

def analyze_regex(code: str, language: str) -> List[Issue]:
    issues = []
    lines = code.split('\n')
    
    # Pre-compile some common patterns
    secret_pattern = re.compile(
        r'(api_key|apikey|secret|token|password|auth_token|client_secret)\s*=\s*[\'"][a-zA-Z0-9_\-\.]{8,}[\'"]', 
        re.IGNORECASE
    )
    sql_injection_python = re.compile(
        r'f["\']SELECT.*WHERE.*\{|["\']SELECT.*WHERE.*["\']\s*\+|\bexecute\(\s*f["\']|\bexecute\(\s*["\'].*%|SELECT\s+.*\s+FROM\s+.*\s+WHERE\s+.*\s+%\s+\w+|SELECT\s+.*\s+FROM\s+.*\s+WHERE\s+.*\bformat\b', 
        re.IGNORECASE
    )
    sql_injection_js = re.compile(
        r'query\(\s*`SELECT.*WHERE.*\$\{.*`|execute\(\s*`SELECT.*WHERE.*\$\{.*`', 
        re.IGNORECASE
    )
    js_eval_pattern = re.compile(r'\beval\s*\(')
    js_off_by_one = re.compile(r'<=\s*\w+\.length')
    nan_comparison = re.compile(r'===\s*NaN|==\s*NaN')
    unhandled_division_by_zero = re.compile(r'/\s*0\b')
    with_context_manager = re.compile(r'open\s*\(')
    unused_import_py = re.compile(r'import\s+(\w+)')

    # Matches quoted string literals ("...", '...', `...`) so we can strip their
    # contents before checking for real code constructs like eval(). Without this,
    # a log message such as console.log("avoid using eval() here") gets flagged as
    # a genuine dangerous eval() call, which is a false positive — the word "eval("
    # is inside a string being talked ABOUT, not code being executed.
    _string_literal = re.compile(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|`(?:[^`\\]|\\.)*`')

    def _code_only(line: str) -> str:
        """Strip string-literal contents, keeping structure so line numbers/positions
        still make sense, but removing text that's just a string value rather than code."""
        return _string_literal.sub('""', line)

    for i, line in enumerate(lines, 1):
        code_only_line = _code_only(line)

        # A. Secrets check (both languages)

        if secret_pattern.search(line):
            issues.append(Issue(
                line_number=i,
                severity="security",
                description="Potential hardcoded secret or credential exposed in source code.",
                suggested_fix="Remove secrets from code. Use environment variables (e.g., os.environ or dotenv) or a dedicated secret manager."
            ))

        # B. SQL Injection checks
        if language.lower() == 'python':
            if sql_injection_python.search(line) or (i < len(lines) and 'execute' in lines[i].lower() and 'select' in line.lower() and 'where' in line.lower() and ('f"' in line or 'f\'' in line or '+' in line or '.format' in line or ('%' in line and '%s' not in line))):
                issues.append(Issue(
                    line_number=i,
                    severity="security",
                    description="Potential SQL Injection vulnerability: string formatting/concatenation detected in database query execution.",
                    suggested_fix="Use parameterized queries (e.g., execute('SELECT * FROM users WHERE id = %s', (user_id,))) to prevent injection."
                ))
        elif language.lower() in ('javascript', 'typescript') and sql_injection_js.search(line):
            issues.append(Issue(
                line_number=i,
                severity="security",
                description="Potential SQL Injection vulnerability: string interpolation detected inside SQL query string.",
                suggested_fix="Use parameterized statements, parameterized template strings, or query builders instead of direct template literal injection."
            ))

        # C. JavaScript specific checks
        if language.lower() in ('javascript', 'typescript'):
            if js_eval_pattern.search(code_only_line):
                issues.append(Issue(
                    line_number=i,
                    severity="security",
                    description="Use of 'eval()' in JavaScript is dangerous and bad practice. It leads to severe security risks and poor execution performance.",
                    suggested_fix="Refactor code to use standard JSON.parse() or bracket notations instead of eval()."
                ))
            if js_off_by_one.search(code_only_line):
                issues.append(Issue(
                    line_number=i,
                    severity="bug",
                    description="Potential off-by-one error: using '<=' comparison against array length. Array indices are 0-indexed, so arr[arr.length] is undefined.",
                    suggested_fix="Change '<=' to '<' in loop condition (e.g. i < arr.length)."
                ))
            if nan_comparison.search(code_only_line):
                issues.append(Issue(
                    line_number=i,
                    severity="bug",
                    description="Incorrect NaN comparison. NaN is never equal to NaN. Comparing x === NaN will always return false.",
                    suggested_fix="Use Number.isNaN(x) or isNaN(x) instead of strict equality."
                ))
            
            # JavaScript empty catch block scanning
            if 'catch' in line and '{' in line:
                # Look ahead for empty block or just comments
                block_content = []
                j = i
                while j < len(lines):
                    block_content.append(lines[j])
                    if '}' in lines[j]:
                        break
                    j += 1
                full_block = '\n'.join(block_content)
                # Strip comments and check if empty
                clean_block = re.sub(r'//.*|/\*[\s\S]*?\*/', '', full_block)
                clean_block = re.sub(r'\s|catch\s*\(.*?\)\s*\{|\}', '', clean_block)
                if not clean_block:
                    issues.append(Issue(
                        line_number=i + 1,  # Point roughly inside the block
                        severity="style",
                        description="Empty catch block. Swallowing errors without logging makes debugging extremely difficult.",
                        suggested_fix="Log the caught error or handle it gracefully inside the catch block."
                    ))

        # D. Python specific checks
        if language.lower() == 'python':
            # Empty except pass scanner (multiline support)
            if 'except' in line and ':' in line:
                # Look if next line contains "pass"
                if i < len(lines) and 'pass' in lines[i].strip():
                    issues.append(Issue(
                        line_number=i + 1,
                        severity="style",
                        description="Empty except block catching error with 'pass'. Swallowing exceptions makes bugs hard to diagnose.",
                        suggested_fix="Log the exception using logging module or handle the error properly."
                    ))
            
            if with_context_manager.search(line) and 'with' not in line and 'self' not in line:
                issues.append(Issue(
                    line_number=i,
                    severity="style",
                    description="Opening file without using a 'with' context manager. File descriptors may leak if exceptions are raised.",
                    suggested_fix="Wrap the open() call inside a 'with' statement: 'with open(...) as f:'."
                ))

        # E. General Division by zero
        if unhandled_division_by_zero.search(line):
            issues.append(Issue(
                line_number=i,
                severity="bug",
                description="Hardcoded division by zero detected, which causes a runtime error.",
                suggested_fix="Check your denominator value and ensure it is non-zero before division."
            ))

    # Python unused imports check
    if language.lower() == 'python':
        all_code = code
        for i, line in enumerate(lines, 1):
            match = unused_import_py.match(line.strip())
            if match:
                imported_name = match.group(1)
                # Check if this name is mentioned elsewhere in the code
                occurrences = re.findall(rf'\b{imported_name}\b', all_code)
                # If imported name only occurs once (the import statement itself), it's unused
                if len(occurrences) <= 1:
                    issues.append(Issue(
                        line_number=i,
                        severity="style",
                        description=f"Unused import '{imported_name}' detected. This pollutes the module namespace.",
                        suggested_fix=f"Remove the unused import '{imported_name}'."
                    ))

    return issues

def run_baseline_review(code: str, language: str) -> List[Issue]:
    issues = []
    
    # 1. Run Python AST analysis if the language is Python
    if language.lower() == 'python':
        issues.extend(analyze_python_ast(code))
        
    # 2. Run general regex matching
    issues.extend(analyze_regex(code, language))
    
    # Remove duplicate findings on the same line and description
    unique_issues = []
    seen = set()
    for issue in issues:
        key = (issue.line_number, issue.description)
        if key not in seen:
            seen.add(key)
            unique_issues.append(issue)
            
    # Sort issues by line number
    unique_issues.sort(key=lambda x: x.line_number)
    return unique_issues
