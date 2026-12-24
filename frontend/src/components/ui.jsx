export function StatusDot({ tone = 'ok', label }) {
  const styles = {
    ok: {
      wrap: 'bg-[#DDE9E1]/70 text-[#245C47] dark:bg-[#245C47]/25 dark:text-[#9CC5B3]',
      dot: 'bg-[#245C47] dark:bg-[#7FB69E]',
    },
    warn: {
      wrap: 'bg-[#FBF5E8] text-[#9A6B1E] dark:bg-[#9A6B1E]/20 dark:text-[#DFB975]',
      dot: 'bg-[#B5822D] dark:bg-[#DFB975]',
    },
    danger: {
      wrap: 'bg-[#FBEFEF] text-[#9B3A3A] dark:bg-[#9B3A3A]/20 dark:text-[#E19898]',
      dot: 'bg-[#9B3A3A] dark:bg-[#E19898]',
    },
    neutral: {
      wrap: 'bg-[#F1F5F9] text-[#475569] dark:bg-[#232D28] dark:text-[#B1BCB7]',
      dot: 'bg-[#64748B]',
    },
  }
  const s = styles[tone] || styles.neutral
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${s.wrap}`}>
      <span className={`h-1.5 w-1.5 rounded-full shrink-0 ${s.dot}`} />
      {label}
    </span>
  )
}

export function KpiStat({ label, value, caption }) {
  return (
    <div className="panel px-5 py-4">
      <p className="text-xs font-medium text-muted">{label}</p>
      <p className="mt-2 text-[28px] font-semibold tracking-tight leading-none text-[#192820] dark:text-[#EDF1EE] tabular">
        {value}
      </p>
      {caption && <p className="mt-2 text-xs text-muted">{caption}</p>}
    </div>
  )
}

export function SectionHeader({ title, description, action }) {
  return (
    <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h2 className="text-base font-semibold tracking-tight text-[#192820] dark:text-[#EDF1EE]">
          {title}
        </h2>
        {description && <p className="mt-0.5 text-sm text-muted">{description}</p>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}

export function attendanceTone(pct, threshold = 75) {
  if (pct < threshold - 10) return 'danger'
  if (pct < threshold) return 'warn'
  if (pct < threshold + 3) return 'warn'
  return 'ok'
}

export function riskTone(level) {
  if (level === 'High Support Needed') return 'danger'
  if (level === 'Moderate Support') return 'warn'
  return 'ok'
}

export function studentFriendlyStatus(pct, threshold = 75) {
  if (pct >= threshold + 8) return { label: 'Comfortable', tone: 'ok' }
  if (pct >= threshold) return { label: 'On track', tone: 'ok' }
  if (pct >= threshold - 8) return { label: 'Needs focus', tone: 'warn' }
  return { label: 'Priority recovery', tone: 'danger' }
}
