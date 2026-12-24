import { useState, useEffect } from 'react'
import { api } from '../api'
import { Moon, Sun } from 'lucide-react'
import { SectionHeader, StatusDot } from './ui'

export function SettingsView({ dark, onToggleDark, chatLoading, plannerConfig, onChangeConfig }) {
  const [health, setHealth] = useState(null)
  const [revision, refresh] = useState(0)
  const [checking, setChecking] = useState(true)
  const [checkedAt, setCheckedAt] = useState('')
  useEffect(() => {
    let active = true
    const controller = new AbortController()
    setChecking(true)
    const timer = setTimeout(() => controller.abort(), 8000)
    api.health(controller.signal).then(result => {
      if (active) {
        setHealth(result)
        setCheckedAt(new Date().toLocaleTimeString())
      }
    }).catch(() => {
      if (active) setHealth(null)
    }).finally(() => {
      clearTimeout(timer)
      if (active) setChecking(false)
    })
    return () => { active = false; clearTimeout(timer); controller.abort() }
  }, [revision, chatLoading])
  const ollamaOnline = health?.ollama?.ollama_online
  const semantic = health?.rag?.ready && health?.rag?.retrieval_mode === 'semantic'
  const service = checking ? 'Checking…' : ollamaOnline === true ? 'Online' : ollamaOnline === false ? 'Offline' : 'Unknown'
  const retrieval = checking ? 'Checking…' : semantic ? 'Semantic index ready' : health?.rag?.retrieval_mode === 'keyword_fallback' ? 'Keyword fallback' : 'Unknown'

  return (
    <div className="space-y-8 max-w-3xl">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#192820] dark:text-[#EDF1EE]">
          Settings
        </h1>
        <p className="mt-1 text-sm text-muted">
          Appearance, attendance targets, and local system information.
        </p>
      </div>

      {/* Appearance */}
      <section className="space-y-4">
        <SectionHeader title="Appearance" description="Light mode is the default editorial theme." />
        <div className="panel divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
          <div className="flex items-center justify-between px-5 py-4">
            <div>
              <p className="text-sm font-medium text-[#192820] dark:text-[#EDF1EE]">Theme</p>
              <p className="text-xs text-muted">Switch between light and dark surfaces.</p>
            </div>
            <div className="inline-flex rounded-md border border-[#DCE0E5] p-0.5 dark:border-[#2E3A34]">
              <button
                type="button"
                onClick={() => dark && onToggleDark()}
                className={`inline-flex items-center gap-1.5 rounded px-3 py-1.5 text-xs font-medium transition-colors ${
                  !dark
                    ? 'bg-[#245C47] text-white'
                    : 'text-muted hover:text-[#192820] dark:hover:text-[#EDF1EE]'
                }`}
              >
                <Sun className="h-3.5 w-3.5" />
                Light
              </button>
              <button
                type="button"
                onClick={() => !dark && onToggleDark()}
                className={`inline-flex items-center gap-1.5 rounded px-3 py-1.5 text-xs font-medium transition-colors ${
                  dark
                    ? 'bg-[#245C47] text-white'
                    : 'text-muted hover:text-[#192820]'
                }`}
              >
                <Moon className="h-3.5 w-3.5" />
                Dark
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Default Attendance Preferences */}
      <section className="space-y-4">
        <SectionHeader
          title="Attendance Target Defaults"
          description="Applies across overview insights and the Smart Attendance Planner."
        />
        <div className="panel divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
          <div className="flex items-center justify-between gap-4 px-5 py-4">
            <div>
              <p className="text-sm font-medium text-[#192820] dark:text-[#EDF1EE]">Minimum target</p>
              <p className="text-xs text-muted">Standard institutional requirement is 75%.</p>
            </div>
            <select
              value={plannerConfig.threshold}
              onChange={(e) => onChangeConfig({ ...plannerConfig, threshold: Number(e.target.value) })}
              className="field tabular"
            >
              {[70, 75, 80, 85, 90].map((v) => (
                <option key={v} value={v}>{v}%</option>
              ))}
            </select>
          </div>
          <div className="flex items-center justify-between gap-4 px-5 py-4">
            <div>
              <p className="text-sm font-medium text-[#192820] dark:text-[#EDF1EE]">Safety buffer</p>
              <p className="text-xs text-muted">Adds margin above the minimum requirement.</p>
            </div>
            <select
              value={plannerConfig.safetyBuffer}
              onChange={(e) => onChangeConfig({ ...plannerConfig, safetyBuffer: Number(e.target.value) })}
              className="field tabular"
            >
              {[0, 1, 2, 3, 5].map((v) => (
                <option key={v} value={v}>{v === 0 ? 'None' : `+${v}%`}</option>
              ))}
            </select>
          </div>
        </div>
      </section>

      {/* System Information (Technical status moved here from main workspace) */}
      <section className="space-y-4">
        <SectionHeader
          title="System Information"
          description="Service availability is separate from the result of each answer."
          action={<button className="btn-secondary" disabled={checking} onClick={() => refresh(v => v + 1)}>Refresh status</button>}
        />
        <div className="panel divide-y divide-[#E5E7EB] dark:divide-[#26302B]">
          <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-3.5">
            <span className="text-sm text-[#192820] dark:text-[#EDF1EE]">Ollama service</span>
            <div className="flex items-center gap-3">
              <span className="text-xs font-mono text-muted">{[...new Set([health?.fast_llm_model, health?.llm_model].filter(Boolean))].map(name => name + (ollamaOnline && Array.isArray(health?.ollama?.models) && !health.ollama.models.includes(name) ? ' (unavailable)' : '')).join(' / ')}</span>
              <StatusDot tone={ollamaOnline ? 'ok' : 'warn'} label={service} />
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-3.5">
            <span className="text-sm text-[#192820] dark:text-[#EDF1EE]">Policy Knowledge Index</span>
            <div className="flex items-center gap-3">
              <span className="text-xs font-mono text-muted">{health?.embedding_model || 'nomic-embed-text'}</span>
              <StatusDot tone={semantic ? 'ok' : 'warn'} label={retrieval} />
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-3.5">
            <span className="text-sm text-[#192820] dark:text-[#EDF1EE]">Dataset Environment</span>
            <span className="text-xs text-muted">Synthetic engineering cohort (20 students)</span>
          </div>
        </div>
        <p role="status" className="text-xs text-muted">{checking ? 'Checking services…' : health ? 'Checked at ' + checkedAt : 'Could not reach the health endpoint. Refresh to try again.'}</p>
      </section>
    </div>
  )
}
