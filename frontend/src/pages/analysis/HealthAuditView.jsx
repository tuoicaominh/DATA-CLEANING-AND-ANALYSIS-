const SEVERITY_LABEL = {
  high: 'Nghiêm trọng',
  medium: 'Cảnh báo',
  low: 'Lưu ý',
}

const APPLICABLE_RULES = new Set([
  'handle_outliers',
  'missing_values',
  'standardize_text',
  'normalize_format',
  'remove_duplicates',
])

export default function HealthAuditView({ audit, applyingRule, onApplyRule }) {
  if (!audit) return null

  return (
    <div className="ai-audit-box">
      <div className="ai-audit-score-row">
        <div className="ai-audit-score-badge">
          <span className="ai-audit-score-value">{audit.health_score}</span>
          <span className="ai-audit-score-max">/100</span>
        </div>
        <div className="ai-audit-summary">
          <div className="ai-audit-grade">
            Xếp loại dữ liệu: <strong>{audit.health_grade}</strong>
          </div>
          <p>{String(audit.summary || '').replace(/\*\*/g, '')}</p>
        </div>
      </div>

      {audit.findings?.length > 0 && (
        <div className="ai-audit-section">
          <h3>Điểm bất ổn & Biến động phát hiện ({audit.findings.length})</h3>
          <div className="ai-audit-grid">
            {audit.findings.map((item, idx) => (
              <article key={idx} className={`ai-finding-card ai-severity-${item.severity}`}>
                <div className="ai-finding-top">
                  <span className="ai-finding-badge">{SEVERITY_LABEL[item.severity] || item.severity}</span>
                  {item.metric && <span className="ai-finding-metric">{item.metric}</span>}
                </div>
                <h4>{item.title}</h4>
                <p>{item.detail}</p>
              </article>
            ))}
          </div>
        </div>
      )}

      {audit.recommendations?.length > 0 && (
        <div className="ai-audit-section">
          <h3>Biện pháp cải thiện đề xuất</h3>
          <ul className="ai-rec-list">
            {audit.recommendations.map((rec, idx) => (
              <li key={idx}>
                <strong>{rec.title}:</strong> {rec.action_detail}
                {rec.suggested_rule && <code className="ai-rule-tag">{rec.suggested_rule}</code>}
                {rec.suggested_rule && APPLICABLE_RULES.has(rec.suggested_rule) && onApplyRule && (
                  <button
                    type="button"
                    className="ai-quick-btn"
                    style={{ marginLeft: '0.5rem', padding: '0.2rem 0.6rem', fontSize: '0.78rem' }}
                    disabled={Boolean(applyingRule)}
                    onClick={() => onApplyRule(rec.suggested_rule)}
                  >
                    {applyingRule === rec.suggested_rule ? 'Đang áp dụng…' : 'Áp dụng ngay'}
                  </button>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
