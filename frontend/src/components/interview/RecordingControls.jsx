"use client";
import { useCallback, useEffect, useRef, useState } from 'react'
import { Mic, Square, Loader2, Keyboard, RotateCcw, Send, Pencil, Undo2, Check } from 'lucide-react'
import { transcribeAudio, describeError } from '../../api.js'

const MIME_CANDIDATES = [
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/mp4',
  'audio/ogg;codecs=opus',
]

function pickMimeType() {
  if (typeof MediaRecorder === 'undefined') return ''
  return MIME_CANDIDATES.find(type => MediaRecorder.isTypeSupported(type)) || ''
}

/** The container the decoder should expect, derived from the real recorder type. */
function extensionFor(mimeType) {
  if (mimeType.includes('mp4')) return 'mp4'
  if (mimeType.includes('ogg')) return 'ogg'
  return 'webm'
}

function formatClock(seconds) {
  const m = Math.floor(seconds / 60)
  const s = Math.floor(seconds % 60)
  return `${m}:${String(s).padStart(2, '0')}`
}

/**
 * Captures the spoken answer, transcribes it, and hands the parent everything
 * needed for evaluation — including word timings and the video aggregate.
 */
export default function RecordingControls({ analyzer, onSubmit, onRecordingChange, disabled }) {
  const [state, setState] = useState('idle') // idle | recording | transcribing | review
  const [error, setError] = useState('')
  const [elapsed, setElapsed] = useState(0)
  const [level, setLevel] = useState(0)
  const [result, setResult] = useState(null) // { transcript, words, speaking_seconds, audioUrl }
  const [typing, setTyping] = useState(false)
  const [typed, setTyped] = useState('')
  const [editing, setEditing] = useState(false)
  const [edited, setEdited] = useState('')

  const recorderRef = useRef(null)
  const chunksRef = useRef([])
  const startedAtRef = useRef(0)
  const timerRef = useRef(null)
  const audioCtxRef = useRef(null)
  const rafRef = useRef(null)
  const audioUrlRef = useRef(null)

  const cleanup = useCallback(() => {
    clearInterval(timerRef.current)
    cancelAnimationFrame(rafRef.current)
    audioCtxRef.current?.close().catch(() => {})
    audioCtxRef.current = null
    if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current)
    audioUrlRef.current = null
  }, [])

  useEffect(() => cleanup, [cleanup])

  function startMeter(stream) {
    try {
      const ctx = new (window.AudioContext || window.webkitAudioContext)()
      audioCtxRef.current = ctx
      const source = ctx.createMediaStreamSource(stream)
      const analyserNode = ctx.createAnalyser()
      analyserNode.fftSize = 512
      source.connect(analyserNode)
      const buffer = new Uint8Array(analyserNode.frequencyBinCount)

      const tick = () => {
        analyserNode.getByteTimeDomainData(buffer)
        let peak = 0
        for (let i = 0; i < buffer.length; i++) {
          peak = Math.max(peak, Math.abs(buffer[i] - 128) / 128)
        }
        setLevel(peak)
        rafRef.current = requestAnimationFrame(tick)
      }
      tick()
    } catch {
      // The level meter is decorative; losing it must not stop the recording.
    }
  }

  async function startRecording() {
    setError('')
    setResult(null)
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      })
      const mimeType = pickMimeType()
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
      recorderRef.current = recorder
      chunksRef.current = []
      startedAtRef.current = Date.now()

      recorder.ondataavailable = e => { if (e.data.size > 0) chunksRef.current.push(e.data) }
      recorder.onstop = async () => {
        stream.getTracks().forEach(t => t.stop())
        clearInterval(timerRef.current)
        cancelAnimationFrame(rafRef.current)
        setLevel(0)

        const totalSeconds = (Date.now() - startedAtRef.current) / 1000
        const videoMetrics = analyzer?.stop?.() || null
        const type = mimeType || 'audio/webm'
        const blob = new Blob(chunksRef.current, { type })

        if (blob.size < 1000) {
          setError('That recording came out empty. Check your microphone input and try again.')
          setState('idle')
          return
        }

        setState('transcribing')
        try {
          const data = await transcribeAudio(blob, `answer.${extensionFor(type)}`)
          if (!data.transcript?.trim()) {
            setError('Nothing was picked up. Speak a little louder, or type your answer instead.')
            setState('idle')
            return
          }
          if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current)
          audioUrlRef.current = URL.createObjectURL(blob)

          setEdited(data.transcript)
          setEditing(false)
          setResult({
            transcript: data.transcript,
            words: data.words || [],
            speakingSeconds: data.speaking_seconds || 0,
            totalSeconds,
            video: videoMetrics,
            audioUrl: audioUrlRef.current,
          })
          setState('review')
        } catch (err) {
          setError(describeError(err))
          setState('idle')
        }
      }

      // Deliberately NOT timesliced. `start(500)` emits the container header in
      // the first chunk only and raw clusters afterwards; if any chunk is dropped
      // the concatenated blob has no parsable header and the decoder rejects it
      // outright ("Invalid data found when processing input"). We only need the
      // audio at the end, so one complete blob is both simpler and safer.
      recorder.start()
      analyzer?.start?.()
      startMeter(stream)
      setElapsed(0)
      timerRef.current = setInterval(
        () => setElapsed((Date.now() - startedAtRef.current) / 1000), 200
      )
      setState('recording')
      onRecordingChange?.(true)
    } catch {
      setError('Microphone access was denied. Allow it in your browser, or type your answer instead.')
      setTyping(true)
    }
  }

  function stopRecording() {
    if (recorderRef.current && state === 'recording') {
      recorderRef.current.stop()
      onRecordingChange?.(false)
    }
  }

  function submitRecorded() {
    if (!result) return
    const finalText = edited.trim() || result.transcript
    onSubmit({
      // What gets assessed, and separately what was actually said. Delivery
      // metrics are measured from the latter, so corrections cannot inflate them.
      transcript: finalText,
      spoken_transcript: result.transcript,
      total_seconds: result.totalSeconds,
      speaking_seconds: result.speakingSeconds || undefined,
      word_timings: result.words,
      video: result.video || undefined,
    })
    setResult(null)
    setEditing(false)
    setEdited('')
    setState('idle')
  }

  function submitTyped() {
    const text = typed.trim()
    if (text.length < 5) {
      setError('Write a little more before submitting.')
      return
    }
    // Typed answers get a neutral pace estimate so delivery scoring stays fair.
    const estimatedSeconds = (text.split(/\s+/).length / 140) * 60
    onSubmit({
      transcript: text,
      total_seconds: estimatedSeconds,
      speaking_seconds: estimatedSeconds,
      word_timings: [],
    })
    setTyped('')
    setTyping(false)
  }

  const isEdited = Boolean(result) && edited.trim() !== result.transcript.trim()

  if (typing) {
    return (
      <div className="w-full max-w-2xl">
        <textarea
          rows={7}
          autoFocus
          value={typed}
          onChange={e => setTyped(e.target.value)}
          placeholder="Type your answer as you would say it out loud…"
          className="field resize-none text-[15px] leading-relaxed"
        />
        <p className="mt-2.5 text-[11px] text-ink-3">
          Typed answers are graded on content and structure. Pace and filler metrics need audio.
        </p>
        {error && <ErrorNote message={error} />}
        <div className="mt-5 flex flex-wrap items-center gap-3">
          <button onClick={submitTyped} disabled={disabled} className="btn btn-primary">
            <Send className="h-3.5 w-3.5" /> Submit answer
          </button>
          <button
            onClick={() => { setTyping(false); setError('') }}
            className="btn btn-quiet"
          >
            Use my microphone instead
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="w-full">
      {state === 'idle' && (
        <div className="flex flex-wrap items-center gap-4">
          <button onClick={startRecording} disabled={disabled} className="btn btn-record btn-lg">
            <Mic className="h-4 w-4" /> Start answering
          </button>
          <button onClick={() => setTyping(true)} className="btn btn-quiet">
            <Keyboard className="h-3.5 w-3.5" /> Type instead
          </button>
        </div>
      )}

      {state === 'recording' && (
        <div className="flex flex-wrap items-center gap-5">
          <button onClick={stopRecording} className="btn btn-primary btn-lg">
            <Square className="h-3.5 w-3.5 fill-current" /> Done answering
          </button>

          <div className="flex items-center gap-3.5">
            <span className="h-2 w-2 animate-pulse rounded-full bg-clay" />
            <span className="text-lg font-medium text-ink tabular-nums">{formatClock(elapsed)}</span>
            <span className="flex h-5 items-center gap-[3px]" aria-hidden>
              {[0, 1, 2, 3, 4, 5, 6, 7, 8].map(i => (
                <span
                  key={i}
                  className="w-[2px] rounded-full bg-clay transition-[height] duration-75"
                  style={{
                    height: `${Math.max(3, Math.min(20, level * 26 * (1 - Math.abs(i - 4) * 0.13)))}px`,
                  }}
                />
              ))}
            </span>
          </div>

          <span className="text-xs text-ink-3">Aim for 60–120 seconds.</span>
        </div>
      )}

      {state === 'transcribing' && (
        <div className="flex items-center gap-2.5 text-sm text-ink-2">
          <Loader2 className="h-4 w-4 animate-spin" /> Transcribing your answer…
        </div>
      )}

      {state === 'review' && result && (
        <div className="w-full max-w-2xl">
          <div className="card p-6">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <span className="eyebrow">
                Your answer
                {isEdited && <span className="ml-2 normal-case tracking-normal text-clay">· edited</span>}
              </span>
              <div className="flex items-center gap-1">
                {result.audioUrl && (
                  <audio controls src={result.audioUrl} className="h-7 max-w-[190px]">
                    <track kind="captions" />
                  </audio>
                )}
                {editing ? (
                  <button onClick={() => setEditing(false)} className="btn btn-quiet text-[12px]">
                    <Check className="h-3.5 w-3.5" /> Done
                  </button>
                ) : (
                  <button onClick={() => setEditing(true)} className="btn btn-quiet text-[12px]">
                    <Pencil className="h-3.5 w-3.5" /> Edit
                  </button>
                )}
                {isEdited && (
                  <button
                    onClick={() => { setEdited(result.transcript); setEditing(false) }}
                    title="Restore the original transcription"
                    className="btn btn-quiet text-[12px]"
                  >
                    <Undo2 className="h-3.5 w-3.5" /> Revert
                  </button>
                )}
              </div>
            </div>

            {editing ? (
              <>
                <textarea
                  autoFocus
                  rows={Math.min(14, Math.max(5, Math.ceil(edited.length / 70)))}
                  value={edited}
                  onChange={e => setEdited(e.target.value)}
                  className="field resize-y text-[15px] leading-relaxed"
                />
                <p className="mt-2.5 text-[11px] leading-relaxed text-ink-3">
                  Fix anything the transcriber got wrong — names, tools, numbers. Your corrections
                  are what gets assessed. Pace and filler metrics stay measured from the audio, so
                  editing them out will not change your delivery score.
                </p>
              </>
            ) : (
              <p
                onDoubleClick={() => setEditing(true)}
                title="Double-click to edit"
                className="cursor-text whitespace-pre-wrap text-[15px] leading-relaxed text-ink"
              >
                {edited || result.transcript}
              </p>
            )}
          </div>

          {error && <ErrorNote message={error} />}

          <div className="mt-5 flex flex-wrap items-center gap-3">
            <button
              onClick={submitRecorded}
              disabled={disabled || !edited.trim()}
              className="btn btn-primary"
            >
              <Send className="h-3.5 w-3.5" /> Submit for assessment
            </button>
            <button
              onClick={() => { setResult(null); setEditing(false); setEdited(''); setState('idle') }}
              className="btn btn-secondary"
            >
              <RotateCcw className="h-3.5 w-3.5" /> Record again
            </button>
            <span className="text-[11px] text-ink-3">
              Play it back first — hearing your own answer is the fastest way to improve.
            </span>
          </div>
        </div>
      )}

      {state !== 'review' && error && <ErrorNote message={error} />}
    </div>
  )
}

function ErrorNote({ message }) {
  return (
    <div className="mt-4 rounded-md border border-rust/20 bg-rust-soft px-3.5 py-2.5 text-sm text-rust">
      {message}
    </div>
  )
}
