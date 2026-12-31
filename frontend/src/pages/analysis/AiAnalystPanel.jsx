import { useState } from 'react'
import {
  analyzeQualityWithAI,
  analyzeStatisticsWithAI,
  chatWithAnalyst,
  runHealthAuditWithAI,
} from '../../api/agent.js'
import './ai-analyst.css'

const SEVERITY_LABEL = {
  high: 'Nghiêm trọng',
  medium: 'Cảnh báo',
  low: 'Lưu ý',
}

export default function AiAnalystPanel({ jobId, fileName }) {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [auditLoading, setAuditLoading] = useState(false)
  const [audit, setAudit] = useState(null)
  const [error, setError] = useState('')

  async function handleRunHealthAudit() {
    if (auditLoading) return
    setError('')
    setAuditLoading(true)
    try {
      const result = await runHealthAuditWithAI({ jobId })
      setAudit(result)
    } catch (err) {
      setError(err.message || 'Không thể chạy đánh giá tổng thể từ AI.')
    } finally {
      setAuditLoading(false)
    }
  }

  async function runQuickAction(label, actionFn) {
    if (loading) return
    setError('')
    setLoading(true)
    setMessages((prev) => [...prev, { role: 'user', content: label }])
    try {
      const result = await actionFn()
      setMessages((prev) => [...prev, { role: 'assistant', content: result.answer }])
    } catch (err) {
      setError(err.message || 'Không thể nhận phản hồi từ AI.')
    } finally {
      setLoading(false)
    }
  }

  async function handleSubmit(event) {
    event.preventDefault()
    const trimmed = input.trim()
    if (!trimmed || loading) return

    const history = messages.slice(-10)
    setInput('')
    setError('')
    setLoading(true)
    setMessages((prev) => [...prev, { role: 'user', content: trimmed }])
    try {
      const result = await chatWithAnalyst({ jobId, message: trimmed, history })
      setMessages((prev) => [...prev, { role: 'assistant', content: result.answer }])
    } catch (err) {
      setError(err.message || 'Không thể nhận phản hồi từ AI.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="ai-analyst-panel" aria-labelledby="ai-analyst-title">
      <header className="ai-analyst-header">
        <div>
          <h2 id="ai-analyst-title">Trợ lý AI Kiểm định & Phân tích (Mzith-Agent)</h2>
          <p>Đánh giá trực quan điểm bất ổn, mức biến động và đề xuất cải thiện cho tệp <strong>{fileName}</strong>.</p>
        </div>
        <div className="ai-analyst-quick-actions">
          <button
            type="button"
            className="ai-quick-btn ai-quick-btn-primary"
            disabled={auditLoading}
            onClick={handleRunHealthAudit}
          >
            {auditLoading ? 'Đang kiểm định…' : 'Đánh giá tổng thể & Cảnh báo'}
          </button>
          <button
            type="button"
            className="ai-quick-btn"
            disabled={loading}
            onClick={() => runQuickAction('Giải thích báo cáo chất lượng dữ liệu', () => analyzeQualityWithAI({ jobId }))}
          >
            Giải thích chất lượng
          </button>
          <button
            type="button"
            className="ai-quick-btn"
            disabled={loading}
            onClick={() => runQuickAction('Giải thích thống kê từng cột', () => analyzeStatisticsWithAI({ jobId }))}
          >
            Giải thích thống kê
          </button>
        </div>
      </header>

      {audit && (
        <div className="ai-audit-box">
          <div className="ai-audit-score-row">
            <div className="ai-audit-score-badge">
              <span className="ai-audit-score-value">{audit.health_score}</span>
              <span className="ai-audit-score-max">/100</span>
            </div>
            <div className="ai-audit-summary">
              <div className="ai-audit-grade">Xếp loại dữ liệu: <strong>{audit.health_grade}</strong></div>
              <p>{audit.summary}</p>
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
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      <div className="ai-analyst-messages" role="log" aria-live="polite">
        {!messages.length ? (
          <p className="ai-analyst-empty">
            Bấm <strong>Đánh giá tổng thể & Cảnh báo</strong> để xem điểm sức khỏe dữ liệu, hoặc đặt câu hỏi trực tiếp ở ô bên dưới.
          </p>
        ) : (
          messages.map((msg, index) => (
            <div key={index} className={`ai-msg ai-msg-${msg.role}`}>
              <span className="ai-msg-role">{msg.role === 'user' ? 'Bạn' : 'Mzith AI'}</span>
              <div className="ai-msg-content">{msg.content}</div>
            </div>
          ))
        )}
        {loading && <p className="ai-analyst-loading">Đang phân tích dữ liệu…</p>}
      </div>

      {error && <p className="ai-analyst-error" role="alert">{error}</p>}

      <form className="ai-analyst-form" onSubmit={handleSubmit}>
        <input
          type="text"
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder="Ví dụ: Cột nào biến động mạnh nhất? Cần làm sạch thêm bước nào?"
          disabled={loading}
          aria-label="Câu hỏi cho trợ lý AI"
        />
        <button type="submit" disabled={loading || !input.trim()}>
          {loading ? 'Đang gửi…' : 'Gửi'}
        </button>
      </form>
    </section>
  )
}
