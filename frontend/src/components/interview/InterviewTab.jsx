"use client";
import { useCallback, useEffect, useRef, useState } from 'react'
import { Loader2, ArrowRight, SkipForward, Flag, AlertCircle, CornerDownRight } from 'lucide-react'
import QuestionCard from './QuestionCard.jsx'
import RecordingControls from './RecordingControls.jsx'
import FeedbackPanel from './FeedbackPanel.jsx'
import VideoMonitor from './VideoMonitor.jsx'
import { useSpeech } from '../../lib/useSpeech.js'
import { createSession, submitAnswer, skipQuestion, finishSession, describeError } from '../../api.js'

/**
 * The interview loop.
 *
 * The server owns the interview state: we post an answer and are told what the
 * interviewer does next — probe the same topic, or move to the next question.
 */
export default function InterviewTab({ settings, session, setSession, onFinished, onGoToReport }) {
  const [phase, setPhase] = useState(session ? 'question' : 'setup') // setup|starting|question|grading|feedback|finished
  const [error, setError] = useState('')
  const [lastResult, setLastResult] = useState(null)
  const [analyzer, setAnalyzer] = useState(null)
  const [recording, setRecording] = useState(false)

  const { supported: ttsSupported, speaking, speak, cancel } = useSpeech(settings.enableTts)
  const spokenRef = useRef('')
  const feedbackRef = useRef(null)

  const question = session?.question || null

  // Read each new question aloud exactly once.
  useEffect(() => {
    if (!question || !settings.enableTts) return
    if (spokenRef.current === question.question_id) return
    spokenRef.current = question.question_id
    speak(question.text)
  }, [question, settings.enableTts, speak])

  useEffect(() => () => cancel(), [cancel])

  const start = useCallback(async () => {
    if (!settings.jobDesc.trim() && !settings.resumeText.trim()) {
      setError('Add a job description in the sidebar so the questions can be tailored to the role.')
      return
    }
    setError('')
    setPhase('starting')
    try {
      const data = await createSession({
        job_desc: settings.jobDesc,
        resume_text: settings.resumeText,
        mode: settings.mode,
        difficulty: settings.difficulty,
        num_questions: settings.numQuestions,
        enable_followups: settings.enableFollowups,
      })
      setSession({
        id: data.session_id,
        role: data.role,
        question: data.question,
        totalQuestions: data.total_questions,
        blueprint: data.blueprint_preview,
        resumeGaps: data.resume_gaps,
        progress: { answered_topics: 0, total_topics: data.total_questions, followups: 0, answered_turns: 0 },
        parentQuestion: '',
      })
      setPhase('question')
    } catch (err) {
      setError(describeError(err))
      setPhase('setup')
    }
  }, [settings, setSession])

  async function handleSubmit(payload) {
    cancel()
    setPhase('grading')
    setError('')
    try {
      const data = await submitAnswer(session.id, payload)
      setLastResult({ evaluation: data.evaluation, delivery: data.delivery })
      setSession(prev => ({
        ...prev,
        pendingNext: data.next,
        progress: data.progress,
        // Follow-ups thread under the question that prompted them.
        parentQuestion: data.next?.is_followup
          ? (prev.question?.is_followup ? prev.parentQuestion : prev.question?.text || '')
          : '',
      }))
      setPhase(data.finished ? 'finished' : 'feedback')
      if (data.finished) onFinished?.()
      requestAnimationFrame(() => feedbackRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
    } catch (err) {
      setError(describeError(err))
      setPhase('question')
    }
  }

  function continueToNext() {
    setSession(prev => ({ ...prev, question: prev.pendingNext, pendingNext: null }))
    setLastResult(null)
    setPhase('question')
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  async function handleSkip() {
    cancel()
    setError('')
    try {
      const data = await skipQuestion(session.id)
      setSession(prev => ({ ...prev, question: data.next, pendingNext: null, progress: data.progress, parentQuestion: '' }))
      setLastResult(null)
      setPhase(data.finished ? 'finished' : 'question')
      if (data.finished) onFinished?.()
    } catch (err) {
      setError(describeError(err))
    }
  }

  async function handleFinishEarly() {
    cancel()
    setPhase('grading')
    try {
      await finishSession(session.id)
      setPhase('finished')
      onFinished?.()
    } catch (err) {
      setError(describeError(err))
      setPhase('feedback')
    }
  }

  // --- Views ---------------------------------------------------------------
  if (phase === 'setup' || phase === 'starting') {
    return (
      <div className="mx-auto max-w-2xl py-12 md:py-20">
        <p className="eyebrow mb-7">Ready when you are</p>
        <h1 className="font-display text-[2.75rem] leading-[1.1] tracking-[-0.015em] text-ink md:text-[3.5rem]">
          Let&rsquo;s begin.
        </h1>
        <p className="mt-7 max-w-xl text-[17px] leading-relaxed text-ink-2">
          Paste the job description in the sidebar. CareerPilot reads the role, plans a
          question set around what it actually requires, and follows up when an answer
          is thin.
        </p>

        {error && <div className="mt-8"><ErrorBanner message={error} /></div>}

        <div className="mt-10">
          <button onClick={start} disabled={phase === 'starting'} className="btn btn-primary btn-lg">
            {phase === 'starting'
              ? <><Loader2 className="h-4 w-4 animate-spin" /> Planning your interview…</>
              : <>Start interview <ArrowRight className="h-4 w-4" /></>}
          </button>
          {phase === 'starting' && (
            <p className="mt-4 text-sm text-ink-3">
              Reading the role, mining your resume, building the question plan.
            </p>
          )}
        </div>
      </div>
    )
  }

  if (phase === 'finished') {
    return (
      <div className="mx-auto max-w-2xl py-12 md:py-20">
        <p className="eyebrow mb-7">Session complete</p>
        <h2 className="font-display text-[2.75rem] leading-[1.1] tracking-[-0.015em] text-ink">
          That&rsquo;s the interview.
        </h2>
        <p className="mt-6 text-[17px] leading-relaxed text-ink-2">
          You answered {session.progress?.answered_turns || 0} question
          {session.progress?.answered_turns !== 1 ? 's' : ''}
          {session.progress?.followups > 0 &&
            `, including ${session.progress.followups} follow-up${session.progress.followups !== 1 ? 's' : ''}`}.
        </p>
        <button onClick={onGoToReport} className="btn btn-primary btn-lg mt-10">
          Read your debrief <ArrowRight className="h-4 w-4" />
        </button>
      </div>
    )
  }

  return (
    <div className="mx-auto w-full max-w-5xl">
      {error && <div className="mb-8 max-w-2xl"><ErrorBanner message={error} /></div>}

      <div className="flex flex-col-reverse gap-10 lg:flex-row lg:gap-14">
        <div className="min-w-0 flex-1">
          <QuestionCard
            question={question}
            parentQuestion={session.parentQuestion}
            speaking={speaking}
            ttsSupported={ttsSupported && settings.enableTts}
            onReplay={() => (speaking ? cancel() : speak(question?.text))}
          />

          <div className="mt-10">
            {phase === 'question' && (
              <RecordingControls
                analyzer={analyzer}
                onSubmit={handleSubmit}
                onRecordingChange={setRecording}
              />
            )}

            {phase === 'grading' && (
              <div className="flex flex-col gap-2 py-6">
                <span className="flex items-center gap-2.5 text-sm text-ink">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Assessing your answer against the rubric…
                </span>
                <span className="pl-[26px] text-[13px] text-ink-3">
                  The interviewer is deciding whether to dig deeper.
                </span>
              </div>
            )}

            {phase === 'feedback' && lastResult && (
              <div ref={feedbackRef}>
                <FeedbackPanel evaluation={lastResult.evaluation} delivery={lastResult.delivery} />

                <div className="mt-8 flex flex-wrap items-center gap-4">
                  <button onClick={continueToNext} className="btn btn-primary btn-lg">
                    {session.pendingNext?.is_followup ? 'Answer the follow-up' : 'Next question'}
                    <ArrowRight className="h-4 w-4" />
                  </button>
                  {session.pendingNext?.is_followup && (
                    <span className="flex items-center gap-1.5 text-[13px] text-clay">
                      <CornerDownRight className="h-3.5 w-3.5" />
                      The interviewer wants to dig into that answer.
                    </span>
                  )}
                </div>
              </div>
            )}
          </div>

          {(phase === 'question' || phase === 'feedback') && (
            <div className="mt-12 flex flex-wrap items-center gap-6 border-t border-line pt-5">
              {phase === 'question' && (
                <button
                  onClick={handleSkip}
                  className="flex items-center gap-1.5 text-[13px] text-ink-3 transition-colors hover:text-ink"
                >
                  <SkipForward className="h-3.5 w-3.5" /> Skip this question
                </button>
              )}
              <button
                onClick={handleFinishEarly}
                className="flex items-center gap-1.5 text-[13px] text-ink-3 transition-colors hover:text-ink"
              >
                <Flag className="h-3.5 w-3.5" /> End interview &amp; see report
              </button>
            </div>
          )}
        </div>

        {settings.enableVideo && (
          <div className="shrink-0 lg:sticky lg:top-6 lg:self-start">
            <VideoMonitor
              enabled={settings.enableVideo}
              recording={recording}
              onReady={setAnalyzer}
              onError={() => {}}
            />
          </div>
        )}
      </div>
    </div>
  )
}

function ErrorBanner({ message }) {
  return (
    <div className="flex w-full items-start gap-2.5 rounded-md border border-rust/20 bg-rust-soft px-4 py-3 text-left text-sm leading-relaxed text-rust">
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
      {message}
    </div>
  )
}
