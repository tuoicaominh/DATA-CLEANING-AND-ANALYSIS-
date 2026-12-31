import { Fragment, useEffect, useState } from 'react'
import {
  analyzeQualityWithAI,
  analyzeStatisticsWithAI,
  chatWithAnalyst,
  runHealthAuditWithAI,
} from '../../api/agent.js'
import { createProcessingJob } from '../../api/datasets.js'
import HealthAuditView from './HealthAuditView.jsx'
import './ai-analyst.css'

function renderInline(text) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g)
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return <code key={idx} className="ai-rule-tag">{part.slice(1, -1)}</code>
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return <em key={idx}>{part.slice(1, -1)}</em>
    }
    return <Fragment key={idx}>{part}</Fragment>
  })
}

function FormattedMessage({ content }) {
  const lines = String(content || '').split('\n')
  return (
    <div className="ai-formatted-content">
      {lines.map((rawLine, idx) => {
        const line = rawLine.trim()
        if (!line) return <div key={idx} style={{ height: '0.35rem' }} />
        if (line.startsWith('#### ')) {
          return <h4 key={idx} style={{ margin: '0.45rem 0 0.2rem', fontSize: '0.92rem' }}>{renderInline(line.slice(5))}</h4>
        }
        if (line.startsWith('### ')) {
          return <h3 key={idx} style={{ margin: '0.35rem 0 0.25rem', fontSize: '1rem' }}>{renderInline(line.slice(4))}</h3>
        }
        if (line.startsWith('- ')) {
          return <div key={idx} style={{ paddingLeft: '0.75rem' }}>• {renderInline(line.slice(2))}</div>
        }
        return <p key={idx} style={{ margin: '0.2rem 0' }}>{renderInline(line)}</p>
      })}
    </div>
  )
}

export default function AiAnalystPanel({ jobId, fileId, fileName }) {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [auditLoading, setAuditLoading] = useState(false)
  const [applyingRule, setApplyingRule] = useState('')
  const [audit, setAudit] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    setAudit(null)
    setError('')
    setAuditLoading(true)
    runHealthAuditWithAI({ jobId })
      .then((result) => {
        if (active) setAudit(result)
      })
      .catch((err) => {
        if (active) setError(err.message || 'Không thể chạy đánh giá tổng thể từ AI.')
      })
      .finally(() => {
        if (active) setAuditLoading(false)
      })
    return () => { active = false }
  }, [jobId])

  async function handleRunHealthAudit() {
    if (auditLoading) return
    setError('')
    setAuditLoading(true)
    try {
      setAudit(await runHealthAuditWithAI({ jobId }))
    } catch (err) {
      setError(err.message || 'Không thể chạy đánh giá tổng thể từ AI.')
    } finally {
      setAuditLoading(false)
    }
  }

  async function handleApplyRule(ruleType) {
    if (!fileId || applyingRule) return
    setError('')
    setApplyingRule(ruleType)
    try {
      const job = await createProcessingJob(fileId, [{ type: ruleType, parameters: {} }])
      if (job?.id) {
        window.location.hash = `#ai-evaluation?job=${job.id}`
      }
    } catch (err) {
      setError(err.message || `Không thể áp dụng quy tắc ${ruleType}.`)
    } finally {
      setApplyingRule('')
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
            {auditLoading ? 'Đang kiểm định…' : 'Làm mới đánh giá'}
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

      {auditLoading && !audit && <p className="ai-analyst-loading">Đang chạy mô hình ML kiểm định dữ liệu…</p>}

      <HealthAuditView
        audit={audit}
        applyingRule={applyingRule}
        onApplyRule={fileId ? handleApplyRule : undefined}
      />

      <div className="ai-analyst-messages" role="log" aria-live="polite">
        {!messages.length ? (
          <p className="ai-analyst-empty">
            Đặt câu hỏi trực tiếp ở ô bên dưới (ví dụ: &ldquo;Cột nào biến động mạnh nhất?&rdquo;, &ldquo;Chi tiết cột Sales&rdquo;, &ldquo;Gợi ý cặp cột tương quan&rdquo;).
          </p>
        ) : (
          messages.map((msg, index) => (
            <div key={index} className={`ai-msg ai-msg-${msg.role}`}>
              <span className="ai-msg-role">{msg.role === 'user' ? 'Bạn' : 'Mzith AI'}</span>
              <div className="ai-msg-content">
                {msg.role === 'assistant' ? <FormattedMessage content={msg.content} /> : msg.content}
              </div>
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
          placeholder="Ví dụ: Cột nào biến động mạnh nhất? Hoặc hỏi trực tiếp tên cột..."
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
