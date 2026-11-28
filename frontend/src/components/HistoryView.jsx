import { useEffect, useMemo, useState } from 'react'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Star, Trash2, Eye, GitCompareArrows, HardDrive, Loader2, TrendingUp, Inbox } from 'lucide-react'
import { deleteHistory, getHistory, getStorage, listHistory, patchHistory, runCleanup } from '../api.js'
import { SHORT_NAMES, scoreTone } from './score.js'

const LINES = [
  { key: 'total_score', name: '總分', color: '#ffffff', width: 3 },
  { key: 'lower_body', name: SHORT_NAMES.lower_body, color: '#22d3ee' },
  { key: 'kinetic_chain', name: SHORT_NAMES.kinetic_chain, color: '#a78bfa' },
  { key: 'contact_point', name: SHORT_NAMES.contact_point, color: '#c6f432' },
  { key: 'low_to_high', name: SHORT_NAMES.low_to_high, color: '#fcd34d' },
  { key: 'elbow_follow', name: SHORT_NAMES.elbow_follow, color: '#fb7185' },
]

const fmt = (ts) => new Date(ts * 1000).toLocaleString('zh-TW', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false })

export default function HistoryView({ onOpen, onCompare }) {
  const [items, setItems] = useState(null)
  const [storage, setStorage] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [hidden, setHidden] = useState({})

  const load = () => Promise.all([listHistory(), getStorage()])
    .then(([h, s]) => { setItems(h.items); setStorage(s) })
    .catch((e) => setError(e.message))
  useEffect(() => { load() }, [])

  const trend = useMemo(() => (items || []).map((h, i) => ({
    idx: i + 1, label: fmt(h.created), total_score: h.total_score, ...h.metric_scores,
  })), [items])

  if (error) return <div className="card p-6 text-rose-300">{error}</div>
  if (!items) return <div className="card flex items-center gap-2 p-6 text-slate-400"><Loader2 className="animate-spin" size={18} />載入中…</div>

  const first = items[0]
  const lastItem = items[items.length - 1]
  const delta = items.length > 1 ? Math.round(lastItem.total_score - first.total_score) : null

  return (
    <div className="space-y-6 pt-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="card p-5">
          <p className="label">分析次數</p>
          <p className="num mt-2 font-mono text-3xl font-bold text-white">{items.length}</p>
        </div>
        <div className="card p-5">
          <p className="label">最近一次總分</p>
          <p className={`num mt-2 font-mono text-3xl font-bold ${scoreTone(lastItem?.total_score).text}`}>{lastItem ? Math.round(lastItem.total_score) : '—'}</p>
        </div>
        <div className="card p-5">
          <p className="label">與第一次相比</p>
          <p className={`num mt-2 font-mono text-3xl font-bold ${delta == null ? 'text-slate-500' : delta >= 0 ? 'text-volt' : 'text-rose-400'}`}>
            {delta == null ? '—' : `${delta >= 0 ? '+' : ''}${delta}`}
          </p>
        </div>
      </div>

      <div className="card p-5">
        <p className="label mb-1 flex items-center gap-2"><TrendingUp size={14} className="text-volt" />進步曲線</p>
        <p className="mb-3 text-xs text-slate-500">點圖例可隱藏／顯示線條。多拍影片以各拍平均計算。</p>
        {items.length < 2 ? (
          <p className="py-10 text-center text-sm text-slate-500">完成兩次以上分析後，這裡會出現各項指標的趨勢。</p>
        ) : (
          <div className="h-72">
            <ResponsiveContainer>
              <LineChart data={trend} margin={{ top: 8, right: 16, bottom: 4, left: -12 }}>
                <CartesianGrid stroke="#1f2735" strokeDasharray="3 3" />
                <XAxis dataKey="label" tick={{ fill: '#64748b', fontSize: 11 }} />
                <YAxis domain={[0, 100]} tick={{ fill: '#64748b', fontSize: 11 }} />
                <Tooltip contentStyle={{ background: '#10151e', border: '1px solid rgba(255,255,255,.1)', borderRadius: 12, fontSize: 12 }} />
                <Legend wrapperStyle={{ fontSize: 12, cursor: 'pointer' }}
                        onClick={(e) => setHidden((h) => ({ ...h, [e.dataKey]: !h[e.dataKey] }))} />
                {LINES.map((l) => (
                  <Line key={l.key} dataKey={l.key} name={l.name} stroke={l.color} strokeWidth={l.width || 2}
                        dot={{ r: 3 }} hide={!!hidden[l.key]} connectNulls isAnimationActive={false} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      <div className="card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/5 p-5">
          <p className="label">分析紀錄</p>
          {storage && (
            <div className="flex items-center gap-3 text-xs text-slate-400">
              <HardDrive size={14} />
              暫存 {storage.uploads_mb} MB・紀錄 {storage.history_mb} MB（暫存影片 {storage.retention_days} 天後自動清除）
              <button className="btn-ghost !py-1 text-xs" disabled={!!busy}
                      onClick={async () => { setBusy('clean'); try { setStorage(await runCleanup(0)) } finally { setBusy('') } }}>
                {busy === 'clean' ? <Loader2 size={13} className="animate-spin" /> : null}立即清除暫存
              </button>
            </div>
          )}
        </div>
        {items.length === 0 ? (
          <div className="flex flex-col items-center gap-2 py-14 text-slate-500"><Inbox size={28} />還沒有分析紀錄</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-sm" data-testid="history-table">
              <thead className="text-left text-xs text-slate-500">
                <tr><th className="px-5 py-3">時間</th><th>影片</th><th>拍數</th><th>總分</th><th>穩定度</th><th>示範</th><th className="pr-5 text-right">操作</th></tr>
              </thead>
              <tbody>
                {[...items].reverse().map((h) => (
                  <tr key={h.id} className="border-t border-white/5 hover:bg-white/[0.02]">
                    <td className="px-5 py-3 text-slate-400">{fmt(h.created)}</td>
                    <td className="max-w-[220px] truncate text-slate-200" title={h.filename}>{h.filename}</td>
                    <td className="num font-mono text-slate-300">{h.n_shots}</td>
                    <td className={`num font-mono font-semibold ${scoreTone(h.total_score).text}`}>{Math.round(h.total_score)}</td>
                    <td className="num font-mono text-slate-300">{h.consistency ?? '—'}</td>
                    <td>
                      <button title={h.is_demo ? '取消示範' : '設為示範動作（對照基準）'}
                              onClick={async () => { await patchHistory(h.id, { is_demo: !h.is_demo }); load() }}
                              className={h.is_demo ? 'text-amber-300' : 'text-slate-600 hover:text-amber-300'}>
                        <Star size={17} fill={h.is_demo ? 'currentColor' : 'none'} />
                      </button>
                    </td>
                    <td className="pr-5">
                      <div className="flex justify-end gap-1.5">
                        <button className="btn-ghost !px-2.5 !py-1 text-xs" disabled={!!busy}
                                onClick={async () => { setBusy(h.id); try { onOpen((await getHistory(h.id)).result) } finally { setBusy('') } }}>
                          {busy === h.id ? <Loader2 size={13} className="animate-spin" /> : <Eye size={13} />}查看
                        </button>
                        <button className="btn-ghost !px-2.5 !py-1 text-xs" onClick={() => onCompare(h.id)}><GitCompareArrows size={13} />對照</button>
                        <button className="btn-ghost !px-2.5 !py-1 text-xs hover:text-rose-300"
                                onClick={async () => { if (confirm('確定刪除這筆紀錄？')) { await deleteHistory(h.id); load() } }}>
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
