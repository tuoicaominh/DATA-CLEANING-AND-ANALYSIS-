import { Icon } from '../../components/common/Icon.jsx'
import { useCleanedFiles } from '../cleaned-files/useCleanedFiles.js'
import AiAnalystPanel from './AiAnalystPanel.jsx'
import './analysis.css'

const completedAt = new Intl.DateTimeFormat('vi-VN', { dateStyle: 'medium', timeStyle: 'short' })

export default function AiEvaluationPage({ jobId }) {
  const { files, loadFailed, loadError, retry } = useCleanedFiles()
  const selected = files?.find((file) => String(file.job_id) === jobId) || files?.[0] || null

  return (
    <main className="main-content cleaner-home analysis-page" id="ai-evaluation">
      <div className="page-wrap cleaned-library">
        <header className="cleaned-library-header">
          <span className="cleaned-library-icon"><Icon name="check-circle" size={26}/></span>
          <div>
            <h1>Đánh giá dữ liệu</h1>
            <p>Kiểm định chất lượng, phát hiện điểm bất ổn/biến động và nhận đề xuất cải thiện bằng AI (Mzith-Agent).</p>
          </div>
          {selected && (
            <a className="cleaned-new-link" href={`#analysis?job=${selected.job_id}`}>
              <Icon name="chart" size={17}/>Xem biểu đồ phân tích
            </a>
          )}
        </header>

        <section className="analysis-picker" aria-labelledby="ai-eval-picker-title">
          <h2 id="ai-eval-picker-title"><Icon name="file" size={20}/>Chọn tệp cần đánh giá</h2>
          {loadFailed ? (
            <>
              <p role="alert">{loadError || 'Không thể tải danh sách tệp.'}</p>
              <button type="button" className="quality-button" onClick={retry}>Thử lại</button>
            </>
          ) : !files ? (
            <p role="status">Đang tải danh sách tệp…</p>
          ) : !files.length ? (
            <p>Chưa có tệp đã làm sạch để đánh giá. <a href="#overview">Làm sạch tệp ngay</a></p>
          ) : (
            <label className="analysis-file-field">
              Tệp đã làm sạch
              <select
                value={selected?.job_id ?? ''}
                onChange={(event) => {
                  const id = event.target.value
                  window.location.hash = id ? `#ai-evaluation?job=${id}` : '#ai-evaluation'
                }}
              >
                {files.map((file) => (
                  <option key={file.job_id} value={file.job_id}>
                    {file.name} · {completedAt.format(new Date(file.created_at))}
                  </option>
                ))}
              </select>
            </label>
          )}
        </section>

        {selected && (
          <AiAnalystPanel
            key={`ai-eval-${selected.job_id}`}
            jobId={selected.job_id}
            fileId={selected.file_id}
            fileName={selected.name}
          />
        )}
      </div>
    </main>
  )
}
