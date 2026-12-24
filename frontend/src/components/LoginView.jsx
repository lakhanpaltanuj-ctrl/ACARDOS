import { useState } from 'react'
import { Loader2, BookOpen } from 'lucide-react'
import { api } from '../api'

const DEMO_MODE = import.meta.env.VITE_DEMO_MODE === 'true'

export function LoginView({ onLoginSuccess }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    try {
      const res = await api.login(email.trim(), password)
      onLoginSuccess(res.user)
    } catch (err) {
      setError(err.message || 'Sign in failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="login-layout">
      <aside className="login-editorial">
        <div className="login-brand"><BookOpen size={34} strokeWidth={1.6} /> acados.</div>
        <div className="login-intro"><h1>Make room<br/>for progress.</h1><p>Your attendance, schedule and academic progress in one place.</p></div>
        <div className="login-notebook" aria-hidden="true"><i/><i/><i/><i/><i/><span/></div>
      </aside>
      <div className="login-content w-full">
      <div className="w-full max-w-[420px] mx-auto">
        <div className="mobile-login-brand"><BookOpen size={25} /> acados.</div>

        <div className="login-form">
          <h1 className="login-title">Welcome back.</h1>
          <p className="mt-1 text-sm text-[#64748B]">
            Use your institutional email and password to access your academic workspace.
          </p>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label htmlFor="email" className="block text-xs font-medium text-[#192820] mb-1.5">
                Institutional email
              </label>
              <input
                id="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@institution.edu"
                className="field w-full"
              />
            </div>

            <div>
              <label htmlFor="password" className="block text-xs font-medium text-[#192820] mb-1.5">
                Password
              </label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                className="field w-full"
              />
            </div>

            {error && (
              <div className="rounded-md border border-[#EBCBCB] bg-[#FBEFEF] px-3 py-2 text-xs text-[#9B3A3A]">
                {error}
              </div>
            )}

            <button type="submit" disabled={loading} className="btn-primary w-full py-2.5">
              {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              Sign in
            </button>
          </form>

          <p className="mt-6 text-xs text-[#64748B] leading-relaxed">
            Access level and records are assigned by your institution administrator.
          </p>
        </div>

        {DEMO_MODE && (
          <div className="mt-4 rounded-lg border border-[#E5E7EB] bg-white p-4 text-xs text-[#64748B]">
            <p className="font-medium text-[#192820] mb-1.5">Development demo mode enabled</p>
            <p>Synthetic accounts are documented in the project README.</p>
          </div>
        )}
      </div>
      </div>
    </div>
  )
}
