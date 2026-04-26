"use client";
import { useState, useRef } from 'react'
import { transcribeAudio } from '../../api.js'
import { Mic, Square, Loader2 } from 'lucide-react'

export default function RecordingControls({ onTranscriptReady }) {
  const [state, setState] = useState('idle') // idle | recording | transcribing
  const [transcript, setTranscript] = useState('')
  const [error, setError] = useState('')
  const mediaRecorderRef = useRef(null)
  const chunksRef = useRef([])
  const startTimeRef = useRef(null)

  async function startRecording() {
    setError('')
    setTranscript('')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const mr = new MediaRecorder(stream, { mimeType: 'audio/webm' })
      mediaRecorderRef.current = mr
      chunksRef.current = []
      startTimeRef.current = Date.now()

      mr.ondataavailable = e => {
        if (e.data.size > 0) chunksRef.current.push(e.data)
      }

      mr.onstop = async () => {
        stream.getTracks().forEach(t => t.stop())
        const duration = (Date.now() - startTimeRef.current) / 1000
        const blob = new Blob(chunksRef.current, { type: 'audio/webm' })
        setState('transcribing')
        try {
          const result = await transcribeAudio(blob)
          setTranscript(result.transcript)
          onTranscriptReady(result.transcript, duration)
        } catch {
          setError('Transcription failed. Is the backend running?')
          setState('idle')
        }
      }

      mr.start(250)
      setState('recording')
    } catch (err) {
      setError('Microphone access denied. Please allow microphone access in your browser.')
    }
  }

  function stopRecording() {
    if (mediaRecorderRef.current && state === 'recording') {
      mediaRecorderRef.current.stop()
    }
  }

  return (
    <div className="w-full flex flex-col items-center animate-in fade-in duration-500">
      <div className="flex items-center justify-center gap-4 mb-6">
        {state === 'idle' && (
          <button 
            className="flex items-center gap-2 bg-rose-600 hover:bg-rose-700 text-white px-8 py-4 rounded-full font-semibold text-lg transition-all shadow-md hover:shadow-lg hover:-translate-y-0.5"
            onClick={startRecording}
          >
            <Mic className="w-5 h-5" /> Start Recording
          </button>
        )}

        {state === 'recording' && (
          <div className="flex items-center gap-6">
            <div className="flex items-center gap-3 bg-rose-50 border border-rose-200 px-6 py-3 rounded-full text-rose-700 font-medium">
              <span className="w-3 h-3 bg-rose-600 rounded-full animate-pulse" />
              Recording…
            </div>
            <button 
              className="flex items-center gap-2 bg-gray-900 hover:bg-gray-800 text-white px-8 py-3 rounded-full font-semibold text-lg transition-all shadow-md hover:shadow-lg"
              onClick={stopRecording}
            >
              <Square className="w-4 h-4 fill-current" /> Stop
            </button>
          </div>
        )}

        {state === 'transcribing' && (
          <div className="flex items-center gap-3 bg-blue-50 border border-blue-200 px-6 py-3 rounded-full text-blue-700 font-medium">
            <Loader2 className="w-5 h-5 animate-spin" />
            Transcribing…
          </div>
        )}
      </div>

      {error && <div className="text-red-600 bg-red-50 px-4 py-2 rounded-lg border border-red-100 mb-4">{error}</div>}

      {transcript && (
        <div className="w-full max-w-3xl bg-gray-50 border border-gray-200 rounded-xl p-6 text-left">
          <span className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-2 block">Your answer</span>
          <p className="text-gray-800 text-lg leading-relaxed">{transcript}</p>
        </div>
      )}
    </div>
  )
}
