import { useEffect, useMemo, useState } from 'react'
import {
  ArrowRight,
  Calendar,
  Check,
  ChevronDown,
  ChevronRight,
  Clock,
  Loader2,
  RotateCcw,
} from 'lucide-react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../api'
import {
  KpiStat,
  SectionHeader,
  StatusDot,
  studentFriendlyStatus,
} from './ui'

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']

function greetingByTime() {
  const hr = new Date().getHours()
  if (hr < 12) return 'Good morning'
  if (hr < 17) return 'Good afternoon'
  return 'Good evening'
}

function chartTooltipStyle() {
  return {
    backgroundColor: '#FFFFFF',
    border: '1px solid #E5E7EB',
    borderRadius: '6px',
    fontSize: '12px',
    color: '#192820',
    boxShadow: '0 2px 8px rgba(25, 40, 32, 0.08)',
  }
}

export function StudentOverview({ data, plannerConfig, onAskAcadOS, onNavigate }) {
  const { profile, attendance, marks, safe_absences, recovery, timetable } = data
  const overall = attendance?.overall
  const effThreshold = safe_absences?.effective_threshold ?? plannerConfig.threshold
  const ovPct = overall?.percentage ?? 0
  const ovSafe = safe_absences?.overall?.max_safe_absences ?? 0
  const ovRec = recovery?.overall?.lectures_needed ?? 0

  const lowestSubject = useMemo(() => {
    const list = attendance?.subjects || []
    if (list.length === 0) return null
    return [...list].sort((a, b) => a.percentage - b.percentage)[0]
  }, [attendance])

  const belowTargetCount = (attendance?.subjects || []).filter((s) => s.percentage < effThreshold).length
  const upcomingSlots = (timetable?.schedule || []).filter((s) => !s.is_cancelled).slice(0, 5)
  const latestAssessments = (marks?.subjects || []).map((s) => {
    const latest = s.exams[s.exams.length - 1]
    return {
      code: s.subject_code,
      name: s.subject_name,
      exam: latest?.exam_name || '—',
      date: latest?.exam_date || '—',
      score: latest ? `${latest.score} / ${latest.max_score}` : '—',
      percentage: latest?.percentage ?? 0,
      trend: s.trend,
    }
  })

  const todayName = new Date().toLocaleDateString('en-US', { weekday: 'long' })
  const todaySlots = (timetable?.schedule || []).filter(s => s.day_of_week === todayName && !s.is_cancelled).sort((a,b) => a.start_time.localeCompare(b.start_time))
  const impossible = recovery?.overall?.attainable === false
  const prioritySubjects = [...(attendance?.subjects || [])].sort((a,b) => a.percentage-b.percentage).filter(s => s.percentage < effThreshold || (plannerConfig.strictlyAbove && s.percentage === effThreshold))
  const dateLabel = new Intl.DateTimeFormat('en-IN', { weekday:'long', month:'long', day:'numeric' }).format(new Date())

  return (
    <div className="workspace-today space-y-8">
      <header className="today-intro">
        <div>
          <p className="today-date">{dateLabel} <span>·</span> Semester {profile.semester}</p>
          <h1>{greetingByTime()}, {profile.name.split(' ')[0]}.</h1>
          <p>{profile.department} · Section {profile.section} · {profile.advisor}</p>
        </div>
        <button className="btn-secondary" onClick={() => onNavigate('timetable')}>My schedule <Calendar className="h-4 w-4" /></button>
      </header>

      <div className="today-feature-grid">
        <section className="attendance-feature">
          <div className="feature-label"><span className="feature-dot" /> Your attendance <span className="ml-auto">{overall?.attended_lectures ?? 0} / {overall?.conducted_lectures ?? 0} lectures</span></div>
          <div className="feature-number">{ovPct.toFixed(1)}<small>%</small></div>
          <div className="attendance-track" aria-label={`Attendance: ${ovPct} percent; target ${effThreshold} percent`}>
            <span style={{width: `${Math.max(0, Math.min(100, ovPct))}%`}} />
            <i style={{left:`${Math.min(100, effThreshold)}%`}} />
          </div>
          <div className="feature-rule">0% <span>Target {plannerConfig.strictlyAbove ? 'above' : 'at least'} {effThreshold}%</span> 100%</div>
          <p className="feature-insight">
            {impossible ? `Your target is out of reach this term with the remaining lectures. Maximum achievable: ${recovery.overall.max_possible_percentage ?? '—'}%. Speak with your advisor.` : ovRec > 0 ? `Attend your next ${ovRec} consecutive lectures to reach the current target.` : ovPct-effThreshold < 3 ? 'You have a narrow attendance buffer. Check your schedule before taking leave.' : `You have ${ovSafe} immediate permissible absence(s) under the overall target. Check individual subjects before planning leave.`}
          </p>
          <button className="feature-action" onClick={() => onNavigate('planner')}>Plan my attendance <ArrowRight className="h-4 w-4" /></button>
        </section>
        <section className="daily-schedule">
          <div className="daily-heading"><h2>Today's classes</h2><span>{todaySlots.length} scheduled</span></div>
          {todaySlots.length ? <ol className="day-list">{todaySlots.map(slot => <li key={slot.id}><time>{slot.start_time}</time><div><strong>{slot.subject_name}</strong><span>{slot.room} · {slot.lecture_type}</span></div></li>)}</ol> : <div className="empty-day"><Calendar className="h-6 w-6" /><p>No classes listed for today.</p><span>Check the weekly timetable for upcoming lectures.</span></div>}
          <button className="text-link mt-auto" onClick={() => onNavigate('timetable')}>See weekly timetable <ArrowRight className="h-4 w-4" /></button>
        </section>
      </div>

      <section className="focus-strip">
        <div className="focus-intro"><h2>Your focus</h2><p>{prioritySubjects.length ? `${prioritySubjects.length} subject(s) below the attendance target.` : 'All subjects meet the current target.'}</p></div>
        {prioritySubjects.slice(0,2).map(subject => <div className="focus-item" key={subject.subject_code}><span>{subject.subject_name}</span><strong>{subject.percentage.toFixed(1)}%</strong><small>Prioritize upcoming classes</small></div>)}
        <div className="focus-item"><span>Assessment average</span><strong>{marks?.overall_percentage?.toFixed(1) ?? '—'}%</strong><button className="text-link" onClick={() => onNavigate('performance')}>My progress <ArrowRight className="h-3 w-3" /></button></div>
      </section>

      <div className="today-trend">
        <section className="panel p-5 sm:p-6">
          <SectionHeader title="Attendance over time" description={`Weekly progress against your ${effThreshold}% target`} />
          <div className="mt-4 h-[190px] sm:h-[220px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={attendance.trends} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#DCDDD1" vertical={false} />
                <XAxis dataKey="week_label" axisLine={false} tickLine={false} tick={{fontSize:12, fill:'#718078'}} />
                <YAxis domain={[0,100]} axisLine={false} tickLine={false} tickFormatter={v => `${v}%`} tick={{fontSize:12, fill:'#718078'}} />
                <Tooltip contentStyle={chartTooltipStyle()} formatter={v => [`${v}%`, 'Attendance']} />
                <ReferenceLine y={effThreshold} stroke="#A66B43" strokeDasharray="4 4" />
                <Line type="monotone" dataKey="overall_percentage" stroke="#40735E" strokeWidth={2.5} dot={{r:3,fill:'#40735E'}} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>
        <section className="advisor-note">
          <h2>Need a plan?</h2><p>Get a personalized study and attendance plan using your academic records.</p>
          <button className="btn-secondary" onClick={() => onAskAcadOS('Analyze my attendance, marks and timetable, and create an achievable improvement plan.')}>Build my plan <ArrowRight className="h-4 w-4" /></button>
        </section>
      </div>

      {/* Subject-wise Attendance Table */}
      <section className="space-y-4">
        <SectionHeader
          title="Subject-wise attendance"
          description={`Based on conducted lectures (cancelled sessions are excluded from totals).`}
        />
        <div className="panel overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px]">
              <thead className="border-b border-[#E5E7EB] bg-[#F7F8FA] dark:border-[#26302B] dark:bg-[#131916]">
                <tr>
                  <th className="table-th">Subject</th>
                  <th className="table-th text-right">Attended</th>
                  <th className="table-th text-right">Total</th>
                  <th className="table-th text-right">Attendance</th>
                  <th className="table-th">Status</th>
                  <th className="table-th">Required action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
                {attendance.subjects.map((s) => {
                  const sSafe = safe_absences.subjects.find((x) => x.subject_code === s.subject_code)
                  const sRec = recovery.subjects.find((x) => x.subject_code === s.subject_code)
                  const needed = sRec?.lectures_needed
                  const st = studentFriendlyStatus(s.percentage, effThreshold)
                  const actionText =
                    needed > 0
                      ? sRec?.attainable === false
                        ? `Unattainable (${s.remaining_lectures} remaining; max ${sRec.max_possible_percentage}%)`
                        : `Attend next ${needed} consecutive lecture${needed === 1 ? '' : 's'}`
                      : `Up to ${sSafe?.max_safe_absences ?? 0} absence${(sSafe?.max_safe_absences ?? 0) === 1 ? '' : 's'} available`

                  return (
                    <tr key={s.subject_code} className="hover:bg-[#F7F8FA]/70 dark:hover:bg-[#1D2521]">
                      <td className="table-td">
                        <p className="font-medium">{s.subject_name}</p>
                        <p className="text-xs text-muted">{s.subject_code} · {s.faculty_name}</p>
                      </td>
                      <td className="table-td text-right tabular">{s.attended_lectures}</td>
                      <td className="table-td text-right tabular text-muted">{s.conducted_lectures}</td>
                      <td className="table-td text-right tabular font-semibold">
                        {s.percentage.toFixed(1)}%
                      </td>
                      <td className="table-td">
                        <StatusDot tone={st.tone} label={st.label} />
                      </td>
                      <td className="table-td text-xs text-[#475569] dark:text-[#B1BCB7]">
                        {actionText}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* Weekly Schedule + Recent Assessments */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="space-y-4">
          <SectionHeader
            title="Weekly schedule"
            action={
              <button
                type="button"
                onClick={() => onNavigate('timetable')}
                className="text-xs font-medium text-[#245C47] hover:underline dark:text-[#9CC5B3]"
              >
                Full timetable
              </button>
            }
          />
          <div className="panel divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
            {upcomingSlots.map((slot) => (
              <div key={slot.id} className="flex items-center justify-between gap-4 px-5 py-3.5">
                <div className="min-w-0">
                  <p className="text-sm font-medium text-[#192820] dark:text-[#EDF1EE] truncate">
                    {slot.subject_name}
                  </p>
                  <p className="text-xs text-muted mt-0.5">
                    {slot.day_of_week} · {slot.room} · {slot.lecture_type}
                  </p>
                </div>
                <span className="text-xs font-medium text-muted tabular shrink-0">
                  {slot.start_time} – {slot.end_time}
                </span>
              </div>
            ))}
          </div>
        </section>

        <section className="space-y-4">
          <SectionHeader
            title="Recent assessments"
            action={
              <button
                type="button"
                onClick={() => onNavigate('performance')}
                className="text-xs font-medium text-[#245C47] hover:underline dark:text-[#9CC5B3]"
              >
                View progress
              </button>
            }
          />
          <div className="panel divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
            {latestAssessments.map((item) => (
              <div key={item.code} className="flex items-center justify-between gap-4 px-5 py-3.5">
                <div className="min-w-0">
                  <p className="text-sm font-medium text-[#192820] dark:text-[#EDF1EE] truncate">
                    {item.name}
                  </p>
                  <p className="text-xs text-muted mt-0.5">
                    {item.exam} · {item.date}
                  </p>
                </div>
                <div className="text-right shrink-0">
                  <p className="text-sm font-semibold tabular text-[#192820] dark:text-[#EDF1EE]">
                    {item.percentage}%
                  </p>
                  <p className="text-xs text-muted tabular">{item.score}</p>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  )
}

function isoTodayOffset(days = 0) {
  const d = new Date()
  d.setDate(d.getDate() + days)
  return d.toISOString().slice(0, 10)
}

function getMondayIso(offsetWeeks = 0) {
  const d = new Date()
  const day = d.getDay()
  const diff = d.getDate() - day + (day === 0 ? -6 : 1) + offsetWeeks * 7
  d.setDate(diff)
  return d.toISOString().slice(0, 10)
}

function addDaysIso(iso, days) {
  const d = new Date(`${iso}T00:00:00`)
  d.setDate(d.getDate() + days)
  return d.toISOString().slice(0, 10)
}

export function SmartPlannerView({
  studentId,
  data,
  plannerConfig,
  onChangeConfig,
  onAskAcadOS,
}) {
  const { attendance, safe_absences, recovery } = data
  const [startDate, setStartDate] = useState(() => getMondayIso(0))
  const [endDate, setEndDate] = useState(() => addDaysIso(getMondayIso(0), 4))
  const [plannerData, setPlannerData] = useState(null)
  const [rangeError, setRangeError] = useState(null)
  const [selectedSessionKeys, setSelectedSessionKeys] = useState([])
  const [preferredDaysOff, setPreferredDaysOff] = useState([])
  const [prioritizedSubjects, setPrioritizedSubjects] = useState([])

  const [optLoading, setOptLoading] = useState(false)
  const [optResult, setOptResult] = useState(null)
  const [optEvents, setOptEvents] = useState([])
  const [showOptTrace, setShowOptTrace] = useState(false)
  const [optError, setOptError] = useState(null)

  // Fetch period-aware allowance + date-expanded schedule from backend
  useEffect(() => {
    let active = true
    setRangeError(null)
    setPlannerData(null)
    api
      .plannerRange(studentId, {
        startDate,
        endDate,
        threshold: plannerConfig.threshold,
        strictlyAbove: plannerConfig.strictlyAbove,
        safetyBuffer: plannerConfig.safetyBuffer,
      })
      .then((res) => {
        if (active) setPlannerData(res)
      })
      .catch(err => { if (active) setRangeError(err.message || 'Unable to load timetable. Please try a different date range.') })
    return () => { active = false }
  }, [
    studentId,
    startDate,
    endDate,
    plannerConfig.threshold,
    plannerConfig.strictlyAbove,
    plannerConfig.safetyBuffer,
  ])

  // Clear selection when student or date range changes
  useEffect(() => {
    setSelectedSessionKeys([])
    setOptResult(null)
    setOptEvents([])
    setOptError(null)
  }, [studentId, startDate, endDate])

  const sessions = plannerData?.schedule_range?.sessions || []
  const periodAllowance = plannerData?.period_allowance
  const activeSessions = sessions.filter((s) => !s.is_cancelled)
  const totalScheduledInPeriod = activeSessions.length
  const cancelledInPeriod = plannerData?.schedule_range?.cancelled_lectures ?? 0

  // Deterministic live before/after projection over the selected date range
  // (assumes non-selected active lectures in the period are attended)
  const effThreshold = safe_absences.effective_threshold
  const meetsRule = (pct) =>
    plannerConfig.strictlyAbove ? pct > effThreshold + 1e-9 : pct + 1e-9 >= effThreshold

  const liveProjection = useMemo(() => {
    const selSet = new Set(selectedSessionKeys)
    const missedBySubj = {}
    const schedBySubj = {}

    for (const s of activeSessions) {
      schedBySubj[s.subject_code] = (schedBySubj[s.subject_code] || 0) + 1
      if (selSet.has(s.session_key)) {
        missedBySubj[s.subject_code] = (missedBySubj[s.subject_code] || 0) + 1
      }
    }

    const totalMissed = Object.values(missedBySubj).reduce((a, b) => a + b, 0)
    const curOvAtt = attendance.overall.attended_lectures
    const curOvCond = attendance.overall.conducted_lectures
    const curOvPct = attendance.overall.percentage
    const newOvCond = curOvCond + totalScheduledInPeriod
    const newOvAtt = curOvAtt + (totalScheduledInPeriod - totalMissed)
    const projOvPct = newOvCond > 0 ? Number(((newOvAtt / newOvCond) * 100).toFixed(2)) : curOvPct

    const belowSubjects = []
    const subjectRows = (attendance.subjects || []).map((subj) => {
      const sc = subj.subject_code
      const nSched = schedBySubj[sc] || 0
      const nMiss = missedBySubj[sc] || 0
      const newCond = subj.conducted_lectures + nSched
      const newAtt = subj.attended_lectures + (nSched - nMiss)
      const projPct = newCond > 0 ? Number(((newAtt / newCond) * 100).toFixed(2)) : subj.percentage
      const ok = meetsRule(projPct)
      if (!ok) belowSubjects.push(subj.subject_name)
      const pSubj = periodAllowance?.subjects?.find((x) => x.subject_code === sc)
      const immSubj = safe_absences.subjects.find((x) => x.subject_code === sc)
      const recSubj = recovery.subjects.find((x) => x.subject_code === sc)
      return {
        subject_code: sc,
        subject_name: subj.subject_name,
        current_pct: subj.percentage,
        scheduled: nSched,
        missed: nMiss,
        projected_pct: projPct,
        immediate_safe: immSubj?.max_safe_absences ?? 0,
        period_max_safe: pSubj?.period_max_absences ?? 0,
        lectures_needed: recSubj?.lectures_needed,
        attainable: recSubj?.attainable !== false,
        max_possible: recSubj?.max_possible_percentage,
        ok,
      }
    })

    return {
      totalMissed,
      curOvPct,
      projOvPct,
      delta: Number((projOvPct - curOvPct).toFixed(2)),
      ovOk: meetsRule(projOvPct),
      belowSubjects,
      subjectRows,
    }
  }, [
    selectedSessionKeys,
    activeSessions,
    attendance,
    totalScheduledInPeriod,
    periodAllowance,
    safe_absences,
    recovery,
    effThreshold,
    plannerConfig.strictlyAbove,
  ])

  // Group sessions by day of week for calendar view (showing first 5–10 days cleanly by date)
  const sessionsByDate = useMemo(() => {
    const map = new Map()
    for (const s of sessions) {
      if (!map.has(s.date)) map.set(s.date, { date: s.date, day: s.day_of_week, slots: [] })
      map.get(s.date).slots.push(s)
    }
    return Array.from(map.values())
  }, [sessions])

  const toggleSession = (sess) => {
    if (sess.is_cancelled) return
    setSelectedSessionKeys((prev) =>
      prev.includes(sess.session_key)
        ? prev.filter((k) => k !== sess.session_key)
        : [...prev, sess.session_key]
    )
  }

  const toggleDateAll = (dayGroup) => {
    const activeKeys = dayGroup.slots.filter((s) => !s.is_cancelled).map((s) => s.session_key)
    if (activeKeys.length === 0) return
    const allSel = activeKeys.every((k) => selectedSessionKeys.includes(k))
    setSelectedSessionKeys((prev) => {
      if (allSel) return prev.filter((k) => !activeKeys.includes(k))
      return Array.from(new Set([...prev, ...activeKeys]))
    })
  }

  const togglePreferredDay = (day) => {
    setPreferredDaysOff((prev) =>
      prev.includes(day) ? prev.filter((d) => d !== day) : [...prev, day]
    )
  }

  const togglePrioritizedSubject = (code) => {
    setPrioritizedSubjects((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]
    )
  }

  const handleReset = () => {
    setSelectedSessionKeys([])
    setPreferredDaysOff([])
    setPrioritizedSubjects([])
    setOptResult(null)
    setOptEvents([])
    setOptError(null)
  }

  const handleOptimizeWeek = async () => {
    setOptLoading(true)
    setOptError(null)
    try {
      const res = await api.optimizeWeek({
        student_id: studentId,
        preferred_days_off: preferredDaysOff,
        prioritized_subjects: prioritizedSubjects,
        start_date: startDate,
        end_date: endDate,
        threshold: plannerConfig.threshold,
        strictly_above: plannerConfig.strictlyAbove,
        safety_buffer: plannerConfig.safetyBuffer,
      })
      setOptResult(res.optimization)
      setOptEvents(res.events || [])
      if (res.optimization?.recommended_missed_keys) {
        setSelectedSessionKeys(res.optimization.recommended_missed_keys)
      }
    } catch (err) {
      setOptError(err.message)
    } finally {
      setOptLoading(false)
    }
  }

  const immediateSafeOv = safe_absences.overall?.max_safe_absences ?? 0
  const periodMaxOv = periodAllowance?.overall?.period_max_absences ?? immediateSafeOv
  const overallBufDesc =
    periodAllowance?.overall?.buffer_description ||
    (liveProjection.curOvPct >= effThreshold
      ? liveProjection.curOvPct - effThreshold < 3
        ? `a narrow attendance buffer (${(liveProjection.curOvPct - effThreshold).toFixed(2)}% above ${effThreshold}%)`
        : `${(liveProjection.curOvPct - effThreshold).toFixed(2)}% above ${effThreshold}%`
      : `below ${effThreshold}%`)

  return (
    <div className="space-y-8">
      {/* Header + Target Controls */}
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <h1 className="text-[28px] font-semibold tracking-tight text-[#192820] dark:text-[#EDF1EE] leading-tight">
            Plan my attendance
          </h1>
          <p className="mt-1.5 text-sm text-muted">
            Choose the classes you might miss and see how your attendance would change.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-2 text-xs text-muted">
            Target
            <select
              value={plannerConfig.threshold}
              onChange={(e) => onChangeConfig({ ...plannerConfig, threshold: Number(e.target.value) })}
              className="field py-1.5 text-xs tabular"
            >
              {[70, 75, 80, 85, 90].map((v) => (
                <option key={v} value={v}>{v}%</option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2 text-xs text-muted">
            Rule
            <select
              value={plannerConfig.strictlyAbove ? 'gt' : 'ge'}
              onChange={(e) => onChangeConfig({ ...plannerConfig, strictlyAbove: e.target.value === 'gt' })}
              className="field py-1.5 text-xs"
            >
              <option value="ge">At least (≥)</option>
              <option value="gt">Strictly above (&gt;)</option>
            </select>
          </label>
          <label className="flex items-center gap-2 text-xs text-muted">
            Buffer
            <select
              value={plannerConfig.safetyBuffer}
              onChange={(e) => onChangeConfig({ ...plannerConfig, safetyBuffer: Number(e.target.value) })}
              className="field py-1.5 text-xs tabular"
            >
              {[0, 1, 2, 3, 5].map((v) => (
                <option key={v} value={v}>{v === 0 ? '0%' : `+${v}%`}</option>
              ))}
            </select>
          </label>
        </div>
      </div>

      {rangeError && <p role="alert" className="panel p-4 text-sm text-[#9B3A3A]">{rangeError}</p>}
      {!plannerData && !rangeError && <p role="status" className="text-sm text-muted">Loading your scheduled classes…</p>}
      {/* Date Range & Optimizer Controls */}
      <div className="panel p-5 space-y-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div className="flex flex-wrap items-end gap-3">
            <label className="flex flex-col gap-1 text-xs text-muted">
              Start date
              <input
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="field py-1.5 text-xs tabular"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-muted">
              End date
              <input
                type="date"
                value={endDate}
                min={startDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="field py-1.5 text-xs tabular"
              />
            </label>
            <div className="flex items-center gap-1.5 pb-0.5">
              <button
                type="button"
                onClick={() => {
                  const mon = getMondayIso(0)
                  setStartDate(mon)
                  setEndDate(addDaysIso(mon, 4))
                }}
                className="btn-secondary py-1.5 px-2.5 text-xs"
              >
                This week
              </button>
              <button
                type="button"
                onClick={() => {
                  const mon = getMondayIso(0)
                  setStartDate(mon)
                  setEndDate(addDaysIso(mon, 11))
                }}
                className="btn-secondary py-1.5 px-2.5 text-xs"
              >
                Next 2 weeks
              </button>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleReset}
              className="btn-secondary py-2 text-xs"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset selection
            </button>
            <button
              type="button"
              onClick={handleOptimizeWeek}
              disabled={optLoading}
              className="btn-primary py-2 text-xs"
            >
              {optLoading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Optimize my week
            </button>
          </div>
        </div>

        <div className="grid gap-4 border-t border-[#E5E7EB] pt-4 md:grid-cols-2 dark:border-[#26302B]">
          <div>
            <p className="text-xs font-medium text-muted mb-2">Preferred days off</p>
            <div className="flex flex-wrap gap-1.5">
              {DAYS.map((day) => {
                const active = preferredDaysOff.includes(day)
                return (
                  <button
                    key={day}
                    type="button"
                    onClick={() => togglePreferredDay(day)}
                    className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                      active
                        ? 'border-[#245C47] bg-[#DDE9E1] text-[#192820] dark:bg-[#245C47]/35 dark:text-[#EDF1EE]'
                        : 'border-[#DCE0E5] bg-white text-muted hover:text-[#192820] dark:border-[#2E3A34] dark:bg-[#131916]'
                    }`}
                  >
                    {day.slice(0, 3)}
                  </button>
                )
              })}
            </div>
          </div>

          <div>
            <p className="text-xs font-medium text-muted mb-2">Subjects to prioritize (always attend)</p>
            <div className="flex flex-wrap gap-1.5">
              {(attendance.subjects || []).map((s) => {
                const active = prioritizedSubjects.includes(s.subject_code)
                return (
                  <button
                    key={s.subject_code}
                    type="button"
                    onClick={() => togglePrioritizedSubject(s.subject_code)}
                    className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                      active
                        ? 'border-[#245C47] bg-[#DDE9E1] text-[#192820] dark:bg-[#245C47]/35 dark:text-[#EDF1EE]'
                        : 'border-[#DCE0E5] bg-white text-muted hover:text-[#192820] dark:border-[#2E3A34] dark:bg-[#131916]'
                    }`}
                  >
                    {s.subject_code}
                  </button>
                )
              })}
            </div>
          </div>
        </div>
      </div>

      {/* Optimizer Result Banner */}
      {(optError || optResult) && (
        <div
          className={`panel p-5 space-y-2.5 ${
            optError || !optResult?.requested_feasible
              ? 'border-[#EBD8B2] bg-[#FBF5E8]/60 dark:border-[#695022] dark:bg-[#282115]'
              : 'border-[#DDE9E1] bg-[#DDE9E1]/30 dark:border-[#245C47]/45 dark:bg-[#245C47]/15'
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-semibold text-[#192820] dark:text-[#EDF1EE]">
              {optError
                ? 'Optimization error'
                : optResult.requested_feasible
                  ? 'Feasible weekly schedule generated'
                  : optResult.feasible
                    ? 'Partial feasible schedule applied'
                    : 'No feasible schedule for this target'}
            </p>
            {optEvents.length > 0 && (
              <button
                type="button"
                onClick={() => setShowOptTrace((v) => !v)}
                className="inline-flex items-center gap-1 text-xs font-medium text-[#245C47] hover:underline dark:text-[#9CC5B3]"
              >
                {showOptTrace ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                How this schedule was calculated
              </button>
            )}
          </div>
          <p className="text-sm text-[#475569] dark:text-[#B1BCB7] leading-relaxed">
            {optError || optResult.summary}
          </p>
          {showOptTrace && optEvents.length > 0 && (
            <div className="mt-2 space-y-1.5 rounded-md border border-[#E5E7EB] bg-white p-3 text-xs dark:border-[#26302B] dark:bg-[#131916]">
              {optEvents.map((ev, i) => (
                <div key={i} className="flex items-start justify-between gap-3">
                  <div>
                    <span className="font-medium text-[#192820] dark:text-[#EDF1EE]">{ev.agent}:</span>{' '}
                    <span className="text-muted">{ev.summary}</span>
                  </div>
                  <span className="text-[11px] text-muted tabular shrink-0">{ev.duration_ms} ms</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Before / After Comparison Strip — Clearly distinguishes IMMEDIATE vs PERIOD MAX absences */}
      <div
        className={`panel p-6 transition-colors ${
          liveProjection.totalMissed > 0 && !liveProjection.ovOk
            ? 'border-[#EBCBCB] bg-[#FBEFEF]/50 dark:border-[#6B3232] dark:bg-[#2A1919]'
            : liveProjection.totalMissed > 0 && liveProjection.belowSubjects.length > 0
              ? 'border-[#EBD8B2] bg-[#FBF5E8]/55 dark:border-[#695022] dark:bg-[#282115]'
              : ''
        }`}
      >
        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-5 lg:items-start">
          <div>
            <p className="text-xs font-medium text-muted">Current attendance</p>
            <p className="mt-1 text-2xl font-semibold tabular text-[#192820] dark:text-[#EDF1EE]">
              {liveProjection.curOvPct.toFixed(2)}%
            </p>
            <p className="mt-1 text-xs text-muted">{overallBufDesc}</p>
          </div>

          <div>
            <p className="text-xs font-medium text-muted">Projected (after period)</p>
            <div className="mt-1 flex items-baseline gap-1.5">
              <p
                className={`text-2xl font-semibold tabular ${
                  !liveProjection.ovOk
                    ? 'text-[#9B3A3A] dark:text-[#E19898]'
                    : 'text-[#245C47] dark:text-[#9CC5B3]'
                }`}
              >
                {liveProjection.projOvPct.toFixed(2)}%
              </p>
              <span className="text-xs font-medium tabular text-muted">
                ({liveProjection.delta >= 0 ? `+${liveProjection.delta}` : liveProjection.delta}%)
              </span>
            </div>
            <p className="mt-1 text-xs text-muted">
              Miss {liveProjection.totalMissed} of {totalScheduledInPeriod} active ({cancelledInPeriod} cancelled excl.)
            </p>
          </div>

          <div>
            <p className="text-xs font-medium text-muted">Immediate safe absences</p>
            <p className="mt-1 text-2xl font-semibold tabular text-[#192820] dark:text-[#EDF1EE]">
              {immediateSafeOv}
            </p>
            <p className="mt-1 text-xs text-muted">
              Consecutive starting now
            </p>
          </div>

          <div>
            <p className="text-xs font-medium text-muted">Max absences (this period)</p>
            <p className="mt-1 text-2xl font-semibold tabular text-[#192820] dark:text-[#EDF1EE]">
              {periodMaxOv}
            </p>
            <p className="mt-1 text-xs text-muted">
              If remaining {Math.max(0, totalScheduledInPeriod - periodMaxOv)} attended
            </p>
          </div>

          <div>
            <p className="text-xs font-medium text-muted">Target rule</p>
            <p className="mt-1 text-2xl font-semibold tabular text-[#192820] dark:text-[#EDF1EE]">
              {plannerConfig.strictlyAbove ? '>' : '≥'} {effThreshold}%
            </p>
            <p className="mt-1 text-xs text-muted">
              {liveProjection.belowSubjects.length > 0
                ? `${liveProjection.belowSubjects.length} subject(s) below target`
                : 'All subjects meet target'}
            </p>
          </div>
        </div>

        {/* Before -> After visual bar */}
        <div className="mt-5 pt-4 border-t border-[#E5E7EB]/80 dark:border-[#26302B]">
          <div className="relative h-2.5 w-full rounded-full bg-[#E5E7EB] dark:bg-[#26302B]">
            <div
              className="absolute inset-y-0 left-0 rounded-full bg-[#DDE9E1] dark:bg-[#245C47]/40 transition-all"
              style={{ width: `${Math.min(100, liveProjection.curOvPct)}%` }}
            />
            <div
              className={`absolute inset-y-0 left-0 rounded-full transition-all ${
                !liveProjection.ovOk ? 'bg-[#9B3A3A]' : 'bg-[#245C47]'
              }`}
              style={{ width: `${Math.min(100, liveProjection.projOvPct)}%` }}
            />
            <div
              className="absolute top-[-4px] bottom-[-4px] w-[2px] bg-[#9A6B1E]"
              style={{ left: `${Math.min(100, effThreshold)}%` }}
              title={`Minimum target ${effThreshold}%`}
            />
          </div>
          <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
            <span>
              {liveProjection.belowSubjects.length > 0
                ? `Below target after selection: ${liveProjection.belowSubjects.join(', ')}.`
                : `Assumes all non-selected scheduled lectures in ${startDate} to ${endDate} are attended.`}
            </span>
            <span className="tabular">
              Before: {liveProjection.curOvPct.toFixed(2)}% → After: {liveProjection.projOvPct.toFixed(2)}%
            </span>
          </div>
        </div>
      </div>

      {/* Interactive Lecture Calendar */}
      <section className="space-y-4">
        <SectionHeader
          title="Interactive lecture calendar"
          description="Click individual lectures or a day header to toggle planned absences."
          action={
            <button
              type="button"
              onClick={() =>
                onAskAcadOS(
                  `Can I maintain ${plannerConfig.threshold}% attendance from ${startDate} to ${endDate} if I miss ${liveProjection.totalMissed} lectures?`
                )
              }
              className="text-xs font-medium text-[#245C47] hover:underline dark:text-[#9CC5B3]"
            >
              Ask AcadOS about this plan
            </button>
          }
        />

        {sessionsByDate.length === 0 ? (
          <div className="panel p-8 text-center text-sm text-muted">
            No weekday lectures scheduled between {startDate} and {endDate}.
          </div>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-5">
            {sessionsByDate.map((dayGroup) => {
              const activeKeys = dayGroup.slots.filter((s) => !s.is_cancelled).map((s) => s.session_key)
              const allSel = activeKeys.length > 0 && activeKeys.every((k) => selectedSessionKeys.includes(k))
              const someSel = activeKeys.some((k) => selectedSessionKeys.includes(k))

              return (
                <div key={dayGroup.date} className="panel flex flex-col overflow-hidden">
                  <button
                    type="button"
                    onClick={() => toggleDateAll(dayGroup)}
                    className={`flex items-center justify-between border-b border-[#E5E7EB] px-3.5 py-2.5 text-left transition-colors dark:border-[#26302B] ${
                      allSel
                        ? 'bg-[#DDE9E1] text-[#192820] dark:bg-[#245C47]/35 dark:text-[#EDF1EE]'
                        : 'bg-[#F7F8FA] hover:bg-[#EEF1F3] dark:bg-[#131916] dark:hover:bg-[#1C2420]'
                    }`}
                  >
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-[0.04em]">{dayGroup.day.slice(0, 3)}</p>
                      <p className="text-[11px] text-muted tabular">{dayGroup.date.slice(5)}</p>
                    </div>
                    <span className="text-[11px] text-muted">
                      {allSel ? 'All off' : someSel ? 'Partial' : 'Toggle'}
                    </span>
                  </button>

                  <div className="flex-1 space-y-2 p-2.5">
                    {dayGroup.slots.map((slot) => {
                      const selected = selectedSessionKeys.includes(slot.session_key)
                      const sRow = liveProjection.subjectRows.find((r) => r.subject_code === slot.subject_code)
                      const wouldDrop = selected && sRow && !sRow.ok
                      const isPrio = prioritizedSubjects.includes(slot.subject_code)

                      return (
                        <button
                          key={slot.session_key}
                          type="button"
                          disabled={slot.is_cancelled}
                          onClick={() => toggleSession(slot)}
                          className={`w-full rounded-md border p-2.5 text-left transition-colors ${
                            slot.is_cancelled
                              ? 'cursor-not-allowed border-dashed border-[#DCE0E5] bg-[#F7F8FA] opacity-55 dark:border-[#2E3A34] dark:bg-[#131916]'
                              : selected
                                ? wouldDrop
                                  ? 'border-[#C98585] bg-[#FBEFEF] dark:border-[#8C4545] dark:bg-[#2E1A1A]'
                                  : 'border-[#245C47] bg-[#DDE9E1]/55 dark:border-[#7FB69E] dark:bg-[#245C47]/25'
                                : 'border-[#E5E7EB] bg-white hover:border-[#94A3B8] dark:border-[#26302B] dark:bg-[#171E1B]'
                          }`}
                        >
                          <div className="flex items-start justify-between gap-1.5">
                            <span className="text-[11px] font-medium text-muted tabular">{slot.start_time}</span>
                            {!slot.is_cancelled && selected && (
                              <span
                                className={`flex h-4 w-4 items-center justify-center rounded-sm text-white ${
                                  wouldDrop ? 'bg-[#9B3A3A]' : 'bg-[#245C47]'
                                }`}
                              >
                                <Check className="h-3 w-3" />
                              </span>
                            )}
                          </div>
                          <p className={`mt-1 text-xs font-semibold text-[#192820] dark:text-[#EDF1EE] ${slot.is_cancelled ? 'line-through' : ''}`}>
                            {slot.subject_name}
                          </p>
                          <p className="mt-0.5 text-[11px] text-muted">
                            {slot.is_cancelled
                              ? 'Cancelled (excl.)'
                              : isPrio
                                ? 'Prioritized'
                                : `${slot.room} · ${slot.lecture_type}`}
                          </p>
                        </button>
                      )
                    })}
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </section>

      {/* Subject-wise Impact Table */}
      <section className="space-y-4">
        <SectionHeader
          title="Subject-wise impact"
          description="Compares immediate safe absences against maximum permissible absences over the selected date range."
        />
        <div className="panel overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[780px]">
              <thead className="border-b border-[#E5E7EB] bg-[#F7F8FA] dark:border-[#26302B] dark:bg-[#131916]">
                <tr>
                  <th className="table-th">Subject</th>
                  <th className="table-th text-right">Current</th>
                  <th className="table-th text-right">Selected off</th>
                  <th className="table-th text-right">Projected</th>
                  <th className="table-th text-right">Immediate safe</th>
                  <th className="table-th text-right">Period max</th>
                  <th className="table-th text-right">To recover</th>
                  <th className="table-th">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
                {liveProjection.subjectRows.map((row) => (
                  <tr key={row.subject_code} className="hover:bg-[#F7F8FA]/70 dark:hover:bg-[#1D2521]">
                    <td className="table-td font-medium">{row.subject_name}</td>
                    <td className="table-td text-right tabular">{row.current_pct}%</td>
                    <td className="table-td text-right tabular text-muted">
                      {row.missed > 0 ? `−${row.missed}` : '0'} / {row.scheduled}
                    </td>
                    <td
                      className={`table-td text-right tabular font-semibold ${
                        !row.ok
                          ? 'text-[#9B3A3A] dark:text-[#E19898]'
                          : 'text-[#245C47] dark:text-[#9CC5B3]'
                      }`}
                    >
                      {row.projected_pct}%
                    </td>
                    <td className="table-td text-right tabular">{row.immediate_safe}</td>
                    <td className="table-td text-right tabular font-medium">{row.period_max_safe}</td>
                    <td className="table-td text-right tabular">
                      {row.lectures_needed ?? '—'}
                      {!row.attainable && (
                        <span className="ml-1 text-xs text-[#9B3A3A]">(max {row.max_possible}%)</span>
                      )}
                    </td>
                    <td className="table-td">
                      <StatusDot
                        tone={row.ok ? 'ok' : row.missed > 0 ? 'danger' : 'warn'}
                        label={row.ok ? 'Meets target' : 'Below target'}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </div>
  )
}

export function StudentPerformanceView({ data, onAskAcadOS }) {
  const { marks } = data
  const examNames = ['Quiz 1', 'Mid-Sem', 'Quiz 2']
  const trendData = examNames.map((name) => {
    const row = { exam: name }
    marks.subjects.forEach((s) => {
      const found = s.exams.find((e) => e.exam_name === name)
      row[s.subject_code] = found ? found.percentage : null
    })
    return row
  })

  const seriesPalette = ['#245C47', '#4B7B8F', '#9A6B1E', '#64748B', '#9B3A3A']

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-[28px] font-semibold tracking-tight text-[#192820] dark:text-[#EDF1EE]">
            Academic performance
          </h1>
          <p className="mt-1.5 text-sm text-muted">
            Internal assessment average of {marks.overall_percentage}% across 5 subjects.
          </p>
        </div>
        <button
          type="button"
          onClick={() => onAskAcadOS('Review my exam scores and suggest a practical study plan.')}
          className="btn-secondary self-start sm:self-auto"
        >
          Ask AcadOS for study plan
        </button>
      </div>

      <div className="panel p-6">
        <SectionHeader
          title="Assessment trajectory"
          description="Percentage scored across Quiz 1, Mid-Sem, and Quiz 2"
        />
        <div className="mt-5 h-[280px]">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={trendData} margin={{ top: 8, right: 16, left: -12, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" vertical={false} />
              <XAxis dataKey="exam" axisLine={false} tickLine={false} tick={{ fontSize: 12, fill: '#64748B' }} />
              <YAxis domain={[20, 100]} axisLine={false} tickLine={false} tick={{ fontSize: 12, fill: '#64748B' }} tickFormatter={(v) => `${v}%`} />
              <Tooltip contentStyle={chartTooltipStyle()} />
              {marks.subjects.map((s, idx) => (
                <Line
                  key={s.subject_code}
                  type="monotone"
                  dataKey={s.subject_code}
                  name={s.subject_name}
                  stroke={seriesPalette[idx % seriesPalette.length]}
                  strokeWidth={2}
                  dot={{ r: 3 }}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="panel overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px]">
            <thead className="border-b border-[#E5E7EB] bg-[#F7F8FA] dark:border-[#26302B] dark:bg-[#131916]">
              <tr>
                <th className="table-th">Subject</th>
                <th className="table-th text-right">Quiz 1</th>
                <th className="table-th text-right">Mid-Sem</th>
                <th className="table-th text-right">Quiz 2</th>
                <th className="table-th text-right">Average</th>
                <th className="table-th">Trend</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
              {marks.subjects.map((s) => (
                <tr key={s.subject_code} className="hover:bg-[#F7F8FA]/70 dark:hover:bg-[#1D2521]">
                  <td className="table-td font-medium">{s.subject_name}</td>
                  {examNames.map((en) => {
                    const ex = s.exams.find((e) => e.exam_name === en)
                    return (
                      <td key={en} className="table-td text-right tabular text-muted">
                        {ex ? `${ex.percentage}%` : '—'}
                      </td>
                    )
                  })}
                  <td className="table-td text-right tabular font-semibold">{s.average_percentage}%</td>
                  <td className="table-td">
                    <StatusDot
                      tone={s.trend === 'declining' ? 'warn' : 'ok'}
                      label={s.trend === 'declining' ? `${s.trend_delta}%` : s.trend === 'improving' ? `+${s.trend_delta}%` : 'Steady'}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

export function TimetableView({ data }) {
  const { timetable } = data
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-[28px] font-semibold tracking-tight text-[#192820] dark:text-[#EDF1EE]">
          Timetable
        </h1>
        <p className="mt-1.5 text-sm text-muted">
          Section {timetable.section} weekly schedule. Cancelled sessions are excluded from attendance calculations.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-5">
        {DAYS.map((day) => (
          <div key={day} className="panel overflow-hidden">
            <div className="border-b border-[#E5E7EB] bg-[#F7F8FA] px-4 py-2.5 dark:border-[#26302B] dark:bg-[#131916]">
              <h3 className="text-xs font-semibold uppercase tracking-[0.06em] text-[#192820] dark:text-[#EDF1EE]">
                {day}
              </h3>
            </div>
            <div className="divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
              {(timetable.by_day[day] || []).map((slot) => (
                <div key={slot.id} className={`p-3.5 ${slot.is_cancelled ? 'opacity-55' : ''}`}>
                  <div className="flex items-center gap-1.5 text-[11px] text-muted tabular">
                    <Clock className="h-3 w-3" />
                    {slot.start_time} – {slot.end_time}
                  </div>
                  <p className={`mt-1 text-sm font-medium text-[#192820] dark:text-[#EDF1EE] ${slot.is_cancelled ? 'line-through' : ''}`}>
                    {slot.subject_name}
                  </p>
                  <p className="mt-0.5 text-xs text-muted">
                    {slot.room} · {slot.is_cancelled ? 'Cancelled' : slot.lecture_type}
                  </p>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
