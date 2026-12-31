import { useEffect, useState } from 'react'
import './data-preview.css'

export default function DataPreviewPanel({ jobId }) {
  const [data, setData] = useState(null)
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const limit = 15

  useEffect(() => {
    const token = sessionStorage.getItem('access_token')
    if (!token || !jobId) return
    let active = true
    setLoading(true)
    setError('')
    fetch(`/api/processing-jobs/${jobId}/preview?offset=${offset}&limit=${limit}`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async (res) => {
        const body = await res.json().catch(() => ({}))
        if (!res.ok) throw new Error(body.detail || 'Không thể tải dữ liệu xem trước.')
        return body
      })
      .then((payload) => {
        if (active) setData(payload)
      })
      .catch((err) => {
        if (active) setError(err.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [jobId, offset])

  return (
    <section className="ai-analyst-panel" aria-labelledby="data-preview-title">
      <header className="ai-analyst-header">
        <div>
          <h2 id="data-preview-title">Xem trước dữ liệu đã làm sạch</h2>
          <p>
            {data
              ? `Hiển thị dòng ${data.total_rows ? offset + 1 : 0}–${Math.min(offset + limit, data.total_rows)} / ${data.total_rows} dòng.`
              : 'Đang tải bảng xem trước…'}
          </p>
        </div>
        {data && data.total_rows > limit && (
          <div className="ai-analyst-quick-actions">
            <button
              type="button"
              className="ai-quick-btn"
              disabled={loading || offset === 0}
              onClick={() => setOffset((prev) => Math.max(0, prev - limit))}
            >
              Trang trước
            </button>
            <button
              type="button"
              className="ai-quick-btn"
              disabled={loading || offset + limit >= data.total_rows}
              onClick={() => setOffset((prev) => prev + limit)}
            >
              Trang sau
            </button>
          </div>
        )}
      </header>

      {error && <p className="ai-analyst-error" role="alert">{error}</p>}
      {loading && !data && <p className="ai-analyst-loading">Đang tải dữ liệu…</p>}

      {data && (
        <div className="preview-table-wrap">
          <table className="preview-table">
            <thead>
              <tr>
                <th>#</th>
                {data.headers.map((header) => <th key={header}>{header}</th>)}
              </tr>
            </thead>
            <tbody>
              {data.rows.map((row, rowIndex) => (
                <tr key={offset + rowIndex}>
                  <td>{offset + rowIndex + 1}</td>
                  {row.map((cell, cellIndex) => (
                    <td key={cellIndex}>{cell === null || cell === undefined ? '' : String(cell)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
