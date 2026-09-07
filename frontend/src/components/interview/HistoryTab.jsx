"use client";
import { useEffect, useState } from 'react'
import { Loader2, Trash2, ArrowRight } from 'lucide-react'
import { listSessions, deleteSession, describeError } from '../../api.js'

function tone(score) {
  if (score >= 75) return 'text-moss'
  if (score >= 50) return 'text-ochre'
  if (score > 0) return 'text-rust'
  return 'text-ink-4'
}

/**
 * Past sessions and the score trend across them — the "am I actually
 * improving?" view, which the in-memory version could never show.
 */
export default function HistoryTab({ onOpenReport }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    listSessions(30)
      .then(result => { if (!cancelled) { setData(result); setError('') } })
      .catch(err => { if (!cancelled) setError(describeError(err)) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [])

  async function remove(id) {
    try {
      await deleteSession(id)
      setData(prev => ({
        ...prev,
        sessions: prev.sessions.filter(s => s.id !== id),
        trend: prev.trend.filter(s => s.id !== id),
      }))
    } catch (err) {
      setError(describeError(err))
    }
  }

  if (loading) {
    return (
      <div className="mx-auto max-w-3xl py-24">
        <span className="flex items-center gap-2.5 text-sm text-ink">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading your history…
        </span>
      </div>
    )
  }

  if (error) {
    return (
      <div className="mx-auto mt-10 max-w-2xl rounded-md border border-rust/20 bg-rust-soft px-4 py-3 text-sm text-rust">
        {error}
      </div>
    )
  }

  const sessions = data?.sessions || []
  const trend = data?.trend || []

  if (sessions.length === 0) {
    return (
      <div className="mx-auto max-w-2xl py-20">
        <p className="eyebrow mb-6">History</p>
        <h2 className="font-display text-4xl leading-tight text-ink">No interviews yet.</h2>
        <p className="mt-5 text-[15px] leading-relaxed text-ink-2">
          Finish a session and it will appear here, with your score plotted over time.
        </p>
      </div>
    )
  }

  return (
    <div className="mx-auto w-full max-w-3xl pb-20">
      <header className="border-b border-line pb-8">
        <p className="eyebrow">History</p>
        <h1 className="mt-3 font-display text-[2.5rem] leading-[1.12] tracking-[-0.015em] text-ink">
          {sessions.length} session{sessions.length !== 1 ? 's' : ''}
        </h1>
      </header>

      {trend.length >= 2 && <TrendChart points={trend} />}

      <div className="divide-y divide-line border-b border-line">
        {sessions.map(session => (
          <div key={session.id} className="group flex items-center gap-5 py-4">
            <span className={`w-9 shrink-0 text-[17px] font-medium tabular-nums ${tone(session.score)}`}>
              {session.score || '—'}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-[15px] text-ink">{session.role_title || 'Interview'}</p>
              <p className="mt-0.5 text-[12px] capitalize text-ink-3">
                {new Date(session.created_at).toLocaleDateString(undefined, {
                  day: 'numeric', month: 'short', year: 'numeric',
                })}
                {' · '}{session.mode?.replace('_', ' ')}
                {' · '}{session.answered} answer{session.answered !== 1 ? 's' : ''}
                {session.status !== 'finished' && ' · in progress'}
              </p>
            </div>

            {session.status === 'finished' && session.answered > 0 && (
              <button
                onClick={() => onOpenReport(session.id)}
                className="flex shrink-0 items-center gap-1 text-[13px] text-ink-2 transition-colors hover:text-ink"
              >
                Report <ArrowRight className="h-3.5 w-3.5" />
              </button>
            )}
            <button
              onClick={() => remove(session.id)}
              title="Delete this session"
              className="shrink-0 rounded p-1.5 text-ink-4 opacity-0 transition-all hover:bg-rust-soft hover:text-rust focus-visible:opacity-100 group-hover:opacity-100"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>
    </div>
  )
}

function TrendChart({ points }) {
  const scores = points.map(p => p.score)
  const max = Math.max(100, ...scores)
  const min = Math.min(0, ...scores)
  const range = max - min || 1

  const delta = scores[scores.length - 1] - scores[0]
  const width = 100
  const height = 34

  const coords = points.map((p, i) => ({
    x: points.length === 1 ? width / 2 : (i / (points.length - 1)) * width,
    y: height - ((p.score - min) / range) * height,
    id: p.id,
  }))
  const path = coords
    .map((c, i) => `${i === 0 ? 'M' : 'L'}${c.x.toFixed(2)},${c.y.toFixed(2)}`)
    .join(' ')

  return (
    <section className="border-b border-line py-9">
      <div className="mb-6 flex items-baseline justify-between gap-4">
        <div>
          <p className="eyebrow">Score trend</p>
          <p className="mt-1.5 text-[13px] text-ink-3">
            Your last {points.length} completed interviews
          </p>
        </div>
        <span
          className={`text-lg font-medium tabular-nums ${
            delta > 3 ? 'text-moss' : delta < -3 ? 'text-rust' : 'text-ink-3'
          }`}
        >
          {delta > 0 ? '+' : ''}{delta}
        </span>
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        preserveAspectRatio="none"
        className="h-24 w-full overflow-visible"
        role="img"
        aria-label={`Score trend across ${points.length} interviews`}
      >
        <path
          d={path}
          fill="none"
          stroke="currentColor"
          strokeWidth="1.25"
          className="text-ink"
          vectorEffect="non-scaling-stroke"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        {coords.map(c => (
          <circle
            key={c.id}
            cx={c.x}
            cy={c.y}
            r="2"
            className="fill-paper stroke-ink"
            strokeWidth="1.25"
            vectorEffect="non-scaling-stroke"
          />
        ))}
      </svg>

      <div className="mt-3 flex justify-between text-[11px] text-ink-4 tabular-nums">
        <span>{scores[0]}</span>
        <span>{scores[scores.length - 1]}</span>
      </div>
    </section>
  )
}
