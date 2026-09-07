"use client";
import { useEffect, useState } from 'react'
import { Download, Loader2, Printer, ChevronDown, Check, X, CornerDownRight } from 'lucide-react'
import { getReport, describeError } from '../../api.js'

const RECOMMENDATION = {
  strong_yes: { label: 'Strong hire', cls: 'text-moss border-moss/30 bg-moss-soft' },
  yes: { label: 'Hire', cls: 'text-moss border-moss/30 bg-moss-soft' },
  leaning_yes: { label: 'Leaning hire', cls: 'text-ochre border-ochre/30 bg-ochre-soft' },
  leaning_no: { label: 'Leaning no hire', cls: 'text-ochre border-ochre/30 bg-ochre-soft' },
  no: { label: 'No hire', cls: 'text-rust border-rust/30 bg-rust-soft' },
  unknown: { label: 'Not enough data', cls: 'text-ink-3 border-line bg-paper-2' },
}

function tone(value) {
  if (value >= 75) return 'text-moss'
  if (value >= 50) return 'text-ochre'
  return 'text-rust'
}

/** The debrief, laid out as a document rather than a dashboard. */
export default function ReportTab({ sessionId, role }) {
  // The parent keys this component by session id, so a fresh mount means a
  // fresh fetch -- no need to flip `loading` back on inside the effect.
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(() => Boolean(sessionId))
  const [error, setError] = useState('')

  useEffect(() => {
    if (!sessionId) return undefined
    let cancelled = false
    getReport(sessionId)
      .then(data => !cancelled && setReport(data))
      .catch(err => !cancelled && setError(describeError(err)))
      .finally(() => !cancelled && setLoading(false))
    return () => { cancelled = true }
  }, [sessionId])

  if (loading) {
    return (
      <div className="mx-auto max-w-3xl py-24">
        <span className="flex items-center gap-2.5 text-sm text-ink">
          <Loader2 className="h-4 w-4 animate-spin" /> Writing your debrief…
        </span>
        <span className="mt-2 block pl-[26px] text-[13px] text-ink-3">
          Reviewing every answer against its rubric.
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

  if (!report) {
    return (
      <div className="mx-auto max-w-2xl py-24 text-ink-3">
        Answer at least one question to generate a report.
      </div>
    )
  }

  const rec = RECOMMENDATION[report.hire_recommendation] || RECOMMENDATION.unknown
  const metrics = report.metrics || {}

  return (
    <article className="mx-auto w-full max-w-3xl pb-20">
      <header className="border-b border-line pb-10">
        <div className="flex items-start justify-between gap-6">
          <div className="min-w-0">
            <p className="eyebrow">Interview debrief</p>
            <h1 className="mt-3 font-display text-[2.5rem] leading-[1.12] tracking-[-0.015em] text-ink md:text-[3rem]">
              {role?.title || 'Interview'}
            </h1>
            <p className="mt-3 text-sm capitalize text-ink-3">
              {role?.seniority ? `${role.seniority} level · ` : ''}
              {report.per_question?.length || 0} answer
              {report.per_question?.length !== 1 ? 's' : ''} assessed ·{' '}
              {new Date().toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' })}
            </p>
          </div>

          <div className="flex shrink-0 gap-2 print:hidden">
            <button onClick={() => window.print()} className="btn btn-secondary">
              <Printer className="h-3.5 w-3.5" /> PDF
            </button>
            <button
              onClick={() => downloadText(report, role)}
              title="Download as plain text"
              className="btn btn-quiet"
            >
              <Download className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        <div className="mt-9 flex flex-wrap items-end justify-between gap-8">
          <div>
            <div className="flex items-baseline gap-2.5">
              <span className={`font-display text-7xl leading-none tabular-nums ${tone(report.overall_score)}`}>
                {report.overall_score}
              </span>
              <span className="text-xl text-ink-4">/ 100</span>
            </div>
            <span className={`mt-4 inline-block rounded-sm border px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.08em] ${rec.cls}`}>
              {rec.label}
            </span>
          </div>

          <dl className="flex gap-8 text-right">
            <Stat label="Content" value={report.content_score} />
            <Stat label="Structure" value={report.structure_score} />
            <Stat label="Delivery" value={report.delivery_score} />
          </dl>
        </div>
      </header>

      {report.summary && (
        <Section title="Summary">
          <p className="font-display text-[21px] leading-[1.55] text-ink">{report.summary}</p>
        </Section>
      )}

      <Section title="Delivery">
        <dl className="grid grid-cols-2 gap-x-8 gap-y-7 sm:grid-cols-4">
          <Measure
            label="Speaking pace"
            value={Math.round(metrics.avg_pace_wpm || 0)}
            unit="wpm"
            note={metrics.pace_label}
            ok={metrics.pace_label === 'good'}
          />
          <Measure
            label="Filler rate"
            value={metrics.filler_rate ?? 0}
            unit="/100w"
            note={`${metrics.total_fillers || 0} total`}
            ok={(metrics.filler_rate ?? 0) <= 4}
          />
          <Measure
            label="Eye contact"
            value={metrics.avg_eye_contact_pct != null ? Math.round(metrics.avg_eye_contact_pct) : '—'}
            unit={metrics.avg_eye_contact_pct != null ? '%' : ''}
            note={metrics.avg_eye_contact_pct != null ? 'of speaking time' : 'camera off'}
            ok={metrics.avg_eye_contact_pct == null ? null : metrics.avg_eye_contact_pct >= 55}
          />
          <Measure
            label="Time speaking"
            value={Math.round((metrics.total_speaking_seconds || 0) / 6) / 10}
            unit="min"
            note={`${metrics.total_words || 0} words`}
            ok={null}
          />
        </dl>

        {metrics.top_fillers?.length > 0 && (
          <div className="mt-8 border-t border-line pt-5">
            <p className="eyebrow mb-3">Most-used fillers</p>
            <div className="flex flex-wrap gap-x-5 gap-y-2">
              {metrics.top_fillers.map(([word, count]) => (
                <span key={word} className="text-sm text-ink-2">
                  &ldquo;{word}&rdquo;
                  <span className="ml-1.5 text-ink-4 tabular-nums">×{count}</span>
                </span>
              ))}
            </div>
          </div>
        )}

        {metrics.video_flags?.length > 0 && (
          <ul className="mt-6 space-y-1.5 border-t border-line pt-5">
            {metrics.video_flags.map((flag, i) => (
              <li key={i} className="text-sm text-ochre">{flag}</li>
            ))}
          </ul>
        )}
      </Section>

      {(report.strengths?.length > 0 || report.improvements?.length > 0) && (
        <Section title="Assessment">
          <div className="grid gap-10 sm:grid-cols-2">
            <Points title="Strengths" items={report.strengths} marker="+" markerClass="text-moss" />
            <Points title="Areas to improve" items={report.improvements} marker="→" markerClass="text-ochre" />
          </div>
        </Section>
      )}

      {report.skill_breakdown?.length > 0 && (
        <Section title="Skills">
          <div className="space-y-6">
            {report.skill_breakdown.map((skill, i) => (
              <div key={i}>
                <div className="flex items-baseline justify-between gap-4">
                  <span className="text-[15px] font-semibold text-ink">{skill.skill}</span>
                  <span className="shrink-0 text-sm text-ink-3 tabular-nums">{skill.rating}/5</span>
                </div>
                <div className="mt-2 flex gap-1" aria-hidden>
                  {[1, 2, 3, 4, 5].map(step => (
                    <span
                      key={step}
                      className={`h-[3px] flex-1 rounded-full ${
                        step <= skill.rating
                          ? skill.rating >= 4 ? 'bg-moss' : skill.rating >= 3 ? 'bg-ochre' : 'bg-rust'
                          : 'bg-line'
                      }`}
                    />
                  ))}
                </div>
                {skill.note && <p className="mt-2 text-sm leading-relaxed text-ink-2">{skill.note}</p>}
              </div>
            ))}
          </div>
        </Section>
      )}

      {report.per_question?.length > 0 && (
        <Section title="Question by question">
          <div className="-mt-1 divide-y divide-line border-y border-line">
            {report.per_question.map((item, i) => <QuestionRow key={i} item={item} />)}
          </div>
        </Section>
      )}

      {report.next_steps?.length > 0 && (
        <Section title="What to practise next">
          <ol className="space-y-4">
            {report.next_steps.map((step, i) => (
              <li key={i} className="flex gap-4 text-[15px] leading-relaxed text-ink">
                <span className="shrink-0 font-display text-lg leading-tight text-ink-4 tabular-nums">
                  {String(i + 1).padStart(2, '0')}
                </span>
                {step}
              </li>
            ))}
          </ol>
        </Section>
      )}
    </article>
  )
}

function Section({ title, children }) {
  return (
    <section className="border-b border-line py-10">
      <p className="eyebrow mb-6">{title}</p>
      {children}
    </section>
  )
}

function Stat({ label, value }) {
  const v = Math.round(value || 0)
  return (
    <div>
      <dd className={`text-3xl font-medium tabular-nums ${tone(v)}`}>{v}</dd>
      <dt className="eyebrow mt-1">{label}</dt>
    </div>
  )
}

function Measure({ label, value, unit, note, ok }) {
  const color = ok === null || ok === undefined ? 'text-ink' : ok ? 'text-moss' : 'text-ochre'
  return (
    <div>
      <dt className="eyebrow">{label}</dt>
      <dd className={`mt-1.5 text-2xl font-medium tabular-nums ${color}`}>
        {value}
        {unit && <span className="ml-0.5 text-sm text-ink-4">{unit}</span>}
      </dd>
      <p className="mt-0.5 text-[11px] capitalize text-ink-3">{note}</p>
    </div>
  )
}

function Points({ title, items, marker, markerClass }) {
  if (!items?.length) return null
  return (
    <div>
      <p className="mb-3 text-[13px] font-semibold text-ink">{title}</p>
      <ul className="space-y-3">
        {items.map((item, i) => (
          <li key={i} className="flex gap-2.5 text-sm leading-relaxed text-ink-2">
            <span className={`shrink-0 font-semibold ${markerClass}`}>{marker}</span>
            {item}
          </li>
        ))}
      </ul>
    </div>
  )
}

function QuestionRow({ item }) {
  const [open, setOpen] = useState(false)

  return (
    <div className={item.is_followup ? 'pl-5' : ''}>
      <button onClick={() => setOpen(v => !v)} className="flex w-full items-start gap-4 py-4 text-left">
        <span className={`w-8 shrink-0 text-[17px] font-medium tabular-nums ${tone(item.score)}`}>
          {Math.round(item.score)}
        </span>
        <span className="min-w-0 flex-1">
          {(item.is_followup || item.skill) && (
            <span className="mb-1 flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.08em]">
              {item.is_followup && (
                <span className="flex items-center gap-1 text-clay">
                  <CornerDownRight className="h-3 w-3" /> Follow-up
                </span>
              )}
              {item.skill && <span className="text-ink-4">{item.skill}</span>}
            </span>
          )}
          <span className="block text-[15px] leading-snug text-ink">{item.question}</span>
        </span>
        <ChevronDown className={`mt-1 h-4 w-4 shrink-0 text-ink-4 transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>

      {open && (
        <div className="space-y-5 pb-6 pl-12">
          {item.transcript && (
            <div>
              <p className="eyebrow mb-2">
                Your answer
                {item.transcript_edited && (
                  <span className="ml-1.5 normal-case tracking-normal text-clay">(corrected)</span>
                )}
              </p>
              <p className="text-sm leading-relaxed text-ink-2">{item.transcript}</p>
            </div>
          )}

          {item.criteria?.length > 0 && (
            <div>
              <p className="eyebrow mb-2.5">Rubric</p>
              <ul className="space-y-2">
                {item.criteria.map((c, i) => (
                  <li key={i} className="flex items-start gap-2.5 text-sm">
                    <span className={`mt-[3px] flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-full ${
                      c.met ? 'bg-moss text-white' : 'border border-line-2 text-ink-4'
                    }`}>
                      {c.met
                        ? <Check className="h-2 w-2" strokeWidth={4} />
                        : <X className="h-2 w-2" strokeWidth={4} />}
                    </span>
                    <span className={c.met ? 'text-ink-2' : 'text-ink-4'}>{c.criterion}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {item.feedback && (
            <div>
              <p className="eyebrow mb-2">Coaching</p>
              <p className="text-sm leading-relaxed text-ink-2">{item.feedback}</p>
            </div>
          )}

          {item.model_answer && (
            <div>
              <p className="eyebrow mb-2">A stronger answer</p>
              <blockquote className="border-l-2 border-line-2 pl-4 font-display text-[16px] italic leading-relaxed text-ink">
                {item.model_answer}
              </blockquote>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function downloadText(report, role) {
  const metrics = report.metrics || {}
  const lines = [
    'CAREERPILOT INTERVIEW REPORT',
    '='.repeat(60),
    `Role:            ${role?.title || 'Interview'} (${role?.seniority || 'n/a'})`,
    `Date:            ${new Date().toLocaleDateString()}`,
    `Overall score:   ${report.overall_score}/100`,
    `Recommendation:  ${(RECOMMENDATION[report.hire_recommendation] || RECOMMENDATION.unknown).label}`,
    `Sub-scores:      content ${report.content_score} · structure ${report.structure_score} · delivery ${report.delivery_score}`,
    '',
    'SUMMARY',
    report.summary || '(none)',
    '',
    'STRENGTHS',
    ...(report.strengths?.map(s => `  + ${s}`) || ['  (none noted)']),
    '',
    'AREAS TO IMPROVE',
    ...(report.improvements?.map(s => `  - ${s}`) || ['  (none noted)']),
    '',
    'SKILL ASSESSMENT',
    ...(report.skill_breakdown?.map(s => `  ${s.skill}: ${s.rating}/5 — ${s.note}`) || ['  (none)']),
    '',
    'DELIVERY METRICS',
    `  Pace:          ${Math.round(metrics.avg_pace_wpm || 0)} wpm (${metrics.pace_label || 'n/a'})`,
    `  Fillers:       ${metrics.total_fillers || 0} total, ${metrics.filler_rate || 0} per 100 words`,
    `  Top fillers:   ${metrics.top_fillers?.map(([w, c]) => `"${w}" (${c}x)`).join(', ') || 'none'}`,
    `  Speaking time: ${Math.round(metrics.total_speaking_seconds || 0)}s across ${metrics.total_words || 0} words`,
    `  Eye contact:   ${metrics.avg_eye_contact_pct != null ? `${metrics.avg_eye_contact_pct}%` : 'camera off'}`,
    '',
    'NEXT STEPS',
    ...(report.next_steps?.map((s, i) => `  ${i + 1}. ${s}`) || ['  (none)']),
    '',
    '='.repeat(60),
    'QUESTION-BY-QUESTION',
  ]

  report.per_question?.forEach((item, i) => {
    lines.push(
      '',
      `${item.is_followup ? '  ↳ FOLLOW-UP' : `Q${i + 1}`} [${item.kind}${item.skill ? ' · ' + item.skill : ''}] — ${Math.round(item.score)}/100`,
      `  ${item.question}`,
      '',
      `  Your answer: ${item.transcript || '(none)'}`,
      '',
      '  Rubric:',
      ...(item.criteria?.map(c => `    [${c.met ? 'x' : ' '}] ${c.criterion}`) || []),
      item.feedback ? `\n  Coaching: ${item.feedback}` : '',
      item.model_answer ? `\n  Stronger answer: ${item.model_answer}` : '',
    )
  })

  const blob = new Blob([lines.filter(l => l !== undefined).join('\n')], { type: 'text/plain' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `CareerPilot_Report_${new Date().toISOString().split('T')[0]}.txt`
  a.click()
  URL.revokeObjectURL(url)
}
