import { useState } from 'react'
import {
  ArrowRight,
  Check,
  ChevronDown,
  ChevronRight,
  Download,
  FileText,
  Loader2,
  Search,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../api'
import { KpiStat, SectionHeader, StatusDot, riskTone } from './ui'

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

function interventionStatusTone(status) {
  if (status === 'Resolved') return 'ok'
  if (status === 'In Progress') return 'neutral'
  return 'warn'
}

const SAMPLE_ATTENDANCE_CSV = `student_id,subject_code,attended_lectures,conducted_lectures,cancelled_lectures,remaining_lectures
STU-007,TOC,24,33,0,15
STU-007,CN,25,32,1,14`

const SAMPLE_MARKS_CSV = `student_id,subject_code,exam_name,score,max_score,exam_date
STU-014,TOC,Quiz 2,13.5,20,2026-11-22
STU-014,DBMS,Quiz 2,14.0,20,2026-11-22`

export function FacultyOverview({ data, onInspectStudent, onNavigate, onRefresh }) {
  const { metrics, attendance_trends, subject_analytics, priority_students } = data
  const [reviewLoading, setReviewLoading] = useState(false)
  const [reviewResult, setReviewResult] = useState(null)
  const [reviewError, setReviewError] = useState(null)
  const [showTrace, setShowTrace] = useState(false)

  const handleRunReview = async () => {
    setReviewLoading(true)
    setReviewError(null)
    try {
      const res = await api.runAcademicReview({ threshold: 75, include_moderate: true })
      setReviewResult(res)
      if (onRefresh) onRefresh()
    } catch (err) {
      setReviewError(err.message)
    } finally {
      setReviewLoading(false)
    }
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-[28px] font-semibold tracking-tight text-[#192820] dark:text-[#EDF1EE]">
            Teaching workspace
          </h1>
          <p className="mt-1.5 text-sm text-muted">
            {metrics.total_students ? 'Showing only your assigned mentees.' : 'No mentees yet. Ask an administrator to assign students.'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => onNavigate('directory')}
            className="btn-secondary"
          >
            Student records
          </button>
          <button
            type="button"
            onClick={handleRunReview}
            disabled={reviewLoading || !metrics.total_students}
            className="btn-primary"
          >
            {reviewLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            Review students
          </button>
        </div>
      </div>

      {/* Academic Review Outcome Banner + Real Multi-Agent Execution Trace */}
      {(reviewError || reviewResult) && (
        <div className="panel p-5 space-y-3 border-[#DDE9E1] bg-[#DDE9E1]/25 dark:border-[#245C47]/45 dark:bg-[#245C47]/15">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-sm font-semibold text-[#192820] dark:text-[#EDF1EE]">
                {reviewError ? 'Academic review failed' : 'Academic review completed'}
              </p>
              {reviewResult && (
                <p className="mt-0.5 text-xs text-[#475569] dark:text-[#B1BCB7]">
                  Reviewed {reviewResult.reviewed_students} students in {reviewResult.total_duration_ms} ms —{' '}
                  {reviewResult.high_support_count} High Support, {reviewResult.moderate_support_count} Moderate Support,{' '}
                  {reviewResult.on_track_count} On Track. Drafted {reviewResult.created_count} new plan(s) awaiting faculty approval.
                </p>
              )}
              {reviewError && <p className="mt-0.5 text-xs text-[#9B3A3A]">{reviewError}</p>}
            </div>
            {reviewResult && (
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => setShowTrace((v) => !v)}
                  className="inline-flex items-center gap-1 text-xs font-medium text-[#245C47] hover:underline dark:text-[#9CC5B3]"
                >
                  {showTrace ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                  Execution trace
                </button>
                <button
                  type="button"
                  onClick={() => onNavigate('interventions')}
                  className="inline-flex items-center gap-1 text-xs font-medium text-[#245C47] hover:underline dark:text-[#9CC5B3]"
                >
                  Review plans
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
            )}
          </div>

          {showTrace && reviewResult?.events?.length > 0 && (
            <div className="divide-y divide-[#E5E7EB] rounded-md border border-[#E5E7EB] bg-white dark:divide-[#26302B] dark:border-[#26302B] dark:bg-[#131916]">
              {reviewResult.events.map((ev) => (
                <div key={ev.step} className="flex items-start justify-between gap-4 px-3.5 py-2.5 text-xs">
                  <div className="min-w-0">
                    <p className="font-medium text-[#192820] dark:text-[#EDF1EE]">
                      {ev.step}. {ev.agent}{' '}
                      <span className="font-mono font-normal text-muted">({ev.tool})</span>
                    </p>
                    <p className="mt-0.5 text-muted">{ev.summary}</p>
                  </div>
                  <span className="text-[11px] text-muted tabular shrink-0">{ev.duration_ms} ms</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Compact KPI Row */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiStat label="Enrolled students" value={metrics.total_students} caption={`${metrics.on_track_count} on track`} />
        <KpiStat
          label="Requiring attention"
          value={metrics.high_support_count}
          caption={`${metrics.moderate_support_count} on advisory watch`}
        />
        <KpiStat label="Class attendance avg" value={`${metrics.average_attendance}%`} caption="Minimum target 75%" />
        <KpiStat label="Class assessment avg" value={`${metrics.average_marks}%`} caption="Across 5 core subjects" />
      </div>

      {/* Students Requiring Attention Table */}
      <section className="space-y-4">
        <SectionHeader
          title="Students requiring attention"
          description="Ranked strictly by objective attendance and assessment indicators. Faculty approval required before outreach."
        />
        <div className="panel overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[700px]">
              <thead className="border-b border-[#E5E7EB] bg-[#F7F8FA] dark:border-[#26302B] dark:bg-[#131916]">
                <tr>
                  <th className="table-th">Student</th>
                  <th className="table-th">Section</th>
                  <th className="table-th text-right">Attendance</th>
                  <th className="table-th text-right">Marks avg</th>
                  <th className="table-th">Status</th>
                  <th className="table-th text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
                {priority_students.map((s) => (
                  <tr key={s.id} className="hover:bg-[#F7F8FA]/70 dark:hover:bg-[#1D2521]">
                    <td className="table-td">
                      <p className="font-medium">{s.name}</p>
                      <p className="text-xs text-muted">{s.id} · {s.advisor}</p>
                    </td>
                    <td className="table-td text-muted">{s.section}</td>
                    <td className="table-td text-right tabular font-medium">{s.overall_attendance}%</td>
                    <td className="table-td text-right tabular text-muted">{s.overall_marks}%</td>
                    <td className="table-td">
                      {s.risk_level && <StatusDot tone={riskTone(s.risk_level)} label={s.risk_level} />}
                    </td>
                    <td className="table-td text-right">
                      <button
                        type="button"
                        onClick={() => onInspectStudent(s.id)}
                        className="text-xs font-medium text-[#245C47] hover:underline dark:text-[#9CC5B3]"
                      >
                        Review profile
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* Trends Charts */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="panel p-6">
          <SectionHeader title="Class attendance trend" description="Weekly average across your mentees" />
          <div className="mt-5 h-[250px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={attendance_trends} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" vertical={false} />
                <XAxis dataKey="week_label" axisLine={false} tickLine={false} tick={{ fontSize: 12, fill: '#64748B' }} />
                <YAxis domain={[60, 100]} axisLine={false} tickLine={false} tick={{ fontSize: 12, fill: '#64748B' }} tickFormatter={(v) => `${v}%`} />
                <Tooltip contentStyle={chartTooltipStyle()} />
                <ReferenceLine y={75} stroke="#9A6B1E" strokeDasharray="4 4" />
                <Line type="monotone" dataKey="overall_avg" name="Overall avg %" stroke="#245C47" strokeWidth={2.25} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="panel p-6">
          <SectionHeader title="Subject performance & attendance" description="Cohort averages by course" />
          <div className="mt-5 h-[250px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={subject_analytics} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" vertical={false} />
                <XAxis dataKey="code" axisLine={false} tickLine={false} tick={{ fontSize: 12, fill: '#64748B' }} />
                <YAxis domain={[0, 100]} axisLine={false} tickLine={false} tick={{ fontSize: 12, fill: '#64748B' }} tickFormatter={(v) => `${v}%`} />
                <Tooltip contentStyle={chartTooltipStyle()} />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Bar dataKey="avg_attendance" name="Attendance %" fill="#245C47" radius={[4, 4, 0, 0]} />
                <Bar dataKey="avg_marks" name="Marks %" fill="#9CB3A6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  )
}

function CsvImportDrawer({ open, onClose, onCommitted }) {
  const [recordType, setRecordType] = useState('attendance')
  const [csvText, setCsvText] = useState('')
  const [preview, setPreview] = useState(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)

  if (!open) return null

  const handleFile = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    const text = await file.text()
    setCsvText(text)
    setPreview(null)
    setMsg(null)
  }

  const handlePreview = async () => {
    setBusy(true)
    setMsg(null)
    try {
      const res = await api.previewCsvImport(recordType, csvText)
      setPreview(res)
    } catch (err) {
      setPreview(null)
      setMsg({ ok: false, text: err.message })
    } finally {
      setBusy(false)
    }
  }

  const handleConfirm = async () => {
    setBusy(true)
    setMsg(null)
    try {
      const res = await api.confirmCsvImport(recordType, csvText)
      setMsg({ ok: true, text: `Saved ${res.imported_count} ${res.record_type} record(s) to SQLite.` })
      setPreview(null)
      onCommitted()
    } catch (err) {
      setMsg({ ok: false, text: err.message })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="fixed inset-0 bg-[#192820]/20 dark:bg-black/45" onClick={onClose} />
      <aside className="relative z-10 flex h-full w-full max-w-[560px] flex-col border-l border-[#E5E7EB] bg-white shadow-xl dark:border-[#26302B] dark:bg-[#171E1B]">
        <div className="flex items-center justify-between border-b border-[#E5E7EB] px-6 py-4 dark:border-[#26302B]">
          <div>
            <h2 className="text-base font-semibold text-[#192820] dark:text-[#EDF1EE]">Import CSV records</h2>
            <p className="text-xs text-muted">Validate and preview rows before saving to the database.</p>
          </div>
          <button type="button" onClick={onClose} className="btn-ghost p-1.5">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex rounded-md border border-[#DCE0E5] p-0.5 dark:border-[#2E3A34]">
              <button
                type="button"
                onClick={() => { setRecordType('attendance'); setPreview(null); setMsg(null) }}
                className={`rounded px-3 py-1.5 text-xs font-medium ${recordType === 'attendance' ? 'bg-[#245C47] text-white' : 'text-muted'}`}
              >
                Attendance
              </button>
              <button
                type="button"
                onClick={() => { setRecordType('marks'); setPreview(null); setMsg(null) }}
                className={`rounded px-3 py-1.5 text-xs font-medium ${recordType === 'marks' ? 'bg-[#245C47] text-white' : 'text-muted'}`}
              >
                Exam marks
              </button>
            </div>
            <button
              type="button"
              onClick={() => {
                setCsvText(recordType === 'attendance' ? SAMPLE_ATTENDANCE_CSV : SAMPLE_MARKS_CSV)
                setPreview(null)
                setMsg(null)
              }}
              className="text-xs font-medium text-[#245C47] hover:underline dark:text-[#9CC5B3]"
            >
              Load sample CSV
            </button>
          </div>

          <input type="file" accept=".csv,text/csv" onChange={handleFile} className="field w-full text-xs" />

          <div>
            <label className="block text-xs font-medium text-muted mb-1.5">CSV content</label>
            <textarea
              rows={6}
              value={csvText}
              onChange={(e) => { setCsvText(e.target.value); setPreview(null) }}
              placeholder={
                recordType === 'attendance'
                  ? 'student_id,subject_code,attended_lectures,conducted_lectures,cancelled_lectures,remaining_lectures'
                  : 'student_id,subject_code,exam_name,score,max_score,exam_date'
              }
              className="field w-full font-mono text-xs"
            />
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handlePreview}
              disabled={busy || !csvText.trim()}
              className="btn-secondary"
            >
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              Validate &amp; preview
            </button>
            {preview?.can_import && (
              <button type="button" onClick={handleConfirm} disabled={busy} className="btn-primary">
                <Check className="h-4 w-4" />
                Confirm &amp; save ({preview.valid_count})
              </button>
            )}
          </div>

          {msg && (
            <div className={`rounded-md border px-3.5 py-2.5 text-xs ${msg.ok ? 'border-[#DDE9E1] bg-[#DDE9E1]/40 text-[#245C47]' : 'border-[#EBCBCB] bg-[#FBEFEF] text-[#9B3A3A]'}`}>
              {msg.text}
            </div>
          )}

          {preview && (
            <div className="space-y-4">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-[#192820] dark:text-[#EDF1EE]">
                  Validation summary: {preview.valid_count} valid, {preview.error_count} error(s)
                </span>
                <StatusDot
                  tone={preview.can_import ? 'ok' : 'danger'}
                  label={preview.can_import ? 'Ready to import' : 'Fix errors first'}
                />
              </div>

              {preview.errors.length > 0 && (
                <div className="rounded-md border border-[#EBCBCB] bg-[#FBEFEF] p-3 text-xs text-[#9B3A3A] space-y-1">
                  {preview.errors.map((err, i) => (
                    <p key={i}><strong>Row {err.row}:</strong> {err.errors.join(' ')}</p>
                  ))}
                </div>
              )}

              {preview.preview.length > 0 && (
                <div className="panel overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead className="border-b border-[#E5E7EB] bg-[#F7F8FA] dark:border-[#26302B] dark:bg-[#131916]">
                      <tr>
                        <th className="table-th py-2">Row</th>
                        <th className="table-th py-2">Student</th>
                        <th className="table-th py-2">Subject</th>
                        <th className="table-th py-2 text-right">Values</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
                      {preview.preview.map((r) => (
                        <tr key={r.row}>
                          <td className="px-4 py-2 tabular text-muted">{r.row}</td>
                          <td className="px-4 py-2 font-mono">{r.student_id}</td>
                          <td className="px-4 py-2">{r.subject_code}</td>
                          <td className="px-4 py-2 text-right tabular">
                            {recordType === 'attendance'
                              ? `${r.attended_lectures}/${r.conducted_lectures}`
                              : `${r.exam_name}: ${r.score}/${r.max_score}`}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      </aside>
    </div>
  )
}

export function FacultyDirectoryView({ students, onRefreshOverview }) {
  const [search, setSearch] = useState('')
  const [sectionFilter, setSectionFilter] = useState('all')
  const [riskFilter, setRiskFilter] = useState('all')
  const [selectedProfile, setSelectedProfile] = useState(null)
  const [profileLoading, setProfileLoading] = useState(false)
  const [genLoading, setGenLoading] = useState(false)
  const [generatedReport, setGeneratedReport] = useState(null)
  const [csvOpen, setCsvOpen] = useState(false)

  const filtered = students.filter((s) => {
    const q = search.trim().toLowerCase()
    if (q && !s.name.toLowerCase().includes(q) && !s.id.toLowerCase().includes(q) && !s.advisor.toLowerCase().includes(q)) {
      return false
    }
    if (sectionFilter !== 'all' && s.section !== sectionFilter) return false
    if (riskFilter !== 'all' && s.risk_level !== riskFilter) return false
    return true
  })

  const openStudent = async (id) => {
    setProfileLoading(true)
    setGeneratedReport(null)
    try {
      const d = await api.studentDashboard(id)
      setSelectedProfile(d)
    } finally {
      setProfileLoading(false)
    }
  }

  const handleGenerateReport = async (id) => {
    setGenLoading(true)
    try {
      const res = await api.generateIntervention(id)
      setGeneratedReport(res.report)
      onRefreshOverview()
    } finally {
      setGenLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-[28px] font-semibold tracking-tight text-[#192820] dark:text-[#EDF1EE]">
            Student records
          </h1>
          <p className="mt-1.5 text-sm text-muted">
            Search student profiles, import attendance or exam CSVs, and create intervention plans.
          </p>
        </div>
        <button type="button" onClick={() => setCsvOpen(true)} className="btn-secondary self-start sm:self-auto">
          <Upload className="h-4 w-4 text-muted" />
          Import CSV
        </button>
      </div>

      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by student name, ID, or advisor…"
            className="field w-full pl-9"
          />
        </div>
        <select value={sectionFilter} onChange={(e) => setSectionFilter(e.target.value)} className="field">
          <option value="all">All sections</option>
          <option value="A">Section A</option>
          <option value="B">Section B</option>
        </select>
        <select value={riskFilter} onChange={(e) => setRiskFilter(e.target.value)} className="field">
          <option value="all">All statuses</option>
          <option value="High Support Needed">High Support Needed</option>
          <option value="Moderate Support">Moderate Support</option>
          <option value="On Track">On Track</option>
        </select>
      </div>

      <div className="panel overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[740px]">
            <thead className="border-b border-[#E5E7EB] bg-[#F7F8FA] dark:border-[#26302B] dark:bg-[#131916]">
              <tr>
                <th className="table-th">Student</th>
                <th className="table-th">Sec</th>
                <th className="table-th text-right">Attendance</th>
                <th className="table-th text-right">Marks avg</th>
                <th className="table-th text-right">Below 75%</th>
                <th className="table-th">Status</th>
                <th className="table-th text-right">Profile</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
              {filtered.map((s) => (
                <tr key={s.id} className="hover:bg-[#F7F8FA]/70 dark:hover:bg-[#1D2521]">
                  <td className="table-td">
                    <p className="font-medium">{s.name}</p>
                    <p className="text-xs text-muted">{s.id} · {s.advisor}</p>
                  </td>
                  <td className="table-td text-muted">{s.section}</td>
                  <td className="table-td text-right tabular font-medium">{s.overall_attendance}%</td>
                  <td className="table-td text-right tabular text-muted">{s.overall_marks}%</td>
                  <td className="table-td text-right tabular text-muted">{s.subjects_below_75}</td>
                  <td className="table-td">{s.risk_level && <StatusDot tone={riskTone(s.risk_level)} label={s.risk_level} />}</td>
                  <td className="table-td text-right">
                    <button
                      type="button"
                      onClick={() => openStudent(s.id)}
                      className="text-xs font-medium text-[#245C47] hover:underline dark:text-[#9CC5B3]"
                    >
                      Open profile
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Slide-over Student Profile Drawer */}
      {(profileLoading || selectedProfile) && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div
            className="fixed inset-0 bg-[#192820]/20 dark:bg-black/45"
            onClick={() => { setSelectedProfile(null); setGeneratedReport(null) }}
          />
          <div className="relative z-10 h-full w-full max-w-[520px] overflow-y-auto border-l border-[#E5E7EB] bg-white p-6 shadow-xl dark:border-[#26302B] dark:bg-[#171E1B]">
            {profileLoading ? (
              <div className="flex h-64 items-center justify-center gap-2 text-sm text-muted">
                <Loader2 className="h-4 w-4 animate-spin" /> Loading student profile…
              </div>
            ) : (
              <div className="space-y-6">
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <h2 className="text-xl font-semibold tracking-tight text-[#192820] dark:text-[#EDF1EE]">
                      {selectedProfile.profile.name}
                    </h2>
                    <p className="mt-0.5 text-xs text-muted">
                      {selectedProfile.profile.id} · Section {selectedProfile.profile.section} · CGPA {selectedProfile.profile.cgpa}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => { setSelectedProfile(null); setGeneratedReport(null) }}
                    className="btn-ghost p-1.5"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>

                <div className="grid grid-cols-3 gap-3 border-y border-[#E5E7EB] py-4 dark:border-[#26302B]">
                  <div>
                    <p className="text-xs text-muted">Attendance</p>
                    <p className="mt-1 text-xl font-semibold tabular">{selectedProfile.attendance.overall.percentage}%</p>
                  </div>
                  <div>
                    <p className="text-xs text-muted">Marks avg</p>
                    <p className="mt-1 text-xl font-semibold tabular">{selectedProfile.marks.overall_percentage}%</p>
                  </div>
                  {selectedProfile.risk && <div>
                    <p className="text-xs text-muted">Support index</p>
                    <p className="mt-1 text-xl font-semibold tabular">{selectedProfile.risk.risk_score}/100</p>
                  </div>}
                </div>

                {selectedProfile.risk?.factors?.length > 0 && (
                  <div className="space-y-2">
                    <h3 className="text-xs font-medium uppercase tracking-[0.06em] text-muted">
                      Objective contributing factors
                    </h3>
                    <div className="space-y-2">
                      {selectedProfile.risk.factors.map((f, i) => (
                        <div key={i} className="panel-subtle p-3 text-xs leading-relaxed">
                          <p className="font-medium text-[#192820] dark:text-[#EDF1EE]">{f.factor}</p>
                          <p className="mt-0.5 text-muted">{f.detail}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {selectedProfile.risk && <div className="flex items-center justify-between gap-3 pt-2">
                  <span className="text-xs text-muted">Created as Pending Review for faculty approval.</span>
                  <button
                    type="button"
                    onClick={() => handleGenerateReport(selectedProfile.profile.id)}
                    disabled={genLoading}
                    className="btn-primary"
                  >
                    {genLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                    Draft intervention plan
                  </button>
                </div>}

                {generatedReport && (
                  <div className="space-y-3 rounded-lg border border-[#DDE9E1] bg-[#DDE9E1]/30 p-4 text-sm dark:border-[#245C47]/50 dark:bg-[#245C47]/15">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-[#245C47] dark:text-[#9CC5B3]">
                        {generatedReport.id} · Pending Review
                      </span>
                      <a
                        href={`/api/interventions/${generatedReport.id}/download`}
                        className="inline-flex items-center gap-1 text-xs font-medium text-[#245C47] hover:underline dark:text-[#9CC5B3]"
                      >
                        <Download className="h-3.5 w-3.5" />
                        Download
                      </a>
                    </div>
                    <p className="whitespace-pre-wrap text-xs leading-relaxed text-[#192820] dark:text-[#EDF1EE]">
                      {generatedReport.summary}
                    </p>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      <CsvImportDrawer
        open={csvOpen}
        onClose={() => setCsvOpen(false)}
        onCommitted={onRefreshOverview}
      />
    </div>
  )
}

export function FacultyInterventionsView({ interventions, onRefresh }) {
  const [statusFilter, setStatusFilter] = useState('all')
  const [editingId, setEditingId] = useState(null)
  const [draftSummary, setDraftSummary] = useState('')
  const [draftNotes, setDraftNotes] = useState('')
  const [draftFollowUp, setDraftFollowUp] = useState('')
  const [savingId, setSavingId] = useState(null)

  const filtered = interventions.filter((i) => statusFilter === 'all' || i.status === statusFilter)

  const startEdit = (item) => {
    setEditingId(item.id)
    setDraftSummary(item.summary || '')
    setDraftNotes(item.faculty_notes || item.report?.faculty_notes || '')
    setDraftFollowUp(item.follow_up_date || item.report?.follow_up_date || '')
  }

  const saveUpdate = async (id, patch) => {
    setSavingId(id)
    try {
      await api.updateIntervention(id, patch)
      setEditingId(null)
      if (onRefresh) onRefresh()
    } finally {
      setSavingId(null)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-[28px] font-semibold tracking-tight text-[#192820] dark:text-[#EDF1EE]">
            Intervention plans
          </h1>
          <p className="mt-1.5 text-sm text-muted">
            Review, edit, approve, and track academic support plans. No plan is issued without faculty approval.
          </p>
        </div>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="field self-start sm:self-auto"
        >
          <option value="all">All statuses</option>
          <option value="Pending Review">Pending Review</option>
          <option value="In Progress">In Progress</option>
          <option value="Resolved">Resolved</option>
        </select>
      </div>

      {filtered.length === 0 ? (
        <div className="panel p-12 text-center">
          <FileText className="mx-auto h-7 w-7 text-muted mb-2" />
          <p className="text-sm font-medium text-[#192820] dark:text-[#EDF1EE]">No intervention plans match this view</p>
          <p className="mt-1 text-xs text-muted">
            Click &ldquo;Review students&rdquo; from Teaching workspace to draft evidence-based plans.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {filtered.map((item) => {
            const report = item.report || {}
            const isEditing = editingId === item.id
            const followUp = item.follow_up_date || report.follow_up_date
            const citations = report.citations || []

            return (
              <div key={item.id} className="panel p-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <span className="text-base font-semibold text-[#192820] dark:text-[#EDF1EE]">
                        {item.student_name}
                      </span>
                      <StatusDot tone={interventionStatusTone(item.status)} label={item.status} />
                      <StatusDot tone={riskTone(item.risk_level)} label={item.risk_level} />
                    </div>
                    <p className="text-xs text-muted tabular">
                      {item.id} · {item.student_id} · Follow-up: {followUp || 'Not set'}
                      {item.approved_by ? ` · Approved by ${item.approved_by}` : ''}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <a
                      href={`/api/interventions/${item.id}/download`}
                      className="btn-secondary py-1.5 px-2.5 text-xs"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download
                    </a>
                    {!isEditing && (
                      <button
                        type="button"
                        onClick={() => startEdit(item)}
                        className="btn-secondary py-1.5 px-2.5 text-xs"
                      >
                        Edit
                      </button>
                    )}
                    {item.status === 'Pending Review' && (
                      <button
                        type="button"
                        disabled={savingId === item.id}
                        onClick={() => saveUpdate(item.id, { status: 'In Progress', approved_by: 'Faculty Advisor' })}
                        className="btn-primary py-1.5 px-3 text-xs"
                      >
                        Approve &amp; start
                      </button>
                    )}
                    {item.status === 'In Progress' && (
                      <button
                        type="button"
                        disabled={savingId === item.id}
                        onClick={() => saveUpdate(item.id, { status: 'Resolved' })}
                        className="btn-primary py-1.5 px-3 text-xs"
                      >
                        Mark resolved
                      </button>
                    )}
                  </div>
                </div>

                {isEditing ? (
                  <div className="space-y-3 rounded-md border border-[#E5E7EB] bg-[#F7F8FA] p-4 dark:border-[#26302B] dark:bg-[#131916]">
                    <div>
                      <label className="block text-xs font-medium text-muted mb-1">Summary</label>
                      <textarea
                        rows={3}
                        value={draftSummary}
                        onChange={(e) => setDraftSummary(e.target.value)}
                        className="field w-full text-xs"
                      />
                    </div>
                    <div className="grid gap-3 md:grid-cols-2">
                      <div>
                        <label className="block text-xs font-medium text-muted mb-1">Follow-up date</label>
                        <input
                          type="date"
                          value={draftFollowUp}
                          onChange={(e) => setDraftFollowUp(e.target.value)}
                          className="field w-full text-xs tabular"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-medium text-muted mb-1">Faculty notes</label>
                        <input
                          type="text"
                          value={draftNotes}
                          onChange={(e) => setDraftNotes(e.target.value)}
                          placeholder="Add advising notes or adjustments…"
                          className="field w-full text-xs"
                        />
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        disabled={savingId === item.id}
                        onClick={() =>
                          saveUpdate(item.id, {
                            summary: draftSummary,
                            faculty_notes: draftNotes,
                            follow_up_date: draftFollowUp,
                          })
                        }
                        className="btn-primary py-1.5 text-xs"
                      >
                        Save changes
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="btn-secondary py-1.5 text-xs"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    <p className="text-sm leading-relaxed text-[#475569] dark:text-[#B1BCB7] whitespace-pre-wrap">
                      {item.summary}
                    </p>
                    {(item.faculty_notes || report.faculty_notes) && (
                      <p className="text-xs text-[#192820] dark:text-[#EDF1EE] border-l-2 border-[#245C47] pl-3">
                        <strong>Faculty note:</strong> {item.faculty_notes || report.faculty_notes}
                      </p>
                    )}
                  </>
                )}

                {!!report.action_plan?.length && <div className="text-sm space-y-2">
                  <strong>Current actions</strong>
                  {report.action_plan.map((a,i)=><p key={i}>{a.owner} &middot; {a.action}</p>)}
                </div>}
                {!!report.prior_references?.length && <details className="text-sm">
                  <summary className="cursor-pointer font-medium">Earlier plans and mentor notes</summary>
                  {report.prior_references.map(ref=><p className="mt-2" key={ref.id}>{ref.date} &middot; {ref.id} ({ref.status}) &mdash; {ref.excerpt}</p>)}
                </details>}
                {report.measurable_targets?.length > 0 && (
                  <div className="space-y-1 border-t border-[#E5E7EB] pt-3 dark:border-[#26302B]">
                    <p className="text-[11px] font-medium uppercase tracking-[0.06em] text-muted">
                      Measurable targets
                    </p>
                    <ul className="space-y-1 text-xs text-[#475569] dark:text-[#B1BCB7]">
                      {report.measurable_targets.map((t, idx) => (
                        <li key={idx}>• {t}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {citations.length > 0 && (
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted border-t border-[#E5E7EB] pt-2.5 dark:border-[#26302B]">
                    <span className="font-medium text-[#192820] dark:text-[#EDF1EE]">Sources:</span>
                    {Array.from(new Set(citations.map((c) => c.title))).slice(0, 3).map((title) => (
                      <span key={title} className="inline-flex items-center gap-1">
                        <FileText className="h-3 w-3 text-[#245C47]" />
                        {title}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

export function PoliciesRAGView({ canManage, policies, onReload }) {
  const [file, setFile] = useState(null)
  const [title, setTitle] = useState('')
  const [category, setCategory] = useState('Attendance Policy')
  const [uploading, setUploading] = useState(false)
  const [uploadMsg, setUploadMsg] = useState(null)
  const [searchQ, setSearchQ] = useState('')
  const [searchRes, setSearchRes] = useState(null)
  const [searching, setSearching] = useState(false)

  const handleUpload = async (e) => {
    e.preventDefault()
    if (!file) return
    setUploading(true)
    setUploadMsg(null)
    try {
      const fd = new FormData()
      fd.append('file', file)
      if (title.trim()) fd.append('title', title.trim())
      fd.append('category', category)
      const res = await api.uploadPolicy(fd)
      setUploadMsg({ ok: true, text: `Added "${res.policy.title}" (${res.policy.chunk_count} sections indexed).` })
      setFile(null)
      setTitle('')
      onReload()
    } catch (err) {
      setUploadMsg({ ok: false, text: err.message })
    } finally {
      setUploading(false)
    }
  }

  const handleDelete = async (id) => {
    await api.deletePolicy(id)
    onReload()
  }

  const handleSearch = async (e) => {
    e.preventDefault()
    if (!searchQ.trim()) return
    setSearching(true)
    try {
      const res = await api.searchPolicies(searchQ.trim(), 4)
      setSearchRes(res)
    } finally {
      setSearching(false)
    }
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-[28px] font-semibold tracking-tight text-[#192820] dark:text-[#EDF1EE]">
          Academic policies
        </h1>
        <p className="mt-1.5 text-sm text-muted">
          Manage reference documents, guidelines, and syllabi used for grounded academic answers.
        </p>
      </div>

      {canManage && <form onSubmit={handleUpload} className="panel p-6 space-y-4">
        <div className="flex items-center gap-2">
          <Upload className="h-4 w-4 text-[#245C47]" />
          <h2 className="text-sm font-semibold text-[#192820] dark:text-[#EDF1EE]">Upload document</h2>
        </div>
        <div className="grid gap-3 md:grid-cols-3">
          <input type="file" accept=".pdf,.txt" onChange={(e) => setFile(e.target.files?.[0] || null)} className="field text-xs" />
          <input type="text" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Title (optional)" className="field" />
          <select value={category} onChange={(e) => setCategory(e.target.value)} className="field">
            <option>Attendance Policy</option>
            <option>Academic Support</option>
            <option>Syllabus</option><option>Course material</option>
            <option>Examination Rules</option>
          </select>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-xs text-muted">Shared with all signed-in users. Never upload student records or private notes. PDF or TXT up to 10 MB.</span>
          <button type="submit" disabled={!file || uploading} className="btn-primary">
            {uploading ? 'Indexing…' : 'Upload document'}
          </button>
        </div>
        {uploadMsg && (
          <p className={`text-xs ${uploadMsg.ok ? 'text-[#245C47]' : 'text-[#9B3A3A]'}`}>{uploadMsg.text}</p>
        )}
      </form>}

      <div className="panel overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[600px]">
            <thead className="border-b border-[#E5E7EB] bg-[#F7F8FA] dark:border-[#26302B] dark:bg-[#131916]">
              <tr>
                <th className="table-th">Document</th>
                <th className="table-th">Category</th>
                <th className="table-th text-right">Sections</th>
                <th className="table-th text-right">Size</th>
                <th className="table-th text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
              {policies.map((p) => (
                <tr key={p.id} className="hover:bg-[#F7F8FA]/70 dark:hover:bg-[#1D2521]">
                  <td className="table-td font-medium">
                    {p.title}
                    {p.is_demo ? <span className="ml-2 text-xs font-normal text-muted">Demo</span> : null}
                  </td>
                  <td className="table-td text-muted">{p.category}</td>
                  <td className="table-td text-right tabular text-muted">{p.chunk_count}</td>
                  <td className="table-td text-right tabular text-muted">{(p.file_size / 1024).toFixed(1)} KB</td>
                  <td className="table-td text-right">
                    {canManage && <button
                      type="button"
                      onClick={() => handleDelete(p.id)}
                      className="btn-ghost p-1.5 text-muted hover:text-[#9B3A3A]"
                      title="Delete document"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="panel p-6 space-y-4">
        <SectionHeader title="Search reference documents" description="Verify how policy passages match a question." />
        <form onSubmit={handleSearch} className="flex gap-2">
          <input
            value={searchQ}
            onChange={(e) => setSearchQ(e.target.value)}
            placeholder="Search condonation rules, exam eligibility, or syllabus topics…"
            className="field flex-1"
          />
          <button type="submit" disabled={searching} className="btn-secondary">
            {searching ? 'Searching…' : 'Search'}
          </button>
        </form>
        {searchRes && (
          <div className="space-y-2.5">
            {!searchRes.available && <p className="text-xs text-[#9A6B1E]">{searchRes.error}</p>}
            {searchRes.documents?.map((d, i) => (
              <div key={i} className="panel-subtle p-3.5 text-xs space-y-1">
                <p className="font-semibold text-[#192820] dark:text-[#EDF1EE]">{d.source}</p>
                <p className="text-muted leading-relaxed">{d.content}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
