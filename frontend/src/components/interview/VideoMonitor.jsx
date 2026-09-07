"use client";
import { useCallback, useEffect, useRef, useState } from 'react'
import { VideoOff, AlertTriangle } from 'lucide-react'
import { FaceAnalyzer } from '../../lib/faceAnalyzer.js'

/**
 * Camera preview with live composure indicators.
 *
 * The analyser instance is handed back to the parent via `onReady` so recording
 * start/stop can drive sampling — video metrics are scoped to a single answer.
 */
export default function VideoMonitor({ enabled, onReady, onError, recording }) {
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const analyzerRef = useRef(null)
  // Held in refs so a parent re-render never restarts the camera.
  const onReadyRef = useRef(onReady)
  const onErrorRef = useRef(onError)

  // Starts at 'loading': the parent only mounts this component when the camera
  // is wanted, so there is no idle state to write from inside the effect.
  const [status, setStatus] = useState('loading') // loading | live | denied | unsupported
  const [live, setLive] = useState({ facePresent: false, eyeContact: false, smiling: false })
  const [notice, setNotice] = useState('')

  useEffect(() => {
    onReadyRef.current = onReady
    onErrorRef.current = onError
  }, [onReady, onError])

  const teardown = useCallback(() => {
    analyzerRef.current?.dispose()
    analyzerRef.current = null
    streamRef.current?.getTracks().forEach(t => t.stop())
    streamRef.current = null
    if (videoRef.current) videoRef.current.srcObject = null
  }, [])

  useEffect(() => {
    if (!enabled) return undefined

    let cancelled = false

    async function boot() {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
          audio: false, // audio is captured separately by the recorder
        })
        if (cancelled) {
          stream.getTracks().forEach(t => t.stop())
          return
        }
        streamRef.current = stream
        if (videoRef.current) {
          videoRef.current.srcObject = stream
          await videoRef.current.play().catch(() => {})
        }

        const analyzer = new FaceAnalyzer()
        const ok = await analyzer.init()
        if (cancelled) { analyzer.dispose(); return }

        analyzerRef.current = analyzer
        if (!ok) {
          setStatus('unsupported')
          setNotice(analyzer.unsupportedReason || 'Face analysis could not load. The camera still works.')
          onReadyRef.current?.(null)
          return
        }

        analyzer.attach(videoRef.current)
        analyzer.subscribe(sample => !cancelled && setLive(sample))
        setStatus('live')
        setNotice('')
        onReadyRef.current?.(analyzer)
      } catch (err) {
        if (cancelled) return
        setStatus('denied')
        const message =
          err?.name === 'NotAllowedError'
            ? 'Camera access was denied. The interview continues with audio only.'
            : 'No camera available. The interview continues with audio only.'
        setNotice(message)
        onErrorRef.current?.(message)
        onReadyRef.current?.(null)
      }
    }

    boot()
    return () => {
      cancelled = true
      teardown()
      // The parent is holding a now-disposed analyser; clear it.
      onReadyRef.current?.(null)
    }
  }, [enabled, teardown])

  if (!enabled) return null

  return (
    <div className="w-full lg:w-[268px]">
      <div className="relative aspect-[4/3] overflow-hidden rounded-lg border border-line bg-ink">
        <video
          ref={videoRef}
          muted
          playsInline
          // Mirrored so it reads like a mirror, which is what people expect.
          className="h-full w-full scale-x-[-1] object-cover"
        />

        {status === 'loading' && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-2.5 bg-ink text-ink-4">
            <div className="h-5 w-5 animate-spin rounded-full border-2 border-white/20 border-t-white/70" />
            <span className="text-[11px]">Starting camera…</span>
          </div>
        )}

        {status === 'denied' && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-2.5 bg-ink p-6 text-center text-ink-4">
            <VideoOff className="h-5 w-5" />
            <span className="text-[11px] leading-relaxed">{notice}</span>
          </div>
        )}

        {status === 'live' && (
          <>
            {recording && (
              <span className="absolute left-3 top-3 inline-flex items-center gap-1.5 rounded-sm bg-clay px-2 py-1 text-[10px] font-semibold uppercase tracking-[0.08em] text-white">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-white" />
                Analysing
              </span>
            )}
            <div className="absolute inset-x-0 bottom-0 flex items-center gap-4 bg-gradient-to-t from-black/70 to-transparent px-3.5 pb-3 pt-8">
              <Signal on={live.facePresent} onLabel="In frame" offLabel="Out of frame" />
              <Signal on={live.eyeContact} onLabel="Eye contact" offLabel="Looking away" />
            </div>
          </>
        )}
      </div>

      {status === 'unsupported' && (
        <p className="mt-3 flex items-start gap-2 rounded-md border border-ochre/20 bg-ochre-soft px-3 py-2 text-[11px] leading-relaxed text-ochre">
          <AlertTriangle className="mt-px h-3.5 w-3.5 shrink-0" />
          {notice}
        </p>
      )}

      <p className="mt-3 text-[11px] leading-relaxed text-ink-3">
        Analysed in your browser. Only summary numbers reach the server — no frames
        or recordings are uploaded.
      </p>
    </div>
  )
}

function Signal({ on, onLabel, offLabel }) {
  return (
    <span className="flex items-center gap-1.5 text-[11px] font-medium text-white/85">
      <span className={`h-1.5 w-1.5 rounded-full ${on ? 'bg-white' : 'bg-white/30'}`} />
      {on ? onLabel : offLabel}
    </span>
  )
}
