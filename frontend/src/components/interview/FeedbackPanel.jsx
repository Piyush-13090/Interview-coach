"use client";
import { useState } from 'react'
import { Check, X, ChevronDown, AlertTriangle } from 'lucide-react'

function tone(value) {
  if (value >= 75) return 'text-moss'
  if (value >= 50) return 'text-ochre'
  return 'text-rust'
}

/**
 * Per-answer feedback. The rubric is shown explicitly so the score is legible:
 * the candidate can see exactly which criteria they met and which they missed.
 */
export default function FeedbackPanel({ evaluation, delivery }) {
  const [showModel, setShowModel] = useState(false)
  if (!evaluation) return null

  const met = evaluation.criteria?.filter(c => c.met).length || 0
  const total = evaluation.criteria?.length || 0

  return (
    <div className="w-full max-w-2xl">
      {/* Score */}
      <div className="flex items-end justify-between gap-6 border-b border-line pb-6">
        <div>
          <p className="eyebrow">Assessment</p>
          <div className="mt-2 flex items-baseline gap-2.5">
            <span className={`font-display text-6xl leading-none tabular-nums ${tone(evaluation.overall_score)}`}>
              {Math.round(evaluation.overall_score)}
            </span>
            <span className="text-lg text-ink-4">/ 100</span>
          </div>
          <p className="mt-2.5 text-sm text-ink-2">
            {met} of {total} criteria met
          </p>
          {evaluation.transcript_edited && (
            <p className="mt-1 text-[11px] leading-relaxed text-ink-3">
              Graded on your corrected transcript; pace and fillers measured from the audio.
            </p>
          )}
        </div>

        <dl className="flex gap-7 pb-1 text-right">
          <SubScore label="Content" value={evaluation.content_score} />
          <SubScore label="Structure" value={evaluation.structure_score} />
          <SubScore label="Delivery" value={evaluation.delivery_score} />
        </dl>
      </div>

      {/* Rubric */}
      {total > 0 && (
        <section className="border-b border-line py-6">
          <p className="eyebrow mb-4">What a complete answer needed</p>
          <ul className="space-y-3.5">
            {evaluation.criteria.map((c, i) => (
              <li key={i} className="flex gap-3">
                <span
                  className={`mt-[3px] flex h-4 w-4 shrink-0 items-center justify-center rounded-full ${
                    c.met ? 'bg-moss text-white' : 'border border-line-2 text-ink-4'
                  }`}
                >
                  {c.met
                    ? <Check className="h-2.5 w-2.5" strokeWidth={3.5} />
                    : <X className="h-2.5 w-2.5" strokeWidth={3.5} />}
                </span>
                <div className="min-w-0">
                  <p className={`text-sm leading-snug ${c.met ? 'text-ink' : 'text-ink-3'}`}>
                    {c.criterion}
                  </p>
                  {c.evidence && (
                    <p className="mt-1 text-[12px] leading-relaxed text-ink-4">{c.evidence}</p>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* Red flags */}
      {evaluation.red_flags?.length > 0 && (
        <section className="border-b border-line py-6">
          <p className="eyebrow mb-3 flex items-center gap-1.5 text-rust">
            <AlertTriangle className="h-3.5 w-3.5" /> Interviewer concerns
          </p>
          <ul className="space-y-1.5">
            {evaluation.red_flags.map((flag, i) => (
              <li key={i} className="text-sm leading-relaxed text-rust">{flag}</li>
            ))}
          </ul>
        </section>
      )}

      {/* Coaching */}
      {evaluation.feedback && (
        <section className="border-b border-line py-6">
          <p className="eyebrow mb-3">Coaching</p>
          <p className="text-[15px] leading-relaxed text-ink">{evaluation.feedback}</p>
        </section>
      )}

      {/* Strengths / gaps */}
      {(evaluation.strengths?.length > 0 || evaluation.gaps?.length > 0) && (
        <section className="grid gap-8 border-b border-line py-6 sm:grid-cols-2">
          <Points title="Worked well" items={evaluation.strengths} marker="+" markerClass="text-moss" />
          <Points title="Fix next time" items={evaluation.gaps} marker="→" markerClass="text-ochre" />
        </section>
      )}

      {/* Delivery */}
      {delivery && (
        <section className="border-b border-line py-6">
          <p className="eyebrow mb-4">Delivery</p>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4">
            <Metric
              label="Pace"
              value={Math.round(delivery.pace_wpm)}
              unit="wpm"
              note={delivery.pace_label}
              ok={delivery.pace_label === 'good'}
            />
            <Metric
              label="Fillers"
              value={delivery.filler_count}
              note={
                Object.entries(delivery.fillers || {})
                  .sort((a, b) => b[1] - a[1])
                  .slice(0, 2)
                  .map(([w, c]) => `“${w}” ×${c}`)
                  .join(', ') || 'none'
              }
              ok={delivery.filler_rate <= 4}
            />
            <Metric
              label="Longest pause"
              value={(delivery.longest_pause || 0).toFixed(1)}
              unit="s"
              note={delivery.pause_count ? `${delivery.pause_count} pauses` : 'steady'}
              ok={(delivery.longest_pause || 0) < 3}
            />
            <Metric
              label="Eye contact"
              value={delivery.eye_contact_pct != null ? Math.round(delivery.eye_contact_pct) : '—'}
              unit={delivery.eye_contact_pct != null ? '%' : ''}
              note={delivery.eye_contact_pct != null ? 'of your answer' : 'camera off'}
              ok={delivery.eye_contact_pct == null ? null : delivery.eye_contact_pct >= 55}
            />
          </dl>
        </section>
      )}

      {/* Model answer */}
      {evaluation.model_answer && (
        <section className="border-b border-line">
          <button
            onClick={() => setShowModel(v => !v)}
            className="flex w-full items-center justify-between py-5 text-left"
          >
            <span className="text-sm font-semibold text-ink">
              How a strong candidate would answer this
            </span>
            <ChevronDown
              className={`h-4 w-4 shrink-0 text-ink-3 transition-transform ${showModel ? 'rotate-180' : ''}`}
            />
          </button>
          {showModel && (
            <div className="pb-6">
              <blockquote className="border-l-2 border-line-2 pl-5 font-display text-[17px] italic leading-relaxed text-ink">
                {evaluation.model_answer}
              </blockquote>
              <p className="mt-3 pl-5 text-[11px] leading-relaxed text-ink-3">
                Illustrative — the specifics are invented. Borrow the structure, not the story.
              </p>
            </div>
          )}
        </section>
      )}
    </div>
  )
}

function SubScore({ label, value }) {
  const rounded = Math.round(value || 0)
  return (
    <div>
      <dd className={`text-2xl font-medium tabular-nums ${tone(rounded)}`}>{rounded}</dd>
      <dt className="eyebrow mt-1">{label}</dt>
    </div>
  )
}

function Points({ title, items, marker, markerClass }) {
  if (!items?.length) return null
  return (
    <div>
      <p className="eyebrow mb-3">{title}</p>
      <ul className="space-y-2.5">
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

function Metric({ label, value, unit, note, ok }) {
  const color = ok === null || ok === undefined ? 'text-ink' : ok ? 'text-moss' : 'text-ochre'
  return (
    <div>
      <dt className="eyebrow">{label}</dt>
      <dd className={`mt-1.5 text-xl font-medium tabular-nums ${color}`}>
        {value}
        {unit && <span className="ml-0.5 text-sm text-ink-4">{unit}</span>}
      </dd>
      <p className="mt-0.5 truncate text-[11px] capitalize text-ink-3" title={note}>{note}</p>
    </div>
  )
}
