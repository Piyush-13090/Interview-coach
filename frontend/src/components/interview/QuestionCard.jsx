"use client";
import { CornerDownRight, Volume2, VolumeX } from 'lucide-react'

const KIND_LABELS = {
  intro: 'Opener',
  behavioral: 'Behavioural',
  technical: 'Technical',
  situational: 'Situational',
  system_design: 'System design',
  resume_deep_dive: 'From your resume',
}

const PROBE_LABELS = {
  quantify: 'pressing for numbers',
  ownership: 'pressing on your role',
  tradeoff: 'pressing on trade-offs',
  failure: 'pressing on what went wrong',
  depth: 'going deeper',
  contradiction: 'checking a contradiction',
  specificity: 'pressing for specifics',
  challenge: 'pushing back',
}

/**
 * A question. Follow-ups sit under a vertical rule that ties them back to the
 * question they came from, so the thread of the conversation stays visible.
 */
export default function QuestionCard({ question, speaking, onReplay, ttsSupported, parentQuestion }) {
  if (!question) return null

  const isFollowup = question.is_followup
  const kind = KIND_LABELS[question.kind] || KIND_LABELS.behavioral

  return (
    <div className="w-full">
      {isFollowup && parentQuestion && (
        <p className="mb-5 max-w-2xl truncate text-sm italic text-ink-4">{parentQuestion}</p>
      )}

      <div className={isFollowup ? 'border-l-2 border-clay pl-6' : ''}>
        <div className="mb-5 flex flex-wrap items-center gap-x-3 gap-y-2">
          {isFollowup ? (
            <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.08em] text-clay">
              <CornerDownRight className="h-3.5 w-3.5" />
              Follow-up
            </span>
          ) : (
            <span className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ink tabular-nums">
              Question {question.index}
              <span className="text-ink-4"> of {question.total}</span>
            </span>
          )}

          <span className="h-3 w-px bg-line-2" />
          <span className="text-[11px] text-ink-3">
            {isFollowup && PROBE_LABELS[question.probe_kind]
              ? PROBE_LABELS[question.probe_kind]
              : kind.toLowerCase()}
          </span>

          {ttsSupported && (
            <button
              onClick={onReplay}
              title={speaking ? 'Stop reading aloud' : 'Read the question aloud'}
              className="btn btn-quiet ml-auto text-[12px]"
            >
              {speaking ? <VolumeX className="h-3.5 w-3.5" /> : <Volume2 className="h-3.5 w-3.5" />}
              {speaking ? 'Stop' : 'Replay'}
            </button>
          )}
        </div>

        <h2
          className={`font-display tracking-[-0.01em] text-ink ${
            isFollowup
              ? 'text-[1.7rem] leading-[1.25]'
              : 'text-[2.1rem] leading-[1.2] md:text-[2.6rem]'
          }`}
        >
          {question.text}
        </h2>

        {question.tips && (
          <p className="mt-6 max-w-2xl border-t border-line pt-4 text-sm leading-relaxed text-ink-2">
            <span className="font-semibold text-ink">Looking for — </span>
            {question.tips}
          </p>
        )}
      </div>
    </div>
  )
}
