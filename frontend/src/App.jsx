import { useState } from 'react'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const SAMPLE_SNIPPETS = [
  {
    id: 'py-sql-injection',
    label: 'Python: SQL Injection',
    language: 'python',
    code: `def get_user(cursor, user_id):
    query = "SELECT * FROM users WHERE id = " + user_id
    cursor.execute(query)
    return cursor.fetchone()`,
  },
  {
    id: 'py-bare-except',
    label: 'Python: Bare Except',
    language: 'python',
    code: `def load_config(path):
    try:
        with open(path) as f:
            return f.read()
    except:
        return None`,
  },
  {
    id: 'js-eval',
    label: 'JavaScript: Unsafe eval()',
    language: 'javascript',
    code: `function runUserInput(input) {
  const result = eval(input);
  return result;
}`,
  },
  {
    id: 'js-off-by-one',
    label: 'JavaScript: Off-by-one',
    language: 'javascript',
    code: `function printAll(arr) {
  for (let i = 0; i <= arr.length; i++) {
    console.log(arr[i]);
  }
}`,
  },
]

const SEVERITY_STYLES = {
  bug: { bg: '#7f1d1d', color: '#fca5a5', label: 'Bug' },
  security: { bg: '#713f12', color: '#fde68a', label: 'Security' },
  style: { bg: '#1e3a5f', color: '#93c5fd', label: 'Style' },
  suggestion: { bg: '#27272a', color: '#a1a1aa', label: 'Suggestion' },
}

export default function App() {
  const [code, setCode] = useState(SAMPLE_SNIPPETS[0].code)
  const [language, setLanguage] = useState(SAMPLE_SNIPPETS[0].language)
  const [issues, setIssues] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  function loadSample(sample) {
    setCode(sample.code)
    setLanguage(sample.language)
    setIssues(null)
    setError(null)
  }

  async function handleReview() {
    setLoading(true)
    setError(null)
    setIssues(null)
    try {
      const res = await fetch(`${API_URL}/review`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code, language }),
      })
      if (!res.ok) throw new Error((await res.json()).detail || 'Request failed')
      const data = await res.json()
      setIssues(data.issues)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="app">
      <header>
        <h1>AI Code Review Assistant</h1>
        <p>Automated bug, security, and style review powered by Gemini + static analysis</p>
      </header>

      <main>
        <div className="samples">
          <span className="samples-label">Try an example:</span>
          {SAMPLE_SNIPPETS.map((s) => (
            <button key={s.id} className="sample-btn" onClick={() => loadSample(s)}>
              {s.label}
            </button>
          ))}
        </div>

        <div className="editor-row">
          <select value={language} onChange={(e) => setLanguage(e.target.value)} className="lang-select">
            <option value="python">Python</option>
            <option value="javascript">JavaScript</option>
            <option value="typescript">TypeScript</option>
          </select>
        </div>

        <textarea
          className="code-editor"
          value={code}
          onChange={(e) => setCode(e.target.value)}
          rows={14}
          spellCheck={false}
        />

        <button className="review-btn" onClick={handleReview} disabled={loading || !code.trim()}>
          {loading ? 'Reviewing...' : 'Review Code'}
        </button>

        {error && <div className="error">{error}</div>}

        {issues && (
          <div className="results">
            {issues.length === 0 ? (
              <div className="no-issues">✓ No issues found</div>
            ) : (
              <>
                <div className="results-count">
                  {issues.length} issue{issues.length !== 1 ? 's' : ''} found
                </div>
                {issues.map((issue, i) => {
                  const style = SEVERITY_STYLES[issue.severity] || SEVERITY_STYLES.suggestion
                  return (
                    <div key={i} className="issue-card">
                      <div className="issue-header">
                        <span
                          className="severity-badge"
                          style={{ background: style.bg, color: style.color }}
                        >
                          {style.label}
                        </span>
                        <span className="line-number">Line {issue.line_number}</span>
                      </div>
                      <p className="issue-description">{issue.description}</p>
                      <div className="issue-fix">
                        <span className="fix-label">Suggested fix:</span>
                        <p>{issue.suggested_fix}</p>
                      </div>
                    </div>
                  )
                })}
              </>
            )}
          </div>
        )}
      </main>
    </div>
  )
}
