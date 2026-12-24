import { useEffect, useState } from 'react'
import { Loader2, Trash2 } from 'lucide-react'
import { api } from '../api'
import { SectionHeader, StatusDot } from './ui'

export function AdminUsersView() {
  const [users, setUsers] = useState([])
  const [loading, setLoading] = useState(true)
  const [email, setEmail] = useState('')
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState('student')
  const [studentId, setStudentId] = useState('')
  const [msg, setMsg] = useState(null)

  const load = async () => {
    setLoading(true)
    try {
      const res = await api.adminListUsers()
      setUsers(res.users)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  const handleCreate = async (e) => {
    e.preventDefault()
    setMsg(null)
    try {
      await api.adminCreateUser({
        email,
        full_name: fullName,
        password,
        role,
        student_id: role === 'student' && studentId.trim() ? studentId.trim() : null,
      })
      setMsg({ ok: true, text: `Created ${role} account for ${email}.` })
      setEmail(''); setFullName(''); setPassword(''); setStudentId('')
      load()
    } catch (err) {
      setMsg({ ok: false, text: err.message })
    }
  }

  const updateRole = async (id, nextRole) => {
    await api.adminUpdateUser(id, { role: nextRole })
    load()
  }

  const toggleActive = async (u) => {
    await api.adminUpdateUser(u.id, { is_active: !u.is_active })
    load()
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-[28px] font-semibold tracking-tight text-[#192820] dark:text-[#EDF1EE]">
          Users &amp; roles
        </h1>
        <p className="mt-1.5 text-sm text-muted">
          Create institutional accounts, assign roles, and manage access status.
        </p>
      </div>

      <form onSubmit={handleCreate} className="panel p-6 space-y-4">
        <SectionHeader title="Create user account" />
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <input required value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Full name" className="field" />
          <input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Institutional email" className="field" />
          <input required type="password" minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Password (min 8)" className="field" />
          <select value={role} onChange={(e) => setRole(e.target.value)} className="field">
            <option value="student">Student</option>
            <option value="faculty">Faculty</option>
            <option value="admin">Administrator</option>
          </select>
          {role === 'student' ? (
            <input value={studentId} onChange={(e) => setStudentId(e.target.value)} placeholder="Student ID (e.g. STU-002)" className="field" />
          ) : (
            <button type="submit" className="btn-primary">Create account</button>
          )}
        </div>
        {role === 'student' && (
          <div className="flex justify-end">
            <button type="submit" className="btn-primary">Create account</button>
          </div>
        )}
        {msg && <p className={`text-xs ${msg.ok ? 'text-[#245C47]' : 'text-[#9B3A3A]'}`}>{msg.text}</p>}
      </form>

      <div className="panel overflow-hidden">
        {loading ? (
          <div className="flex h-32 items-center justify-center gap-2 text-sm text-muted">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading users…
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[700px]">
              <thead className="border-b border-[#E5E7EB] bg-[#F7F8FA] dark:border-[#26302B] dark:bg-[#131916]">
                <tr>
                  <th className="table-th">User</th>
                  <th className="table-th">Role</th>
                  <th className="table-th">Linked record</th>
                  <th className="table-th">Status</th>
                  <th className="table-th text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="table-td">
                      <p className="font-medium">{u.full_name}</p>
                      <p className="text-xs text-muted">{u.email}</p>
                    </td>
                    <td className="table-td">
                      <select
                        value={u.role}
                        onChange={(e) => updateRole(u.id, e.target.value)}
                        className="field py-1 text-xs"
                      >
                        <option value="student">Student</option>
                        <option value="faculty">Faculty</option>
                        <option value="admin">Admin</option>
                      </select>
                    </td>
                    <td className="table-td text-xs text-muted">
                      {u.role === 'student'
                        ? u.student_id || 'Unlinked'
                        : u.role === 'faculty'
                          ? `Sections: ${u.assigned_sections?.join(', ') || 'None'}`
                          : 'All records'}
                    </td>
                    <td className="table-td">
                      <StatusDot tone={u.is_active ? 'ok' : 'danger'} label={u.is_active ? 'Active' : 'Disabled'} />
                    </td>
                    <td className="table-td text-right">
                      <button
                        type="button"
                        onClick={() => toggleActive(u)}
                        className="text-xs font-medium text-[#245C47] hover:underline dark:text-[#9CC5B3]"
                      >
                        {u.is_active ? 'Disable' : 'Enable'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}

export function AdminAssignmentsView() {
  const [assignments, setAssignments] = useState([])
  const [facultyUsers, setFacultyUsers] = useState([])
  const [selectedFaculty, setSelectedFaculty] = useState('')
  const [section, setSection] = useState('A')

  const load = async () => {
    const [aRes, uRes] = await Promise.all([api.adminListAssignments(), api.adminListUsers()])
    setAssignments(aRes.assignments)
    const facs = uRes.users.filter((u) => u.role === 'faculty')
    setFacultyUsers(facs)
    if (!selectedFaculty && facs.length > 0) setSelectedFaculty(facs[0].id)
  }

  useEffect(() => { load() }, [])

  const handleAssign = async (e) => {
    e.preventDefault()
    if (!selectedFaculty) return
    await api.adminAddAssignment({ faculty_user_id: selectedFaculty, section })
    load()
  }

  const handleRemove = async (id) => {
    await api.adminDeleteAssignment(id)
    load()
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-[28px] font-semibold tracking-tight text-[#192820] dark:text-[#EDF1EE]">
          Class assignments
        </h1>
        <p className="mt-1.5 text-sm text-muted">
          Assign faculty advisors to class sections. Faculty can only view students in assigned sections.
        </p>
      </div>

      <form onSubmit={handleAssign} className="panel p-5 flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-xs text-muted flex-1 min-w-[200px]">
          Faculty member
          <select value={selectedFaculty} onChange={(e) => setSelectedFaculty(e.target.value)} className="field">
            {facultyUsers.map((f) => (
              <option key={f.id} value={f.id}>{f.full_name} ({f.email})</option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs text-muted">
          Section
          <select value={section} onChange={(e) => setSection(e.target.value)} className="field">
            <option value="A">Section A</option>
            <option value="B">Section B</option>
          </select>
        </label>
        <button type="submit" className="btn-primary">Assign section</button>
      </form>

      <div className="panel overflow-hidden">
        <table className="w-full">
          <thead className="border-b border-[#E5E7EB] bg-[#F7F8FA] dark:border-[#26302B] dark:bg-[#131916]">
            <tr>
              <th className="table-th">Faculty</th>
              <th className="table-th">Section</th>
              <th className="table-th text-right">Remove</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
            {assignments.map((a) => (
              <tr key={a.id}>
                <td className="table-td">
                  <p className="font-medium">{a.faculty_name}</p>
                  <p className="text-xs text-muted">{a.email}</p>
                </td>
                <td className="table-td font-medium">Section {a.section}</td>
                <td className="table-td text-right">
                  <button type="button" onClick={() => handleRemove(a.id)} className="btn-ghost p-1.5 text-muted hover:text-[#9B3A3A]">
                    <Trash2 className="h-4 w-4" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export function AdminAuditLogsView() {
  const [logs, setLogs] = useState([])
  useEffect(() => {
    api.adminAuditLogs(100).then((r) => setLogs(r.logs)).catch(() => {})
  }, [])

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-[28px] font-semibold tracking-tight text-[#192820] dark:text-[#EDF1EE]">
          Audit logs
        </h1>
        <p className="mt-1.5 text-sm text-muted">
          Security and record-modification trail across logins, imports, approvals, and access checks.
        </p>
      </div>

      <div className="panel overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[740px]">
            <thead className="border-b border-[#E5E7EB] bg-[#F7F8FA] dark:border-[#26302B] dark:bg-[#131916]">
              <tr>
                <th className="table-th">Time (UTC)</th>
                <th className="table-th">Actor</th>
                <th className="table-th">Action</th>
                <th className="table-th">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
              {logs.map((l) => (
                <tr key={l.id} className="text-xs">
                  <td className="px-4 py-2.5 font-mono text-muted whitespace-nowrap">
                    {l.timestamp.slice(0, 19).replace('T', ' ')}
                  </td>
                  <td className="px-4 py-2.5">
                    {l.actor_email || '—'}{' '}
                    {l.actor_role && <span className="text-muted">({l.actor_role})</span>}
                  </td>
                  <td className="px-4 py-2.5 font-mono font-medium">{l.action}</td>
                  <td className="px-4 py-2.5 text-muted">{l.details || `${l.target_type || ''} ${l.target_id || ''}`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
