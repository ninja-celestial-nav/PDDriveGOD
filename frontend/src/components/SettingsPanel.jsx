import { Hand, Camera, Gauge } from 'lucide-react'

function Seg({ value, options, onChange }) {
  return (
    <div className="seg">
      {options.map((o) => (
        <button key={o.value} data-on={value === o.value} onClick={() => onChange(o.value)} type="button">
          {o.label}
        </button>
      ))}
    </div>
  )
}

export default function SettingsPanel({ settings, setSettings, compact = false }) {
  return (
    <div className={`grid gap-4 ${compact ? '' : 'sm:grid-cols-2'}`}>
      <div>
        <div className="mb-2 flex items-center gap-2 text-sm text-slate-300"><Hand size={16} className="text-volt" />慣用手</div>
        <Seg
          value={settings.handedness}
          onChange={(v) => setSettings((s) => ({ ...s, handedness: v }))}
          options={[{ value: 'right', label: '右手' }, { value: 'left', label: '左手' }]}
        />
      </div>
      <div>
        <div className="mb-2 flex items-center gap-2 text-sm text-slate-300"><Camera size={16} className="text-aqua" />拍攝視角</div>
        <Seg
          value={settings.view}
          onChange={(v) => setSettings((s) => ({ ...s, view: v }))}
          options={[{ value: 'side', label: '正側面' }, { value: 'oblique', label: '斜側面' }]}
        />
      </div>
      <div className={compact ? '' : 'sm:col-span-2'}>
        <div className="mb-2 flex items-center gap-2 text-sm text-slate-300"><Gauge size={16} className="text-amber-300" />分析品質</div>
        <Seg
          value={settings.quality}
          onChange={(v) => setSettings((s) => ({ ...s, quality: v }))}
          options={[{ value: 'fast', label: '快速（yolo11s）' }, { value: 'accurate', label: '精準（yolo11m）' }]}
        />
        <p className="mt-1.5 text-[11px] leading-relaxed text-slate-500">
          {settings.quality === 'fast'
            ? '速度約快 3 倍，適合 CPU 或長影片快速檢視。'
            : '先用快速模型找出擊球，再用精準模型只分析每拍前後約 1 秒，兼顧速度與準確度。'}
        </p>
      </div>
    </div>
  )
}
