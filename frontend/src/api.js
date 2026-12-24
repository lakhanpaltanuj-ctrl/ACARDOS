const API_BASE = '/api'

export async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    credentials: 'include',
    headers: {
      ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...options.headers,
    },
    ...options,
  })
  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const data = await res.json()
      if (data.detail) detail = data.detail
    } catch {
      // ignore json parse error
    }
    const err = new Error(detail)
    err.status = res.status
    throw err
  }
  return res.json()
}

export const api = {
  health: (signal) => request('/health', { signal, cache: 'no-store' }),
  login: (email, password) =>
    request('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  logout: () => request('/auth/logout', { method: 'POST' }),
  me: () => request('/auth/me'),

  listStudents: (params = {}) => {
    const qs = new URLSearchParams()
    if (params.search) qs.set('search', params.search)
    if (params.section && params.section !== 'all') qs.set('section', params.section)
    if (params.risk_level && params.risk_level !== 'all') qs.set('risk_level', params.risk_level)
    const str = qs.toString()
    return request(`/students${str ? `?${str}` : ''}`)
  },
  studentDashboard: (studentId, { threshold = 75, strictlyAbove = false, safetyBuffer = 0 } = {}) =>
    request(
      `/students/${studentId}/dashboard?threshold=${threshold}&strictly_above=${strictlyAbove}&safety_buffer=${safetyBuffer}`
    ),
  simulateLeave: (payload) =>
    request('/attendance/simulate-leave', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  plannerRange: (
    studentId,
    { startDate, endDate, threshold = 75, strictlyAbove = false, safetyBuffer = 0 } = {}
  ) => {
    const qs = new URLSearchParams()
    if (startDate) qs.set('start_date', startDate)
    if (endDate) qs.set('end_date', endDate)
    qs.set('threshold', threshold)
    qs.set('strictly_above', strictlyAbove)
    qs.set('safety_buffer', safetyBuffer)
    return request(`/students/${studentId}/planner?${qs.toString()}`)
  },
  optimizeWeek: (payload) =>
    request('/attendance/optimize-week', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  facultyOverview: () => request('/faculty/overview'),
  generateIntervention: (studentId, threshold = 75) =>
    request('/interventions/generate', {
      method: 'POST',
      body: JSON.stringify({ student_id: studentId, threshold }),
    }),
  listInterventions: (status = 'all') =>
    request(`/interventions${status && status !== 'all' ? `?status=${encodeURIComponent(status)}` : ''}`),
  updateIntervention: (id, payload) =>
    request(`/interventions/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  runAcademicReview: (payload = { threshold: 75, include_moderate: true }) =>
    request('/faculty/run-review', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  previewCsvImport: (recordType, csvText) =>
    request('/import/csv/preview', {
      method: 'POST',
      body: JSON.stringify({ record_type: recordType, csv_text: csvText }),
    }),
  confirmCsvImport: (recordType, csvText) =>
    request('/import/csv/confirm', {
      method: 'POST',
      body: JSON.stringify({ record_type: recordType, csv_text: csvText }),
    }),
  listPolicies: () => request('/policies'),
  uploadPolicy: (formData) =>
    request('/policies/upload', {
      method: 'POST',
      body: formData,
    }),
  deletePolicy: (policyId) =>
    request(`/policies/${policyId}`, {
      method: 'DELETE',
    }),
  searchPolicies: (q, k = 4) => request(`/policies/search?q=${encodeURIComponent(q)}&k=${k}`),
  agentChat: (payload) =>
    request('/agent/chat', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Administrator APIs
  adminListUsers: () => request('/admin/users'),
  adminCreateUser: (payload) =>
    request('/admin/users', { method: 'POST', body: JSON.stringify(payload) }),
  adminUpdateUser: (userId, payload) =>
    request(`/admin/users/${userId}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  adminListAssignments: () => request('/admin/assignments'),
  adminAddAssignment: (payload) =>
    request('/admin/assignments', { method: 'POST', body: JSON.stringify(payload) }),
  adminDeleteAssignment: (id) =>
    request(`/admin/assignments/${id}`, { method: 'DELETE' }),
  adminAuditLogs: (limit = 100) => request(`/admin/audit-logs?limit=${limit}`),
}
