export function scoreTone(s) {
  if (s == null) return { text: 'text-slate-500', bg: 'bg-slate-500', ring: 'ring-slate-500/30', hex: '#64748b', label: '無資料' }
  if (s >= 85) return { text: 'text-volt', bg: 'bg-volt', ring: 'ring-volt/30', hex: '#c6f432', label: '優秀' }
  if (s >= 70) return { text: 'text-aqua', bg: 'bg-aqua', ring: 'ring-aqua/30', hex: '#22d3ee', label: '良好' }
  if (s >= 55) return { text: 'text-amber-300', bg: 'bg-amber-300', ring: 'ring-amber-300/30', hex: '#fcd34d', label: '待加強' }
  return { text: 'text-rose-400', bg: 'bg-rose-400', ring: 'ring-rose-400/30', hex: '#fb7185', label: '需修正' }
}

export const SHORT_NAMES = {
  lower_body: '下肢蓄力',
  kinetic_chain: '髖肩分離',
  contact_point: '擊球點',
  low_to_high: '低到高軌跡',
  elbow_follow: '手肘與隨揮',
}
