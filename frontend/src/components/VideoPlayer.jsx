import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react'
import { Download, Crosshair, Gauge } from 'lucide-react'
import { url } from '../api.js'

const SPEEDS = [0.25, 0.5, 1]

/** 標註影片播放器：慢動作切換、跳到擊球瞬間；onFrame 回報目前影格（同步時間序列圖）。 */
const VideoPlayer = forwardRef(function VideoPlayer({ src, fps, contactFrame, onFrame, downloadName = 'forehand_drive_analysis.mp4' }, ref) {
  const vref = useRef(null)
  const [rate, setRate] = useState(0.5)

  useImperativeHandle(ref, () => ({
    seekFrame: (f) => { const v = vref.current; if (v) { v.pause(); v.currentTime = (f + 0.5) / fps } },
  }), [fps])

  useEffect(() => { if (vref.current) vref.current.playbackRate = rate }, [rate])

  useEffect(() => {
    const v = vref.current
    if (!v || !onFrame) return
    let h
    const tick = () => { onFrame(Math.floor(v.currentTime * fps + 1e-3)); h = requestAnimationFrame(tick) }
    h = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(h)
  }, [fps, onFrame])

  return (
    <div className="card overflow-hidden">
      <div className="bg-black">
        <video ref={vref} src={url(src)} controls loop playsInline muted autoPlay data-testid="result-video"
               onLoadedMetadata={(e) => { e.currentTarget.playbackRate = rate }}
               className="mx-auto max-h-[68vh] w-full object-contain" />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3 p-4">
        <div className="flex items-center gap-2">
          <Gauge size={16} className="text-slate-500" />
          <div className="seg">
            {SPEEDS.map((s) => (
              <button key={s} data-on={rate === s} onClick={() => setRate(s)} className="!px-3 !py-1.5 font-mono">{s}x</button>
            ))}
          </div>
        </div>
        <div className="flex gap-2">
          {contactFrame != null && (
            <button className="btn-ghost" onClick={() => { const v = vref.current; v.pause(); v.currentTime = (contactFrame + 0.5) / fps }}>
              <Crosshair size={16} className="text-amber-300" />跳到擊球瞬間
            </button>
          )}
          <a className="btn-ghost" href={url(src)} download={downloadName}><Download size={16} />下載影片</a>
        </div>
      </div>
    </div>
  )
})

export default VideoPlayer
