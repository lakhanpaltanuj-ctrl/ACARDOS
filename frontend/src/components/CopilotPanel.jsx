import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {
  ArrowUp,
  ChevronDown,
  ChevronRight,
  FileText,
  Loader2,
  RotateCcw,
  Square,
  X,
} from 'lucide-react'

const STUDENT_SUGGESTIONS = [
  'How many lectures can I miss while staying above 75%?',
  'Can I take leave on Friday?',
  'Suggest study habits for my weaker subjects.',
  'What is the condonation policy for attendance below 75%?',
]

const FACULTY_SUGGESTIONS = [
  'Summarize academic support priorities for this student',
  'Create a detailed intervention plan with measurable steps',
  'What does the attendance condonation policy state?',
]

function MarkdownBody({ content }) {
  return (
    <div className="acados-md text-sm leading-relaxed text-[#192820] dark:text-[#EDF1EE]">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          h1: ({ children }) => <h3 className="mt-3 mb-1.5 text-sm font-semibold first:mt-0">{children}</h3>,
          h2: ({ children }) => <h3 className="mt-3 mb-1.5 text-sm font-semibold first:mt-0">{children}</h3>,
          h3: ({ children }) => <h4 className="mt-2.5 mb-1 text-[13px] font-semibold first:mt-0">{children}</h4>,
          p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
          ul: ({ children }) => <ul className="mb-2 ml-4 list-disc space-y-1 last:mb-0">{children}</ul>,
          ol: ({ children }) => <ol className="mb-2 ml-4 list-decimal space-y-1 last:mb-0">{children}</ol>,
          li: ({ children }) => <li className="leading-relaxed">{children}</li>,
          strong: ({ children }) => <strong className="font-semibold text-[#192820] dark:text-white">{children}</strong>,
          code: ({ children }) => (
            <code className="rounded bg-[#F1F5F9] px-1 py-0.5 font-mono text-[12px] text-[#245C47] dark:bg-[#222C27] dark:text-[#9CC5B3]">
              {children}
            </code>
          ),
          blockquote: ({ children }) => (
            <blockquote className="my-2 border-l-2 border-[#245C47] pl-3 text-xs text-muted">{children}</blockquote>
          ),
          table: ({ children }) => (
            <div className="my-2.5 overflow-x-auto rounded-md border border-[#E5E7EB] dark:border-[#26302B]">
              <table className="w-full text-xs border-collapse">{children}</table>
            </div>
          ),
          thead: ({ children }) => (
            <thead className="bg-[#F7F8FA] dark:bg-[#1A221E] text-left">{children}</thead>
          ),
          th: ({ children }) => (
            <th className="border-b border-[#E5E7EB] px-2.5 py-1.5 font-semibold text-[#192820] dark:border-[#26302B] dark:text-[#EDF1EE] whitespace-nowrap">
              {children}
            </th>
          ),
          td: ({ children }) => (
            <td className="border-b border-[#E5E7EB]/60 px-2.5 py-1.5 tabular dark:border-[#26302B]/60">
              {children}
            </td>
          ),
          a: ({ href, children }) => (
            <a
              href={href}
              target="_blank"
              rel="noreferrer"
              className="text-[#245C47] underline hover:opacity-80 dark:text-[#9CC5B3]"
            >
              {children}
            </a>
          ),
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  )
}

function StructuredResultCards({ data }) {
  if (!data) return null
  const att = data.attendance_snapshot
  const prio = data.priority_subjects || []
  const sim = data.leave_simulation

  if (!att && prio.length === 0 && !sim) return null

  return (
    <div className="mb-3 space-y-2">
      {att && (
        <div className="rounded-md border border-[#E5E7EB] bg-[#F7F8FA] p-2.5 text-xs dark:border-[#26302B] dark:bg-[#131916]">
          <div className="flex items-center justify-between gap-2">
            <span className="font-medium text-[#192820] dark:text-[#EDF1EE]">
              Attendance snapshot
            </span>
            <span className="font-semibold tabular text-[#192820] dark:text-[#EDF1EE]">
              {att.current_percentage}% ({att.attended_lectures}/{att.conducted_lectures})
            </span>
          </div>
          <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-muted tabular">
            <span>Target: {att.comparison} {att.effective_threshold}%</span>
            <span>Immediate safe: {att.immediate_safe_absences}</span>
            {att.period_max_absences != null && <span>Week max: {att.period_max_absences}</span>}
            <span>Remaining: {att.remaining_lectures}</span>
          </div>
          {!att.attainable && att.max_possible_percentage != null && (
            <p className="mt-1.5 rounded bg-[#FBEFEF] px-2 py-1 text-[11px] text-[#9B3A3A] dark:bg-[#2E1A1A] dark:text-[#E19898]">
              Target unattainable this semester (needs {att.lectures_needed}, {att.remaining_lectures} left — max achievable: {att.max_possible_percentage}%).
            </p>
          )}
        </div>
      )}

      {sim && (
        <div
          className={`rounded-md border p-2.5 text-xs ${
            sim.safe_to_take
              ? 'border-[#DDE9E1] bg-[#DDE9E1]/35 text-[#245C47] dark:border-[#245C47]/45 dark:bg-[#245C47]/15 dark:text-[#9CC5B3]'
              : 'border-[#EBCBCB] bg-[#FBEFEF] text-[#9B3A3A] dark:border-[#6B3232] dark:bg-[#2A1919] dark:text-[#E19898]'
          }`}
        >
          <p className="font-medium tabular">
            Leave impact ({sim.leave_days?.join(', ')}): {sim.current_overall}% → {sim.projected_overall}%
          </p>
          <p className="mt-0.5 text-[11px] opacity-90">
            {sim.total_missed} lecture(s) missed ({sim.cancelled_excluded} cancelled excl.)
            {sim.subjects_below?.length > 0 ? ` · Below target: ${sim.subjects_below.join(', ')}` : ''}
          </p>
        </div>
      )}

      {prio.length > 0 && (
        <div className="rounded-md border border-[#E5E7EB] bg-[#F7F8FA] p-2.5 text-xs dark:border-[#26302B] dark:bg-[#131916]">
          <p className="font-medium text-[#192820] dark:text-[#EDF1EE] mb-1">Priority subjects</p>
          <div className="space-y-1">
            {prio.map((s) => (
              <div key={s.subject_code} className="flex items-center justify-between gap-2 text-[11px]">
                <span className="truncate text-[#475569] dark:text-[#B1BCB7]">{s.subject_name}</span>
                <span className="tabular font-medium text-[#192820] dark:text-[#EDF1EE] shrink-0">
                  {s.percentage}%
                  {s.lectures_needed > 0
                    ? !s.attainable
                      ? ` · max ${s.max_possible_percentage}%`
                      : ` · need ${s.lectures_needed}`
                    : ` · safe ${s.safe_absences}`}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

function ClickableCitations({ citations, retrievedDocs }) {
  const [activeIdx, setActiveIdx] = useState(null)
  if (!citations || citations.length === 0) return null

  // Deduplicate by title + chunk_index while matching excerpts from retrievedDocs
  const unique = []
  const seen = new Set()
  for (const c of citations) {
    const key = `${c.title}::${c.chunk_index}`
    if (seen.has(key)) continue
    seen.add(key)
    const match = (retrievedDocs || []).find(
      (d) => d.title === c.title && d.chunk_index === c.chunk_index
    )
    unique.push({ ...c, content: match?.content || '' })
  }

  return (
    <div className="mt-2.5 space-y-1.5 border-t border-[#E5E7EB] pt-2 dark:border-[#26302B]">
      <p className="text-[11px] font-medium uppercase tracking-[0.06em] text-muted">
        Sources
      </p>
      <div className="flex flex-wrap gap-1.5">
        {unique.slice(0, 4).map((c, idx) => (
          <button
            key={idx}
            type="button"
            onClick={() => setActiveIdx(activeIdx === idx ? null : idx)}
            className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] transition-colors ${
              activeIdx === idx
                ? 'border-[#245C47] bg-[#DDE9E1] text-[#192820] dark:bg-[#245C47]/35 dark:text-[#EDF1EE]'
                : 'border-[#DCE0E5] bg-[#F7F8FA] text-[#475569] hover:border-[#245C47] dark:border-[#2E3A34] dark:bg-[#131916] dark:text-[#B1BCB7]'
            }`}
          >
            <FileText className="h-3 w-3 text-[#245C47] dark:text-[#9CC5B3]" />
            <span>{c.title}</span>
            <span className="text-[10px] text-muted">§{c.chunk_index}</span>
          </button>
        ))}
      </div>

      {activeIdx != null && unique[activeIdx] && (
        <div className="rounded-md border border-[#E5E7EB] bg-[#F7F8FA] p-2.5 text-xs dark:border-[#26302B] dark:bg-[#131916]">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
            <span className="font-medium text-[#192820] dark:text-[#EDF1EE]">
              {unique[activeIdx].title} (chunk {unique[activeIdx].chunk_index})
            </span>
            <span className="text-[10px] text-muted">
              {unique[activeIdx].is_demo ? 'Demonstration policy · ' : ''}
              {unique[activeIdx].relevance == null ? 'Direct lookup' : 'Match '+(unique[activeIdx].relevance * 100).toFixed(0)+'%'}
            </span>
          </div>
          {unique[activeIdx].filename && (
            <p className="text-[10px] font-mono text-muted mb-1">{unique[activeIdx].filename}</p>
          )}
          <p className="text-[11px] leading-relaxed text-[#475569] dark:text-[#B1BCB7] whitespace-pre-wrap">
            {unique[activeIdx].content || 'Excerpt unavailable.'}
          </p>
        </div>
      )}
    </div>
  )
}

function ProvenanceTrace({ events, taskTier, tokenLimit }) {
  const [open, setOpen] = useState(false)
  if (!events || events.length === 0) return null

  return (
    <div className="mt-2 border-t border-[#E5E7EB] pt-2 dark:border-[#26302B]">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex items-center gap-1.5 text-xs font-medium text-[#245C47] hover:underline dark:text-[#9CC5B3]"
      >
        {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
        How this answer was generated
      </button>

      {open && (
        <div className="mt-2 space-y-2 rounded-md border border-[#E5E7EB] bg-[#F7F8FA] p-3 text-xs dark:border-[#26302B] dark:bg-[#131916]">
          {taskTier && (
            <p className="text-[11px] text-muted">
              Task profile: <span className="font-mono">{taskTier}</span> · Budget: {tokenLimit} tokens
            </p>
          )}
          {events.map((ev, idx) => (
            <div key={idx} className="space-y-0.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium text-[#192820] dark:text-[#EDF1EE]">
                  {ev.step}. {ev.agent}
                </span>
                <span className="text-[11px] text-muted tabular">{ev.duration_ms} ms</span>
              </div>
              {ev.tool && <p className="text-[11px] text-muted font-mono break-words">{ev.tool}</p>}
              <p className="text-[11px] text-[#475569] dark:text-[#B1BCB7]">{ev.summary}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export function AskAcadOSDrawer({
  role,
  studentName, students, selected, selectStudent,
  messages,
  loading,
  liveEvents,
  onSend,
  onStop,
  onRetry,
  isOpen,
  onClose,
}) {
  const [input, setInput] = useState('')
  const bottomRef = useRef(null)
  const inputRef = useRef(null)

  useEffect(() => {
    if (isOpen) setTimeout(() => inputRef.current?.focus(), 120)
  }, [isOpen])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'auto' })
  }, [messages, loading, liveEvents])

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape' && isOpen) onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [isOpen, onClose])

  const suggestions = role === 'faculty' ? FACULTY_SUGGESTIONS : STUDENT_SUGGESTIONS

  const handleSubmit = (e) => {
    e.preventDefault()
    if (!input.trim() || loading) return
    onSend(input.trim())
    setInput('')
  }

  if (!isOpen) return null

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div
        className="fixed inset-0 bg-[#192820]/20 dark:bg-black/45"
        onClick={onClose}
        aria-hidden="true"
      />

      <aside
        role="dialog"
        aria-label="Ask AcadOS"
        className="relative z-10 flex h-full w-full max-w-[460px] flex-col border-l border-[#E5E7EB] bg-white shadow-xl dark:border-[#26302B] dark:bg-[#171E1B]"
      >
        <div className="flex items-center justify-between border-b border-[#E5E7EB] px-5 py-4 dark:border-[#26302B]">
          <div>
            <h2 className="text-base font-semibold tracking-tight text-[#192820] dark:text-[#EDF1EE]">
              Ask AcadOS
            </h2>
            {role!=='student' && students?.length ? <select aria-label="Chat student" className="field mt-2 max-w-full" value={selected} disabled={loading} onChange={e=>{setInput('');selectStudent(e.target.value)}}>
                  {students.map(s=><option key={s.id} value={s.id}>{s.name} ({s.id})</option>)}
                </select> : studentName && <p className="text-xs text-muted mt-0.5">Context: {studentName}</p>}
          </div>
          <button onClick={onClose} className="btn-ghost p-1.5" aria-label="Close Ask AcadOS">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-5">
          {messages.length === 0 ? (
            <div className="space-y-6">
              <div>
                <p className="text-sm font-medium text-[#192820] dark:text-[#EDF1EE]">
                  How can I help today?
                </p>
                <p className="mt-1 text-sm text-muted leading-relaxed">
                  Ask about attendance, planned leave, study priorities, or institutional policies.
                </p>
              </div>
              <div className="space-y-2">
                <p className="text-[11px] font-medium uppercase tracking-[0.06em] text-muted">
                  Suggested questions
                </p>
                {suggestions.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => onSend(s)}
                    className="w-full rounded-md border border-[#E5E7EB] bg-[#F7F8FA] px-3.5 py-2.5 text-left text-sm text-[#192820] transition-colors hover:border-[#245C47] hover:bg-[#DDE9E1]/35 dark:border-[#26302B] dark:bg-[#131916] dark:text-[#EDF1EE]"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="space-y-5">
              {messages.map((msg, i) => (
                <div key={i} className={`flex flex-col ${msg.role === 'user' ? 'items-end' : 'items-start'}`}>
                  {msg.role === 'user' ? (
                    <div className="max-w-[85%] rounded-lg bg-[#DDE9E1] px-3.5 py-2.5 text-sm text-[#192820] dark:bg-[#245C47]/40 dark:text-[#EDF1EE]">
                      {msg.text}
                    </div>
                  ) : (
                    <div
                      className={`w-full rounded-lg border px-4 py-3 text-sm ${
                        msg.error
                          ? 'border-[#EBCBCB] bg-[#FBEFEF] text-[#9B3A3A]'
                          : 'border-[#E5E7EB] bg-white dark:border-[#26302B] dark:bg-[#131916]'
                      }`}
                    >
                      {!msg.error && <StructuredResultCards data={msg.structuredData} />}

                      {msg.stopped && <p role="status" className="mb-2 text-xs text-muted">Stopped. Any draft below is incomplete. Retrieved records and sources remain available.</p>}
                      {msg.reason==='evidence' && <p className="mb-2 text-xs text-muted">Direct records and sources. No model used.</p>}
                      {msg.fallback && <p role="status" className="mb-2 text-xs text-muted">
                        {['timeout','first_token_timeout'].includes(msg.reason) ? 'The model timed out.' : msg.reason==='unsupported_claim' ? 'Draft withheld because it contained unverified claims.' : 'No completed model answer.'} Showing tool results only.
                      </p>}
                      {msg.model && <p className="mb-2 text-xs text-muted">Generated with {msg.model}</p>}
                      {msg.text ? (
                        msg.error ? (
                          <p className="text-xs leading-relaxed">{msg.text}</p>
                        ) : (
                          msg.streaming ? <p className="whitespace-pre-wrap">{msg.text}</p> : <MarkdownBody content={msg.text} />
                        )
                      ) : msg.streaming ? (
                        <div className="flex items-center gap-2 text-xs text-muted">
                          <Loader2 className="h-3.5 w-3.5 animate-spin text-[#245C47]" />
                          {msg.generation ? `Preparing a summary with ${msg.generation.model}. Checking the draft before display.` : liveEvents?.length
                            ? liveEvents[liveEvents.length - 1].agent + '…'
                            : 'Analyzing your request…'}
                        </div>
                      ) : null}

                      {msg.truncated && (
                        <div className="mt-2.5 rounded-md border border-[#EBD8B2] bg-[#FBF5E8] px-3 py-2 text-xs text-[#9A6B1E]">
                          This response reached its output limit and may be incomplete.{' '}
                          {onRetry && (
                            <button
                              type="button"
                              onClick={() => onRetry(msg.originQuery)}
                              className="font-medium underline"
                            >
                              Retry
                            </button>
                          )}
                        </div>
                      )}

                      {(msg.error || msg.stopped || msg.fallback) && msg.originQuery && onRetry && (
                        <button
                          type="button"
                          onClick={() => onRetry(msg.originQuery)}
                          className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-[#245C47] hover:underline dark:text-[#9CC5B3]"
                        >
                          <RotateCcw className="h-3 w-3" />
                          {msg.stopped || msg.fallback ? 'Retry question' : 'Try again'}
                        </button>
                      )}

                      {!msg.error && (
                        <>
                          <ClickableCitations
                            citations={msg.citations}
                            retrievedDocs={msg.retrievedDocs}
                          />
                          <ProvenanceTrace
                            events={msg.events}
                            taskTier={msg.taskTier}
                            tokenLimit={msg.tokenLimit}
                          />
                        </>
                      )}
                    </div>
                  )}
                </div>
              ))}
              <div ref={bottomRef} />
            </div>
          )}
        </div>

        <form onSubmit={handleSubmit} className="border-t border-[#E5E7EB] p-4 dark:border-[#26302B]">
          <div className="flex items-center gap-2 rounded-md border border-[#DCE0E5] bg-white px-3 py-1.5 focus-within:border-[#245C47] focus-within:ring-2 focus-within:ring-[#245C47]/15 dark:border-[#2E3A34] dark:bg-[#131916]">
            <input
              ref={inputRef}
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask a question…"
              className="flex-1 bg-transparent py-1 text-sm text-[#192820] placeholder:text-[#94A3B8] focus:outline-none dark:text-[#EDF1EE]"
              disabled={loading}
            />
            {loading ? (
              <button
                type="button"
                onClick={onStop}
                className="flex h-8 w-8 items-center justify-center rounded-md bg-[#9B3A3A] text-white transition-colors hover:opacity-90"
                aria-label="Stop generation"
                title="Stop generation"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={!input.trim()}
                className="flex h-8 w-8 items-center justify-center rounded-md bg-[#245C47] text-white transition-colors hover:bg-[#1D4B3A] disabled:opacity-35"
                aria-label="Send question"
              >
                <ArrowUp className="h-4 w-4" />
              </button>
            )}
          </div>
        </form>
      </aside>
    </div>
  )
}
