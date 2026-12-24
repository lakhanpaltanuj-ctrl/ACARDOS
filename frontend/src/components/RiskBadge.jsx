export function RiskBadge({ level }) {
  if (level === 'High Support Needed' || level === 'critical') {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-rose-500/30 bg-rose-500/10 px-2.5 py-0.5 text-xs font-medium text-rose-600 dark:text-rose-400">
        <span className="h-1.5 w-1.5 rounded-full bg-rose-500" />
        {level === 'critical' ? 'Critical' : 'High Support Needed'}
      </span>
    )
  }
  if (level === 'Moderate Support' || level === 'warning' || level === 'borderline') {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-xs font-medium text-amber-700 dark:text-amber-400">
        <span className="h-1.5 w-1.5 rounded-full bg-amber-500" />
        {level === 'warning' ? 'Below Target' : level === 'borderline' ? 'Borderline' : 'Moderate Support'}
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-teal-500/30 bg-teal-500/10 px-2.5 py-0.5 text-xs font-medium text-teal-700 dark:text-teal-400">
      <span className="h-1.5 w-1.5 rounded-full bg-teal-500" />
      {level === 'excellent' ? 'Excellent' : level === 'safe' ? 'Safe' : 'On Track'}
    </span>
  )
}

export function attendanceBarColor(pct, threshold = 75) {
  if (pct < threshold - 10) return 'bg-rose-500'
  if (pct < threshold) return 'bg-amber-500'
  if (pct < threshold + 4) return 'bg-indigo-500'
  return 'bg-teal-500'
}
