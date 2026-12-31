const AGENT_API_BASE = (import.meta.env.VITE_AGENT_API_URL || 'http://127.0.0.1:8001/api/agent').replace(/\/$/, '')

async function requestAgent(path, payload) {
  const token = sessionStorage.getItem('access_token')
  if (!token) {
    throw new Error('Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.')
  }

  let response
  try {
    response = await fetch(`${AGENT_API_BASE}${path}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify(payload),
    })
  } catch {
    throw new Error('Không thể kết nối tới Mzith-Agent (cổng 8001). Hãy đảm bảo dịch vụ AI đang chạy.')
  }

  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(data.detail || `Lỗi từ AI Analyst (HTTP ${response.status}).`)
  }
  return data
}

export function chatWithAnalyst({ jobId, message, history = [] }) {
  return requestAgent('/chat', {
    job_id: Number(jobId),
    message,
    history,
  })
}

export function analyzeQualityWithAI({ jobId, suspiciousLimit = 25 }) {
  return requestAgent('/analyze-quality', {
    job_id: Number(jobId),
    suspicious_limit: suspiciousLimit,
  })
}

export function analyzeStatisticsWithAI({ jobId }) {
  return requestAgent('/analyze-statistics', {
    job_id: Number(jobId),
  })
}

export function runHealthAuditWithAI({ jobId, suspiciousLimit = 25 }) {
  return requestAgent('/health-audit', {
    job_id: Number(jobId),
    suspicious_limit: suspiciousLimit,
  })
}
