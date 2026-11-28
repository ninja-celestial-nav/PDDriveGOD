import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, Crosshair, Wand2, Play, Pause,
  Sparkles, ArrowLeft, AlertCircle, MousePointerClick, Plus, Trash2, CircleDot, Hand,
} from 'lucide-react'
import { cancelJob, startAnalyze, startShots, url, waitJob } from '../api.js'
import SettingsPanel from './SettingsPanel.jsx'
import ProgressPanel from './ProgressPanel.jsx'

const SOURCE_LABEL = { ball: '球軌跡', wrist: '手腕速度', manual: '手動' }

export default function ContactStep({ video, settings, setSettings, contact, setContact, onBack, onDone }) {
  const vref = useRef(null)
  const [frame, setFrame] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [job, setJob] = useState(null)
  const [jobTitle, setJobTitle] = useState('')
  const [error, setError] = useState('')
  const fps = video.fps
  const last = Math.max(0, video.frame_count - 1)
  const busy = !!job
  const frames = contact.frames
  const sel = Math.min(contact.selected, Math.max(0, frames.length - 1))

  const seek = useCallback((f) => {
    const v = vref.current
    if (!v) return
    const target = Math.max(0, Math.min(last, f))
    v.pause()
    v.currentTime = (target + 0.5) / fps
    setFrame(target)
  }, [fps, last])

  useEffect(() => {
    const v = vref.current
    if (!v) return
    let handle
    const useRvfc = 'requestVideoFrameCallback' in HTMLVideoElement.prototype
    const sync = () => setFrame(Math.min(last, Math.floor(v.currentTime * fps + 1e-3)))
    const loop = () => { sync(); if (!v.paused) handle = useRvfc ? v.requestVideoFrameCallback(loop) : requestAnimationFrame(loop) }
    const onPlay = () => { setPlaying(true); loop() }
    const onPause = () => { setPlaying(false); sync() }
    v.addEventListener('play', onPlay)
    v.addEventListener('pause', onPause)
    v.addEventListener('seeked', sync)
    return () => {
      v.removeEventListener('play', onPlay); v.removeEventListener('pause', onPause); v.removeEventListener('seeked', sync)
      if (handle) (useRvfc ? v.cancelVideoFrameCallback?.(handle) : cancelAnimationFrame(handle))
    }
  }, [fps, last])

  const setSelectedFrame = useCallback((f) => {
    setContact((c) => {
      if (!c.frames.length) return { ...c, frames: [f], selected: 0, sources: { [f]: 'manual' } }
      const fr = [...c.frames]
      fr[Math.min(c.selected, fr.length - 1)] = f
      return { ...c, frames: fr, sources: { ...c.sources, [f]: 'manual' } }
    })
  }, [setContact])

  const addShot = () => setContact((c) => {
    if (c.frames.includes(frame)) return c
    const fr = [...c.frames, frame].sort((a, b) => a - b)
    return { frames: fr, selected: fr.indexOf(frame), sources: { ...c.sources, [frame]: 'manual' } }
  })
  const removeShot = (i) => setContact((c) => {
    const fr = c.frames.filter((_, k) => k !== i)
    return { ...c, frames: fr, selected: Math.max(0, Math.min(c.selected, fr.length - 1)) }
  })

  useEffect(() => {
    const onKey = (e) => {
      if (busy || e.target.tagName === 'INPUT') return
      if (e.key === 'ArrowLeft') { e.preventDefault(); seek(frame - (e.shiftKey ? 5 : 1)) }
      if (e.key === 'ArrowRight') { e.preventDefault(); seek(frame + (e.shiftKey ? 5 : 1)) }
      if (e.key === 'Enter') setSelectedFrame(frame)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [frame, seek, busy, setSelectedFrame])

  useEffect(() => {
    const v = vref.current
    if (!v || !frames.length) return
    const go = () => seek(frames[sel])
    if (v.readyState >= 1) go(); else v.addEventListener('loadedmetadata', go, { once: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function runJob(title, start, after) {
    setError(''); setJobTitle(title)
    try {
      const j = await start()
      setJob(j)
      const r = await waitJob(j.id, setJob)
      setJob(null)
      after(r)
    } catch (e) {
      setJob(null)
      if (e.message !== '已取消') setError(e.message)
    }
  }

  const runDetect = () => runJob('自動偵測擊球',
    () => startShots(video.video_id, { handedness: settings.handedness, quality: settings.quality }),
    (r) => {
      const fr = r.shots.map((s) => s.contact_frame)
      const sources = Object.fromEntries(r.shots.map((s) => [s.contact_frame, s.source]))
      setContact({ frames: fr, selected: 0, sources })
      if (fr.length) seek(fr[0])
    })

  const runAnalyze = () => runJob('動作分析',
    () => startAnalyze(video.video_id, {
      handedness: settings.handedness, view: settings.view, quality: settings.quality,
      contact_frames: frames.length ? frames : null,
    }),
    onDone)

  const t = (frame / fps).toFixed(3)
  const isContact = frames.includes(frame)

  return (
    <div className="grid gap-6 lg:grid-cols-[1.7fr_1fr]">
      <div className="card overflow-hidden">
        <div className="relative bg-black">
          <video ref={vref} src={url(video.preview_url)} className="mx-auto max-h-[60vh] w-full object-contain"
                 playsInline preload="auto" muted
                 onClick={() => (vref.current.paused ? vref.current.play() : vref.current.pause())} />
          {isContact && (
            <div className="pointer-events-none absolute inset-0 ring-4 ring-inset ring-amber-300/80">
              <span className="absolute left-3 top-3 rounded-md bg-amber-300 px-2 py-0.5 text-xs font-bold text-ink-950">
                擊球瞬間・第 {frames.indexOf(frame) + 1} 拍
              </span>
            </div>
          )}
        </div>
        <div className="space-y-4 p-4">
          <div className="relative">
            <input type="range" min={0} max={last} value={frame} onChange={(e) => seek(Number(e.target.value))}
                   className="w-full" disabled={busy} aria-label="影格位置" />
            {frames.map((f, i) => (
              <button key={f} onClick={() => { setContact((c) => ({ ...c, selected: i })); seek(f) }}
                      className={`absolute -top-2 h-3 w-3 -translate-x-1/2 rounded-full ${i === sel ? 'bg-amber-300 shadow-[0_0_8px_rgba(252,211,77,.9)]' : 'bg-amber-300/50'}`}
                      style={{ left: `${(f / Math.max(1, last)) * 100}%` }} title={`第 ${i + 1} 拍`} />
            ))}
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-1.5">
              <button className="btn-ghost px-2.5" onClick={() => seek(frame - 5)} disabled={busy} title="後退 5 幀（Shift+←）"><ChevronsLeft size={18} /></button>
              <button className="btn-ghost px-2.5" onClick={() => seek(frame - 1)} disabled={busy} title="上一幀（←）"><ChevronLeft size={18} />上一幀</button>
              <button className="btn-ghost px-3" disabled={busy} aria-label="播放"
                      onClick={() => (playing ? vref.current.pause() : vref.current.play())}>
                {playing ? <Pause size={18} /> : <Play size={18} />}
              </button>
              <button className="btn-ghost px-2.5" onClick={() => seek(frame + 1)} disabled={busy} title="下一幀（→）">下一幀<ChevronRight size={18} /></button>
              <button className="btn-ghost px-2.5" onClick={() => seek(frame + 5)} disabled={busy} title="前進 5 幀（Shift+→）"><ChevronsRight size={18} /></button>
            </div>
            <div className="num font-mono text-sm text-slate-400">
              幀 <span className="text-white" data-testid="frame">{frame}</span> / {last} ・ {t}s ・ {fps} fps
            </div>
          </div>
          <p className="flex items-center gap-1.5 text-xs text-slate-500">
            <MousePointerClick size={13} />快捷鍵：← / → 逐幀，Shift + ← / → 跳 5 幀，Enter 設為目前所選這拍的擊球幀
          </p>
        </div>
      </div>

      <div className="flex flex-col gap-5">
        <div className="card p-5">
          <div className="mb-3 flex items-center justify-between">
            <p className="label">擊球瞬間（{frames.length ? `${frames.length} 拍` : '自動'}）</p>
            {video.two_stage && <span className="text-[11px] text-slate-500">長影片：自動兩階段分析</span>}
          </div>
          {frames.length === 0 ? (
            <div className="mb-4 rounded-xl border border-white/10 bg-ink-850 p-4">
              <div className="num font-mono text-3xl font-bold text-white">AUTO</div>
              <p className="mt-1 text-xs text-slate-400">分析時會自動找出影片中每一次正手，並以球的軌跡精準定位擊球幀。</p>
            </div>
          ) : (
            <ul className="mb-4 space-y-1.5" data-testid="shot-list">
              {frames.map((f, i) => {
                const src = contact.sources?.[f] || 'manual'
                return (
                  <li key={`${f}-${i}`}
                      className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-sm transition ${i === sel ? 'border-amber-300/50 bg-amber-300/5' : 'border-white/10 bg-ink-850 hover:border-white/20'}`}>
                    <button className="flex flex-1 items-center gap-2 text-left" onClick={() => { setContact((c) => ({ ...c, selected: i })); seek(f) }}>
                      <span className="font-semibold text-white">第 {i + 1} 拍</span>
                      <span className="num font-mono text-slate-300">#{f}</span>
                      <span className="num font-mono text-xs text-slate-500">{(f / fps).toFixed(2)}s</span>
                      <span className={`ml-auto flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] ${src === 'ball' ? 'bg-volt/10 text-volt' : src === 'wrist' ? 'bg-aqua/10 text-aqua' : 'bg-amber-300/10 text-amber-300'}`}>
                        {src === 'ball' ? <CircleDot size={11} /> : <Hand size={11} />}{SOURCE_LABEL[src]}
                      </span>
                    </button>
                    <button className="rounded-md p-1 text-slate-500 hover:bg-white/10 hover:text-rose-300" onClick={() => removeShot(i)} disabled={busy} title="移除這拍">
                      <Trash2 size={14} />
                    </button>
                  </li>
                )
              })}
            </ul>
          )}
          <div className="grid grid-cols-2 gap-2">
            <button className="btn-ghost" disabled={busy} onClick={() => setSelectedFrame(frame)}>
              <Crosshair size={16} className="text-amber-300" />{frames.length ? `設為第 ${sel + 1} 拍` : '設為擊球幀'}
            </button>
            <button className="btn-ghost" disabled={busy} onClick={runDetect}>
              <Wand2 size={16} className="text-aqua" />自動偵測擊球
            </button>
            <button className="btn-ghost" disabled={busy || isContact} onClick={addShot}>
              <Plus size={16} />新增一拍
            </button>
            <button className="btn-ghost" disabled={busy || !frames.length}
                    onClick={() => setContact({ frames: [], selected: 0, sources: {} })}>
              改回全自動
            </button>
          </div>
          <p className="mt-3 text-xs leading-relaxed text-slate-500">
            自動偵測會以球被擊出瞬間的速度突變定位擊球幀（找不到球時改用手腕速度峰值）。可用上一幀／下一幀微調，或移除不是正手的那幾拍。
          </p>
        </div>

        <div className="card p-5">
          <p className="label mb-4">分析參數</p>
          <SettingsPanel settings={settings} setSettings={setSettings} compact />
        </div>

        {busy && <ProgressPanel job={job} title={jobTitle} onCancel={() => cancelJob(job.id)} />}
        {error && (
          <div className="flex items-start gap-2 rounded-xl bg-rose-500/10 p-3 text-sm text-rose-300">
            <AlertCircle size={16} className="mt-0.5 shrink-0" />{error}
          </div>
        )}

        <div className="flex gap-3">
          <button className="btn-ghost" onClick={onBack} disabled={busy}><ArrowLeft size={16} />重新上傳</button>
          <button className="btn-primary flex-1 py-3 text-base" onClick={runAnalyze} disabled={busy}>
            <Sparkles size={18} />開始 AI 分析
          </button>
        </div>
      </div>
    </div>
  )
}
