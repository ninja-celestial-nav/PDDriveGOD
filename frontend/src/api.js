// 開發模式（vite dev, :5173）直接呼叫 FastAPI :8000（後端已設定 CORS）；
// build 後由 FastAPI 同源提供前端，因此使用相對路徑。
export const API_BASE =
  import.meta.env.VITE_API_BASE ?? (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')

// 存取密碼（部署到公開網址時）：登入後的 token 以 ?t= 附在每個請求上，
// 讓 <video>、EventSource 也能通過驗證（它們無法自訂標頭）。
const TOKEN_KEY = 'pbd_token'
let token = ''
try { token = localStorage.getItem(TOKEN_KEY) || '' } catch { /* 無痕模式等 */ }

export function setToken(t) {
  token = t || ''
  try { t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY) } catch { /* ignore */ }
}

export const url = (p) => {
  if (!p || p.startsWith('http')) return p
  const full = `${API_BASE}${p}`
  return token ? `${full}${full.includes('?') ? '&' : '?'}t=${encodeURIComponent(token)}` : full
}

export const AUTH_EVENT = 'pbd-auth-required'
const needAuth = () => window.dispatchEvent(new Event(AUTH_EVENT))

async function asJson(res) {
  const data = await res.json().catch(() => ({}))
  if (res.status === 401) needAuth()
  if (!res.ok) throw new Error(data.detail || `伺服器錯誤（${res.status}）`)
  return data
}

export const authStatus = () => fetch(url('/api/auth/status')).then((r) => r.json())
export async function login(password) {
  const r = await fetch(url('/api/auth/login'), {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password }),
  })
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.detail || '登入失敗')
  setToken(data.token)
  return true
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
      if (xhr.status === 401) needAuth()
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
    let polling = false
    const poll = async () => {
      if (polling) return
      polling = true
      while (!done) {
        try {
          const j = await getJob(id)
          onUpdate?.(j)
          finish(j)
        } catch (e) { done = true; reject(e); return }
        await new Promise((r) => setTimeout(r, 1000))
      }
    }
    if (typeof EventSource === 'undefined') { poll(); return }
    const es = new EventSource(url(`/api/jobs/${id}/events`))
    // 有些代理（例如 Cloudflare Tunnel）會緩衝 SSE：後端每 1.5 秒送 ping，5 秒沒收到任何事件就改用輪詢
    let lastEvent = Date.now()
    const watchdog = setInterval(() => {
      if (done) { clearInterval(watchdog); es.close(); return }
      if (Date.now() - lastEvent > 5000) { clearInterval(watchdog); es.close(); poll() }
    }, 1000)
    es.addEventListener('ping', () => { lastEvent = Date.now() })
    es.onmessage = (ev) => {
      lastEvent = Date.now()
      const j = JSON.parse(ev.data)
      onUpdate?.(j)
      finish(j)
      if (done) { es.close(); clearInterval(watchdog) }
    }
    es.onerror = () => {
      es.close()
      clearInterval(watchdog)
      if (!done) poll()
    }
  })
}
