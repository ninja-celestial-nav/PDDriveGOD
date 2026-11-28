// 開發模式（vite dev, :5173）直接呼叫 FastAPI :8000（後端已設定 CORS）；
// build 後由 FastAPI 同源提供前端，因此使用相對路徑。
export const API_BASE =
  import.meta.env.VITE_API_BASE ?? (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')

export const url = (p) => (p?.startsWith('http') ? p : `${API_BASE}${p}`)

async function asJson(res) {
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data.detail || `伺服器錯誤（${res.status}）`)
  return data
}

const post = (p, body) =>
  fetch(url(p), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body ?? {}) }).then(asJson)

export function uploadVideo(file, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', url('/api/upload'))
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total)
    xhr.onload = () => {
      let data = {}
      try { data = JSON.parse(xhr.responseText) } catch { /* ignore */ }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data)
      else reject(new Error(data.detail || `上傳失敗（${xhr.status}）`))
    }
    xhr.onerror = () => reject(new Error('無法連線到後端，請確認後端已啟動（http://127.0.0.1:8000）'))
    const fd = new FormData()
    fd.append('file', file)
    xhr.send(fd)
  })
}

export const getModelStatus = () => fetch(url('/api/model/status')).then(asJson)
export const startShots = (videoId, body) => post(`/api/videos/${videoId}/shots`, body)
export const startAnalyze = (videoId, body) => post(`/api/videos/${videoId}/analyze`, body)
export const getJob = (id) => fetch(url(`/api/jobs/${id}`)).then(asJson)
export const cancelJob = (id) => post(`/api/jobs/${id}/cancel`)

export const listHistory = () => fetch(url('/api/history')).then(asJson)
export const getHistory = (id) => fetch(url(`/api/history/${id}`)).then(asJson)
export const patchHistory = (id, body) =>
  fetch(url(`/api/history/${id}`), { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then(asJson)
export const deleteHistory = (id) => fetch(url(`/api/history/${id}`), { method: 'DELETE' }).then(asJson)
export const startCompare = (body) => post('/api/compare', body)
export const getStorage = () => fetch(url('/api/storage')).then(asJson)
export const runCleanup = (max_age_days) => post('/api/storage/cleanup', { max_age_days })

/**
 * 等待任務完成：優先使用 SSE（Server-Sent Events）即時推送，
 * 連線失敗時自動退回輪詢。onUpdate 收到每次狀態。
 */
export function waitJob(id, onUpdate) {
  return new Promise((resolve, reject) => {
    let done = false
    const finish = (j) => {
      if (done) return
      if (j.status === 'done') { done = true; resolve(j.result) }
      else if (j.status === 'error') { done = true; reject(new Error(j.error || '分析失敗')) }
      else if (j.status === 'cancelled') { done = true; reject(new Error('已取消')) }
    }
    const poll = async () => {
      while (!done) {
        try {
          const j = await getJob(id)
          onUpdate?.(j)
          finish(j)
        } catch (e) { done = true; reject(e); return }
        await new Promise((r) => setTimeout(r, 700))
      }
    }
    if (typeof EventSource === 'undefined') { poll(); return }
    const es = new EventSource(url(`/api/jobs/${id}/events`))
    es.onmessage = (ev) => {
      const j = JSON.parse(ev.data)
      onUpdate?.(j)
      finish(j)
      if (done) es.close()
    }
    es.onerror = () => {
      es.close()
      if (!done) poll()
    }
  })
}
