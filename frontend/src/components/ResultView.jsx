import { useCallback, useMemo, useRef, useState } from 'react'
import { RefreshCcw, Upload, Crosshair, Hand, Camera, Info, FileDown, GitCompareArrows, Layers, AlertTriangle, Loader2 } from 'lucide-react'
import { toBlob } from 'html-to-image'
import VideoPlayer from './VideoPlayer.jsx'
import ScoreGauge from './ScoreGauge.jsx'
import RadarPanel from './RadarPanel.jsx'
import MetricCard from './MetricCard.jsx'
import TimeSeriesChart from './TimeSeriesChart.jsx'
import { scoreTone } from './score.js'

export default function ResultView({ result, onAdjust, onNew, onCompare }) {
  const r = result
  const shots = r.shots?.length ? r.shots : [r]
  const multi = shots.length > 1
  const [view, setView] = useState(multi ? 'all' : 0) // 'all' | shot index
  const [frame, setFrame] = useState(null)
  const playerRef = useRef(null)
  const onFrame = useCallback((f) => setFrame((p) => (p === f ? p : f)), [])
  const [exporting, setExporting] = useState(false)

  // 把白底報告版面（PrintReport，平時放在畫面外）截成 PNG 下載
  async function exportPng() {
    const node = document.getElementById('pbd-report')
    if (!node) return
    setExporting(true)
    try {
      const blob = await toBlob(node, {
        pixelRatio: 2, backgroundColor: '#ffffff', cacheBust: true,
        style: { position: 'static', left: '0', top: '0' },
      })
      // 檔名只用英數字：部分瀏覽器會把含中文的下載檔名改成 "download"
      const base = (r.filename || '').replace(/\.[^.]+$/, '').replace(/[^A-Za-z0-9_-]+/g, '').slice(0, 40)
      const d = new Date()
      const stamp = `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, '0')}${String(d.getDate()).padStart(2, '0')}-${String(d.getHours()).padStart(2, '0')}${String(d.getMinutes()).padStart(2, '0')}`
      const href = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = href
      a.download = `PBDrive-report-${stamp}${base ? `-${base}` : ''}.png`
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(href), 10_000)
    } catch (e) {
      alert(`匯出失敗：${e.message || e}`)
    } finally {
      setExporting(false)
    }
  }

  const shot = view === 'all' ? null : shots[view]
  const shown = shot || r
  // 時間序列：單拍顯示該拍；總覽時顯示目前影片所在（最接近）那一拍
  const activeShot = useMemo(() => {
    if (shot) return shot
    if (frame == null) return shots[0]
    return shots.reduce((a, b) => (Math.abs(b.contact_frame - frame) < Math.abs(a.contact_frame - frame) ? b : a))
  }, [shot, shots, frame])

  return (
    <div className="space-y-6">
      {multi && (
        <div className="flex flex-wrap items-center gap-2" data-testid="shot-tabs">
          <button onClick={() => setView('all')}
                  className={`flex items-center gap-1.5 rounded-xl border px-3 py-2 text-sm ${view === 'all' ? 'border-volt/50 bg-volt/10 text-volt' : 'border-white/10 text-slate-300 hover:bg-white/5'}`}>
            <Layers size={15} />總覽 · 平均 {r.total_score}
          </button>
          {shots.map((s, i) => {
            const tone = scoreTone(s.total_score)
            return (
              <button key={i} onClick={() => { setView(i); playerRef.current?.seekFrame(s.contact_frame) }}
                      className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-sm ${view === i ? 'border-amber-300/50 bg-amber-300/10 text-white' : 'border-white/10 text-slate-300 hover:bg-white/5'}`}>
                第 {i + 1} 拍 <span className={`num font-mono font-semibold ${tone.text}`}>{s.total_score}</span>
              </button>
            )
          })}
          {r.consistency != null && (
            <span className="ml-auto rounded-full bg-white/5 px-3 py-1 text-xs text-slate-300">
              穩定度 <span className={`num font-mono font-semibold ${scoreTone(r.consistency).text}`}>{r.consistency}</span>
              <span className="text-slate-500">（各拍標準差 {r.score_std}）</span>
            </span>
          )}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[1.45fr_1fr]">
        <VideoPlayer ref={playerRef} src={r.video_url} fps={r.fps} contactFrame={activeShot.contact_frame} onFrame={onFrame} />

        <div className="card flex flex-col p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="label">{shot ? `第 ${view + 1} 拍評分` : multi ? `${shots.length} 拍平均` : '綜合評分'}</p>
            <div className="flex flex-wrap gap-1.5 text-[11px] text-slate-400">
              <span className="flex items-center gap-1 rounded-full bg-white/5 px-2 py-0.5"><Hand size={12} />{r.handedness === 'left' ? '左手' : '右手'}</span>
              <span className="flex items-center gap-1 rounded-full bg-white/5 px-2 py-0.5"><Camera size={12} />{r.view === 'oblique' ? '斜側面' : '正側面'}</span>
              <span className="rounded-full bg-white/5 px-2 py-0.5">{r.quality === 'fast' ? '快速' : '精準'}</span>
              {shot && <span className="flex items-center gap-1 rounded-full bg-white/5 px-2 py-0.5"><Crosshair size={12} />#{shot.contact_frame}</span>}
            </div>
          </div>
          <ScoreGauge score={shown.total_score} grade={shown.grade} label={shown.grade_label} />
          <RadarPanel metrics={shown.metrics} />
          <div className="mt-2 rounded-xl border border-volt/20 bg-volt/5 p-3 text-sm leading-relaxed text-slate-200">
            {shown.summary}
          </div>
        </div>
      </div>

      <TimeSeriesChart series={activeShot.series} window={activeShot.window} currentFrame={frame}
                       onSeek={(f) => playerRef.current?.seekFrame(f)} />

      <section>
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-white">五大指標診斷{shot ? `・第 ${view + 1} 拍` : multi ? '・各拍平均' : ''}</h2>
            <p className="text-xs text-slate-500">
              以擊球幀為 t = 0，分析前後各 {activeShot.window?.half_frames} 幀（約 0.5 秒，{r.fps} fps）。
              {shot && ` 擊球幀來源：${shot.source === 'ball' ? '球軌跡偵測' : shot.source === 'manual' ? '手動指定' : '手腕速度峰值'}。`}
              {!shot && multi && ' 每張卡片的建議取自該項最弱的那一拍。'}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button className="btn-ghost" onClick={exportPng} disabled={exporting}>
              {exporting ? <Loader2 size={16} className="animate-spin" /> : <FileDown size={16} />}匯出 PNG 報告
            </button>
            {onCompare && <button className="btn-ghost" onClick={onCompare}><GitCompareArrows size={16} />與示範對照</button>}
            {onAdjust && <button className="btn-ghost" onClick={onAdjust}><RefreshCcw size={16} />調整擊球幀</button>}
            <button className="btn-primary" onClick={onNew}><Upload size={16} />分析新影片</button>
          </div>
        </div>
        {r.errors?.length > 0 && (
          <div className="mb-4 flex items-start gap-2 rounded-xl bg-amber-300/10 p-3 text-sm text-amber-200">
            <AlertTriangle size={16} className="mt-0.5 shrink-0" />部分擊球無法分析：{r.errors.join('；')}
          </div>
        )}
        <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
          {shown.metrics.map((m, i) => (
            <MetricCard key={m.key} metric={m} index={i} priority={m.key === shown.priority && m.score < 85} />
          ))}
          <div className="card flex flex-col justify-center gap-2 p-5 text-xs leading-relaxed text-slate-500">
            <p className="flex items-center gap-1.5 font-semibold text-slate-400"><Info size={14} />量測說明</p>
            <p>長度以「軀幹長」正規化；髖肩轉角由左右兩點的投影寬度換算（w = W·cos φ）。斜側面會自動校正水平透視壓縮。</p>
            <p>「可信度」代表該指標用到的關鍵點中，有多少是模型直接偵測到的（其餘為前後幀補值推算）。</p>
            <p>2D 影像無法完全還原 3D 動作，建議固定機位、同角度比較進步。</p>
          </div>
        </div>
      </section>
    </div>
  )
}
