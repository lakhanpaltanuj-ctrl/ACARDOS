import { Mentors, Support, Practice } from './components/Support'
import { useEffect, useRef, useState } from 'react'
import {
  Bell,
  BookOpen,
  Calendar,
  CalendarCheck2,
  FileText,
  History,
  LayoutDashboard,
  Loader2,
  LogOut,
  Menu,
  MessageSquare,
  Settings,
  ShieldCheck,
  UserCog,
  Users,
  X,
} from 'lucide-react'
import { api } from './api'
import {
  AdminAssignmentsView,
  AdminAuditLogsView,
  AdminUsersView,
} from './components/AdminViews'
import { AskAcadOSDrawer } from './components/CopilotPanel'
import {
  FacultyDirectoryView,
  FacultyInterventionsView,
  FacultyOverview,
  PoliciesRAGView,
} from './components/FacultyViews'
import { LoginView } from './components/LoginView'
import { SettingsView } from './components/SettingsView'
import {
  SmartPlannerView,
  StudentOverview,
  StudentPerformanceView,
  TimetableView,
} from './components/StudentViews'

export default function App() {
  const [dark, setDark] = useState(false)
  const [authChecking, setAuthChecking] = useState(true)
  const [currentUser, setCurrentUser] = useState(null)

  const [activeTab, setActiveTab] = useState('overview')
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [notifOpen, setNotifOpen] = useState(false)
  const [copilotOpen, setCopilotOpen] = useState(false)

  const [plannerConfig, setPlannerConfig] = useState({
    threshold: 75,
    strictlyAbove: false,
    safetyBuffer: 0,
  })

  const requestSequence = useRef(0)
  const [students, setStudents] = useState([])
  const [chatId,setChatId] = useState('')
  const chatStudent = students.find(s=>s.id===chatId) || students[0]
  const [studentData, setStudentData] = useState(null)
  const [facultyData, setFacultyData] = useState(null)
  const [policiesData, setPoliciesData] = useState({ policies: [], rag: null })
  const [error, setError] = useState(null)
  const [messages, setMessages] = useState([])
  const [chatLoading, setChatLoading] = useState(false)
  const [liveEvents, setLiveEvents] = useState([])

  const notifRef = useRef(null)
  const abortRef = useRef(null)

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark)
  }, [dark])

  useEffect(() => {
    const onClick = (e) => {
      if (notifRef.current && !notifRef.current.contains(e.target)) setNotifOpen(false)
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [])

  // Check existing authenticated session cookie
  useEffect(() => {
    const checkSession = async () => {
      try {
        const [meRes] = await Promise.allSettled([api.me()])
        if (meRes.status === 'fulfilled') {
          setCurrentUser(meRes.value.user)
        } else {
          setCurrentUser(null)
        }
      } finally {
        setAuthChecking(false)
      }
    }
    checkSession()
  }, [])

  const role = currentUser?.role

  const loadStudentData = async (user, cfg) => {
    if (!user?.student_id) return
    try {
      const data = await api.studentDashboard(user.student_id, cfg)
      setStudentData(data)
    } catch (err) {
      if (err.status === 401) setCurrentUser(null)
      else setError(err.message)
    }
  }

  const loadFacultyData = async () => {
    try {
      const [ov, pol, st] = await Promise.all([
        currentUser.role==='admin' ? {} : api.facultyOverview(),
        api.listPolicies(),
        api.listStudents(),
      ])
      setFacultyData(ov)
      setPoliciesData(pol)
      setStudents(st.students)
    } catch (err) {
      if (err.status === 401) setCurrentUser(null)
      else setError(err.message)
    }
  }

  useEffect(() => {
    if (!currentUser) return
    setError(null)
    if (currentUser.role === 'student') {
      loadStudentData(currentUser, plannerConfig)
    } else if (currentUser.role === 'faculty' || currentUser.role === 'admin') {
      loadFacultyData()
    }
  }, [currentUser, plannerConfig.threshold, plannerConfig.strictlyAbove, plannerConfig.safetyBuffer])

  const handleLoginSuccess = (user) => {
    setCurrentUser(user)
    setActiveTab('overview')
    setMessages([])
    setCopilotOpen(false)
    setError(null)
  }

  const handleLogout = async () => {
    handleStopStream()
    try {
      await api.logout()
    } finally {
      setCurrentUser(null)
      setStudentData(null)
      setFacultyData(null)
      setStudents([])
      setChatId("")
      setLiveEvents([])
      setMessages([])
      setCopilotOpen(false)
      setActiveTab('overview')
    }
  }

  const handleStopStream = () => {
    if (abortRef.current) {
      abortRef.current.abort()
      abortRef.current = null
    }
    setChatLoading(false)
  }

  const handleAskAcadOS = async (query) => {
    if (!currentUser) return
    if (abortRef.current) abortRef.current.abort()
    const controller = new AbortController()
    abortRef.current = controller

    setCopilotOpen(true)
    setLiveEvents([])
    setChatLoading(true)

    const requestId = ++requestSequence.current
    setMessages((prev) => [
      ...prev,
      { role: 'user', text: query },
      {
        role: 'assistant',
        requestId,
        text: '',
        streaming: true,
        originQuery: query,
        events: [],
        citations: [],
        retrievedDocs: [],
        structuredData: null,
        truncated: false,
      },
    ])

    const patchLast = (updater) => {
      setMessages((prev) => {
        const next = [...prev]
        const idx = next.findIndex(m => m.requestId === requestId)
        if (idx >= 0 && next[idx].role === 'assistant') {
          next[idx] = updater(next[idx])
        }
        return next
      })
    }

    try {
      const targetId =
        currentUser.role === 'student'
          ? currentUser.student_id
          : chatStudent?.id || undefined

      const res = await fetch('/api/agent/chat/stream', {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        signal: controller.signal,
        body: JSON.stringify({
          query,
          student_id: targetId,
          threshold: plannerConfig.threshold,
          strictly_above: plannerConfig.strictlyAbove,
          safety_buffer: plannerConfig.safetyBuffer,
        }),
      })

      if (res.status === 401) {
        setCurrentUser(null)
        return
      }
      if (!res.ok) {
        let detail = `Request failed (${res.status})`
        try {
          const d = await res.json()
          if (d.detail) detail = d.detail
        } catch {
          // ignore
        }
        throw new Error(detail)
      }

      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let receivedDone = false
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''

        for (const line of lines) {
          if (!line.trim()) continue
          const pkt = JSON.parse(line)
          if (pkt.type === 'event') {
            setLiveEvents((prev) => [...prev, pkt.event])
            patchLast((m) => ({ ...m, events: [...(m.events || []), pkt.event] }))
          } else if (pkt.type === 'meta') {
            patchLast((m) => ({
              ...m,
              structuredData: pkt.structured_data,
              citations: pkt.citations || [],
              retrievedDocs: pkt.retrieved_docs || [],
            }))
          } else if (pkt.type === 'synthesis') {
            patchLast(m => ({ ...m, generation: pkt }))
          } else if (pkt.type === 'token') {
            patchLast((m) => ({ ...m, text: (m.text || '') + pkt.text }))
          } else if (pkt.type === 'done') {
            receivedDone = true
            patchLast((m) => ({
              ...m,
              text: pkt.answer ?? m.text,
              fallback: pkt.model === "deterministic-fallback",
              reason: pkt.done_reason,
              model: pkt.llm_used ? pkt.model : null,
              streaming: false,
              events: pkt.events || m.events,
              citations: pkt.citations || m.citations,
              retrievedDocs: pkt.retrieved_docs || m.retrievedDocs,
              structuredData: pkt.structured_data || m.structuredData,
              truncated: Boolean(pkt.truncated),
              taskTier: pkt.task_tier,
              tokenLimit: pkt.token_limit,
            }))
          }
        }
      }
      if (!receivedDone) throw new Error("The connection ended before the response finished.")
    } catch (err) {
      if (err.name === 'AbortError') {
        patchLast((m) => ({ ...m, streaming: false, stopped: true }))
      } else {
        patchLast((m) => ({ ...m, streaming: false, error: true, text: err.message }))
      }
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null
        setChatLoading(false)
      }
    }
    return requestId
  }

  if (authChecking) {
    return (
      <div className="flex h-screen items-center justify-center bg-[#F7F8FA] text-sm text-[#64748B]">
        <Loader2 className="mr-2 h-4 w-4 animate-spin text-[#245C47]" />
        Checking session…
      </div>
    )
  }

  if (!currentUser) {
    return <LoginView onLoginSuccess={handleLoginSuccess} />
  }

  const studentNav = [
    { id: 'overview', label: 'Today', icon: LayoutDashboard },
    { id: 'planner', label: 'Plan attendance', icon: CalendarCheck2 },
    { id: 'performance', label: 'My progress', icon: BookOpen },
    { id: 'support', label: 'My mentor', icon: Users },
    { id: 'practice', label: 'Practice', icon: BookOpen },
    { id: 'timetable', label: 'My schedule', icon: Calendar },
  ]
  const facultyNav = [
    { id: 'overview', label: 'Overview', icon: LayoutDashboard },
    { id: 'directory', label: 'Students', icon: Users },
    { id: 'support', label: 'Mentoring', icon: Calendar },
    { id: 'interventions', label: 'Student support', icon: ShieldCheck },
    { id: 'policies', label: 'Policies', icon: FileText },
  ]
  const adminNav = [
    { id: 'overview', label: 'Mentors', icon: LayoutDashboard },
    { id: 'users', label: 'Users & Roles', icon: UserCog },
    { id: 'assignments', label: 'Assignments', icon: Users },
    { id: 'policies', label: 'Policies', icon: FileText },
    { id: 'audit', label: 'Audit Logs', icon: History },
  ]

  const navItems = role === 'admin' ? adminNav : role === 'faculty' ? facultyNav : studentNav
  const currentNavLabel =
    activeTab === 'settings'
      ? 'Settings'
      : navItems.find((n) => n.id === activeTab)?.label || 'Overview'

  const notifications =
    role === 'student'
      ? []
      : (facultyData?.priority_students || []).slice(0, 3).map((s) => ({
          title: s.name,
          detail: `${s.overall_attendance}% attendance · ${s.risk_level}`,
        }))

  const initials = (currentUser.full_name || 'U')
    .split(' ')
    .map((p) => p[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()

  const SidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center gap-2.5 px-5">
        <BookOpen className="brand-mark" aria-hidden="true" />
        <span className="brand-wordmark">
          acados.
        </span>
      </div>

      <nav className="flex-1 space-y-0.5 px-3 py-3 overflow-y-auto">
        <p className="px-3 pb-2 text-[11px] font-medium uppercase tracking-[0.06em] text-muted capitalize">
          {role}
        </p>
        {navItems.map((item) => {
          const Icon = item.icon
          const active = activeTab === item.id
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setActiveTab(item.id)
                setMobileNavOpen(false)
              }}
              className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-colors ${
                active
                  ? 'bg-[#DDE9E1] font-medium text-[#192820] dark:bg-[#245C47]/30 dark:text-[#EDF1EE]'
                  : 'text-[#475569] hover:bg-[#F1F3F5] hover:text-[#192820] dark:text-[#9AA7A1] dark:hover:bg-[#1E2622] dark:hover:text-[#EDF1EE]'
              }`}
            >
              <Icon className={`h-4 w-4 shrink-0 ${active ? 'text-[#245C47] dark:text-[#9CC5B3]' : 'text-[#64748B]'}`} />
              <span className="truncate">{item.label}</span>
            </button>
          )
        })}
      </nav>

      <div className="border-t border-[#E5E7EB] p-3 space-y-0.5 dark:border-[#26302B]">
        <button
          type="button"
          onClick={() => { setActiveTab('settings'); setMobileNavOpen(false) }}
          className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-colors ${
            activeTab === 'settings'
              ? 'bg-[#DDE9E1] font-medium text-[#192820] dark:bg-[#245C47]/30 dark:text-[#EDF1EE]'
              : 'text-[#475569] hover:bg-[#F1F3F5] hover:text-[#192820] dark:text-[#9AA7A1] dark:hover:bg-[#1E2622]'
          }`}
        >
          <Settings className="h-4 w-4 shrink-0 text-[#64748B]" />
          <span>Settings</span>
        </button>
        <button
          type="button"
          onClick={handleLogout}
          className="flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-sm text-[#475569] transition-colors hover:bg-[#F1F3F5] hover:text-[#9B3A3A] dark:text-[#9AA7A1] dark:hover:bg-[#1E2622]"
        >
          <LogOut className="h-4 w-4 shrink-0 text-[#64748B]" />
          <span>Sign out</span>
        </button>
      </div>
    </div>
  )

  return (
    <div className="app-shell flex h-screen overflow-hidden bg-[#F7F8FA] text-[#192820] dark:bg-[#111614] dark:text-[#EDF1EE]">
      <aside className="app-sidebar hidden lg:block w-[224px] shrink-0 border-r border-[#E5E7EB] bg-white dark:border-[#26302B] dark:bg-[#171E1B]">
        {SidebarContent}
      </aside>

      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-[#192820]/25" onClick={() => setMobileNavOpen(false)} />
          <aside className="relative z-10 w-[220px] border-r border-[#E5E7EB] bg-white dark:border-[#26302B] dark:bg-[#171E1B]">
            <button type="button" onClick={() => setMobileNavOpen(false)} className="absolute right-3 top-4 btn-ghost p-1">
              <X className="h-4 w-4" />
            </button>
            {SidebarContent}
          </aside>
        </div>
      )}

      <div className="flex flex-1 flex-col min-w-0">
        <header className="app-topbar flex h-16 shrink-0 items-center justify-between border-b border-[#E5E7EB] bg-white px-5 lg:px-8 dark:border-[#26302B] dark:bg-[#171E1B]">
          <div className="flex items-center gap-3 min-w-0">
            <button type="button" onClick={() => setMobileNavOpen(true)} className="lg:hidden btn-ghost p-1.5">
              <Menu className="h-4 w-4" />
            </button>
            <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-sm truncate">
              <span className="text-muted capitalize">{role}</span>
              <span className="text-[#CBD5E1] dark:text-[#3B4741]">/</span>
              <span className="font-medium text-[#192820] dark:text-[#EDF1EE] truncate">{currentNavLabel}</span>
            </nav>
          </div>

          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            <div className="relative" ref={notifRef}>
              <button type="button" onClick={() => setNotifOpen((o) => !o)} className="relative btn-ghost p-2" aria-label="Notifications">
                <Bell className="h-4 w-4" />
                {notifications.length > 0 && (
                  <span className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-[#B5822D]" />
                )}
              </button>
              {notifOpen && (
                <div className="absolute right-0 top-10 z-40 w-80 rounded-lg border border-[#E5E7EB] bg-white p-3 shadow-lg dark:border-[#26302B] dark:bg-[#171E1B]">
                  <p className="pb-2 text-xs font-semibold text-[#192820] dark:text-[#EDF1EE] border-b border-[#E5E7EB] dark:border-[#26302B]">Updates</p>
                  {notifications.length === 0 ? (
                    <p className="py-4 text-center text-xs text-muted">Everything looks on track.</p>
                  ) : (
                    <div className="divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
                      {notifications.map((n, i) => (
                        <div key={i} className="py-2.5 text-xs">
                          <p className="font-medium text-[#192820] dark:text-[#EDF1EE]">{n.title}</p>
                          <p className="mt-0.5 text-muted">{n.detail}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            <button type="button" onClick={() => setCopilotOpen(true)} className="btn-primary py-1.5 text-xs">
              <MessageSquare className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Academic assistant</span>
            </button>

            <div className="hidden md:flex items-center gap-2 pl-2 border-l border-[#E5E7EB] dark:border-[#26302B]">
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#DDE9E1] text-xs font-semibold text-[#245C47] dark:bg-[#245C47]/35 dark:text-[#9CC5B3]">
                {initials}
              </div>
              <div className="leading-tight">
                <p className="text-xs font-medium text-[#192820] dark:text-[#EDF1EE] max-w-[140px] truncate">
                  {currentUser.full_name}
                </p>
                <p className="text-[11px] text-muted capitalize">
                  {role === 'faculty'
                    ? `Faculty · Sec ${currentUser.assigned_sections?.join(', ') || '—'}`
                    : role}
                </p>
              </div>
            </div>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto max-w-[1320px] px-5 py-7 lg:px-9 lg:py-8">
            {error && (
              <div className="mb-6 rounded-md border border-[#EBCBCB] bg-[#FBEFEF] px-4 py-3 text-sm text-[#9B3A3A]">
                {error}
              </div>
            )}

            {activeTab === 'settings' ? (
              <SettingsView
                dark={dark}
                onToggleDark={() => setDark((d) => !d)}
                chatLoading={chatLoading}
                plannerConfig={plannerConfig}
                onChangeConfig={setPlannerConfig}
              />
            ) : role === 'student' && studentData ? (
              <>
                {activeTab === 'overview' && (
                  <StudentOverview
                    data={studentData}
                    plannerConfig={plannerConfig}
                    onAskAcadOS={handleAskAcadOS}
                    onNavigate={setActiveTab}
                  />
                )}
                {activeTab === 'planner' && (
                  <SmartPlannerView
                    studentId={currentUser.student_id}
                    data={studentData}
                    plannerConfig={plannerConfig}
                    onChangeConfig={setPlannerConfig}
                    onAskAcadOS={handleAskAcadOS}
                  />
                )}
                {activeTab === 'performance' && (
                  <StudentPerformanceView data={studentData} onAskAcadOS={handleAskAcadOS} />
                )}
                {activeTab === 'support' && <Support />}
                {activeTab === 'practice' && <Practice />}
                {activeTab === 'timetable' && <TimetableView data={studentData} />}
              </>
            ) : role === 'admin' ? (
              <>
                {activeTab === 'overview' && <Mentors />}
                  {activeTab === 'users' && <AdminUsersView />}
                {activeTab === 'assignments' && <AdminAssignmentsView />}
                {activeTab === 'policies' && (
                  <PoliciesRAGView canManage={role==="admin"} policies={policiesData.policies} onReload={loadFacultyData} />
                )}
                {activeTab === 'audit' && <AdminAuditLogsView />}
              </>
            ) : role === 'faculty' && facultyData ? (
              <>
                {activeTab === 'overview' && (
                  <FacultyOverview
                    data={facultyData}
                    onInspectStudent={() => setActiveTab('directory')}
                    onNavigate={setActiveTab}
                    onRefresh={loadFacultyData}
                  />
                )}
                {activeTab === 'directory' && (
                  <FacultyDirectoryView students={students} onRefreshOverview={loadFacultyData} />
                )}
                {activeTab === 'support' && <Support faculty students={students} onRefresh={loadFacultyData} />}
                {activeTab === 'interventions' && (
                  <FacultyInterventionsView
                    interventions={facultyData.recent_interventions || []}
                    onRefresh={loadFacultyData}
                  />
                )}
                {activeTab === 'policies' && (
                  <PoliciesRAGView canManage={role==="admin"} policies={policiesData.policies} onReload={loadFacultyData} />
                )}
              </>
            ) : (
              <div className="flex h-64 items-center justify-center gap-2 text-sm text-muted">
                <Loader2 className="h-4 w-4 animate-spin text-[#245C47]" />
                Loading workspace…
              </div>
            )}
          </div>
        </main>
      </div>

      <AskAcadOSDrawer
        role={role}
        studentName={role === 'student' ? currentUser.full_name : chatStudent?.name}
        students={students}
        selected={chatStudent?.id}
        selectStudent={id=>{setChatId(id);setMessages([]);setLiveEvents([])}}
        messages={messages}
        loading={chatLoading}
        liveEvents={liveEvents}
        onSend={handleAskAcadOS}
        onStop={handleStopStream}
        onRetry={(q) => handleAskAcadOS(q)}
        isOpen={copilotOpen}
        onClose={() => setCopilotOpen(false)}
      />
    </div>
  )
}
