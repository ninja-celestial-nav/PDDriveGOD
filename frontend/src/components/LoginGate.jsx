import { useEffect, useState } from 'react'
import { Activity, Lock, Loader2, AlertCircle } from 'lucide-react'
import { AUTH_EVENT, authStatus, login, setToken } from '../api.js'

/** 部署到公開網址且設定了存取密碼時，先顯示登入畫面。 */
export default function LoginGate({ children }) {
  const [state, setState] = useState('checking') // checking | open | locked
  const [pw, setPw] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    authStatus()
      .then((s) => setState(!s.required || s.ok ? 'open' : 'locked'))
      .catch(() => setState('open')) // 後端未啟動：交給各頁面顯示錯誤
    const onNeed = () => { setToken(''); setState('locked') }
    window.addEventListener(AUTH_EVENT, onNeed)
    return () => window.removeEventListener(AUTH_EVENT, onNeed)
  }, [])

  if (state === 'checking') {
    return <div className="grid min-h-screen place-items-center text-slate-500"><Loader2 className="animate-spin" /></div>
  }
  if (state === 'open') return children

  async function submit(e) {
    e.preventDefault()
    setBusy(true); setError('')
    try { await login(pw); setState('open') } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <div className="grid min-h-screen place-items-center px-4">
      <form onSubmit={submit} className="card w-full max-w-sm p-6">
        <div className="mb-6 flex items-center gap-3">
          <div className="grid h-10 w-10 place-items-center rounded-xl bg-volt text-ink-950 shadow-glow"><Activity size={22} /></div>
          <div>
            <h1 className="font-bold text-white">PB Drive AI</h1>
            <p className="text-xs text-slate-500">匹克球正手抽球 · 生物力學動作分析</p>
          </div>
        </div>
        <label className="mb-2 flex items-center gap-2 text-sm text-slate-300" htmlFor="pw"><Lock size={15} />請輸入存取密碼</label>
        <input id="pw" type="password" autoFocus value={pw} onChange={(e) => setPw(e.target.value)}
               className="mb-4 w-full rounded-xl border border-white/10 bg-ink-850 px-3 py-2.5 text-white outline-none focus:border-volt/60" />
        {error && <p className="mb-3 flex items-center gap-1.5 text-sm text-rose-300"><AlertCircle size={15} />{error}</p>}
        <button className="btn-primary w-full py-2.5" disabled={busy || !pw}>
          {busy && <Loader2 size={16} className="animate-spin" />}進入
        </button>
      </form>
    </div>
  )
}
