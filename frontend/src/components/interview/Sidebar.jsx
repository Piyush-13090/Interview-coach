"use client";
import { useRef, useState } from 'react'
import { Upload, RotateCcw, Check, Loader2 } from 'lucide-react'

const MODE_LABELS = {
  mixed: 'Full loop (mixed)',
  screening: 'Recruiter screen',
  behavioral: 'Behavioural',
  technical: 'Technical deep-dive',
  system_design: 'System design',
  stress: 'Stress interview',
}

const DIFFICULTY_LABELS = {
  adaptive: 'Adaptive',
  easy: 'Easy',
  medium: 'Medium',
  hard: 'Hard',
}

export default function Sidebar({ settings, setSettings, started, progress, role, onReset, starting }) {
  const fileRef = useRef(null)
  const [resumeName, setResumeName] = useState('')
  const [parsing, setParsing] = useState(false)
  const [parseError, setParseError] = useState('')

  const update = patch => setSettings(prev => ({ ...prev, ...patch }))

  async function handlePDF(e) {
    const file = e.target.files?.[0]
    if (!file) return
    setParsing(true)
    setParseError('')
    try {
      const pdfjsLib = await import('pdfjs-dist')
      pdfjsLib.GlobalWorkerOptions.workerSrc =
        'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/5.6.205/pdf.worker.min.mjs'
      const buffer = await file.arrayBuffer()
      const doc = await pdfjsLib.getDocument({ data: buffer }).promise

      let text = ''
      for (let i = 1; i <= doc.numPages; i++) {
        const page = await doc.getPage(i)
        const content = await page.getTextContent()
        text += content.items.map(s => s.str).join(' ') + '\n'
      }
      update({ resumeText: text })
      setResumeName(file.name)
    } catch {
      setParseError('Could not read that PDF. Try another file, or paste the text below.')
    } finally {
      setParsing(false)
      e.target.value = ''
    }
  }

  const pct = progress
    ? Math.round((progress.answered_topics / Math.max(1, progress.total_topics)) * 100)
    : 0

  return (
    <aside className="flex w-full shrink-0 flex-col border-b border-line bg-surface md:h-full md:w-[336px] md:border-b-0 md:border-r print:hidden">
      <div className="border-b border-line px-7 py-5">
        <div className="font-display text-2xl leading-none text-ink">CareerPilot</div>
        <div className="mt-1.5 text-[11px] text-ink-3">Interview practice</div>
      </div>

      <div className="flex-1 space-y-8 overflow-y-auto px-7 py-7">
        {started && role && (
          <div className="border-l-2 border-ink pl-4">
            <p className="eyebrow">Interviewing for</p>
            <p className="mt-2 text-[15px] font-semibold leading-snug text-ink">{role.title}</p>
            <p className="mt-1 text-xs capitalize text-ink-3">
              {role.seniority} · {role.domain}
            </p>
            {role.skills?.length > 0 && (
              <div className="mt-3.5 flex flex-wrap gap-1.5">
                {role.skills.slice(0, 5).map(skill => (
                  <span
                    key={skill.name}
                    className="rounded-sm border border-line bg-paper px-1.5 py-0.5 text-[11px] text-ink-2"
                  >
                    {skill.name}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}

        <Field
          label="Job description"
          hint="The more detail, the sharper the questions."
        >
          <textarea
            rows={7}
            placeholder="Paste the job posting…"
            value={settings.jobDesc}
            onChange={e => update({ jobDesc: e.target.value })}
            disabled={started}
            className="field resize-none"
          />
        </Field>

        <Field label="Resume" hint="Used to build questions that challenge your actual claims.">
          <button
            onClick={() => fileRef.current?.click()}
            disabled={started || parsing}
            className="flex w-full items-center justify-center gap-2 rounded-md border border-dashed border-line-2 bg-paper px-3 py-2.5 text-[13px] font-medium text-ink-2 transition-colors hover:border-ink-4 hover:text-ink disabled:cursor-not-allowed disabled:opacity-50"
          >
            {parsing ? (
              <><Loader2 className="h-3.5 w-3.5 animate-spin" /> Reading…</>
            ) : resumeName ? (
              <><Check className="h-3.5 w-3.5 text-moss" /> <span className="truncate">{resumeName}</span></>
            ) : (
              <><Upload className="h-3.5 w-3.5" /> Upload PDF</>
            )}
          </button>
          <input ref={fileRef} type="file" accept=".pdf" className="hidden" onChange={handlePDF} />
          {parseError && <p className="mt-2 text-xs text-rust">{parseError}</p>}

          <textarea
            rows={3}
            placeholder="…or paste your resume text"
            value={settings.resumeText}
            onChange={e => { update({ resumeText: e.target.value }); setResumeName('') }}
            disabled={started}
            className="field mt-2 resize-none text-xs"
          />
        </Field>

        <Field label="Interview type">
          <select
            value={settings.mode}
            onChange={e => update({ mode: e.target.value })}
            disabled={started}
            className="field"
          >
            {Object.entries(MODE_LABELS).map(([id, label]) => (
              <option key={id} value={id}>{label}</option>
            ))}
          </select>
        </Field>

        <div className="grid grid-cols-[1fr_auto] gap-3">
          <Field label="Difficulty">
            <select
              value={settings.difficulty}
              onChange={e => update({ difficulty: e.target.value })}
              disabled={started}
              className="field"
            >
              {Object.entries(DIFFICULTY_LABELS).map(([id, label]) => (
                <option key={id} value={id}>{label}</option>
              ))}
            </select>
          </Field>
          <Field label="Questions">
            <input
              type="number"
              min="1"
              max="20"
              value={settings.numQuestions}
              onChange={e => update({ numQuestions: Math.max(1, Math.min(20, parseInt(e.target.value, 10) || 1)) })}
              disabled={started}
              className="field w-[72px] text-center tabular-nums"
            />
          </Field>
        </div>

        <div className="border-t border-line pt-6">
          <p className="eyebrow mb-3">Session options</p>
          <div className="space-y-0.5">
            <Toggle
              label="Cross-questioning"
              hint="Digs into vague answers instead of moving on."
              checked={settings.enableFollowups}
              disabled={started}
              onChange={v => update({ enableFollowups: v })}
            />
            <Toggle
              label="Video monitoring"
              hint="Eye contact and composure, analysed in your browser."
              checked={settings.enableVideo}
              onChange={v => update({ enableVideo: v })}
            />
            <Toggle
              label="Read questions aloud"
              hint="Hear the question the way you would in the room."
              checked={settings.enableTts}
              onChange={v => update({ enableTts: v })}
            />
          </div>
        </div>
      </div>

      {started && (
        <div className="border-t border-line px-7 py-5">
          {progress && (
            <>
              <div className="flex items-baseline justify-between">
                <span className="eyebrow">Progress</span>
                <span className="text-sm text-ink-2 tabular-nums">
                  <span className="font-semibold text-ink">{progress.answered_topics}</span>
                  <span className="text-ink-4"> / {progress.total_topics}</span>
                </span>
              </div>
              <div className="mt-2.5 h-px w-full bg-line">
                <div
                  className="h-px bg-ink transition-all duration-500"
                  style={{ width: `${pct}%` }}
                />
              </div>
              {progress.followups > 0 && (
                <p className="mt-2.5 text-xs text-ink-3">
                  {progress.followups} follow-up{progress.followups !== 1 ? 's' : ''} asked
                </p>
              )}
            </>
          )}

          <button
            onClick={onReset}
            disabled={starting}
            className="btn btn-secondary mt-5 w-full"
          >
            <RotateCcw className="h-3.5 w-3.5" /> New interview
          </button>
        </div>
      )}
    </aside>
  )
}

function Field({ label, hint, children }) {
  return (
    <div>
      <label className="mb-2 block text-[13px] font-semibold text-ink">{label}</label>
      {children}
      {hint && <p className="mt-2 text-[11px] leading-relaxed text-ink-3">{hint}</p>}
    </div>
  )
}

function Toggle({ label, hint, checked, onChange, disabled }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={() => !disabled && onChange(!checked)}
      disabled={disabled}
      className="-mx-2 flex w-full items-start gap-3 rounded-md px-2 py-2.5 text-left transition-colors hover:bg-paper disabled:cursor-not-allowed disabled:opacity-50"
    >
      <span className="min-w-0 flex-1">
        <span className="block text-[13px] font-medium text-ink">{label}</span>
        <span className="mt-0.5 block text-[11px] leading-relaxed text-ink-3">{hint}</span>
      </span>
      <span
        className={`mt-0.5 h-[18px] w-[30px] shrink-0 rounded-full p-[2px] transition-colors ${
          checked ? 'bg-ink' : 'bg-line-2'
        }`}
      >
        <span
          className={`block h-[14px] w-[14px] rounded-full bg-white transition-transform ${
            checked ? 'translate-x-3' : ''
          }`}
        />
      </span>
    </button>
  )
}
