"use client";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'

/**
 * Speaks the interviewer's questions aloud via the browser's speech synthesis.
 *
 * Hearing the question rather than reading it is most of what makes a practice
 * session feel like an interview, and it costs nothing.
 */

const PREFERRED_VOICES = [
  'Google UK English Male', 'Google US English', 'Microsoft Guy', 'Microsoft Aria',
  'Daniel', 'Samantha', 'Alex',
]

const NO_SUBSCRIBE = () => () => {}
const hasSynthesis = () => typeof window !== 'undefined' && !!window.speechSynthesis

export function useSpeech(enabled = true) {
  // Read the browser capability without a state write, so the server render
  // ("not supported") and the first client render agree.
  const supported = useSyncExternalStore(NO_SUBSCRIBE, hasSynthesis, () => false)
  const [speaking, setSpeaking] = useState(false)
  const voiceRef = useRef(null)
  const utteranceRef = useRef(null)

  useEffect(() => {
    if (!hasSynthesis()) return

    const pickVoice = () => {
      const voices = window.speechSynthesis.getVoices()
      if (!voices.length) return
      voiceRef.current =
        PREFERRED_VOICES.map(name => voices.find(v => v.name === name)).find(Boolean) ||
        voices.find(v => v.lang?.startsWith('en') && !v.name.includes('Google Deutsch')) ||
        voices[0]
    }

    pickVoice()
    // Voices load asynchronously in Chrome.
    window.speechSynthesis.addEventListener('voiceschanged', pickVoice)
    return () => {
      window.speechSynthesis.removeEventListener('voiceschanged', pickVoice)
      window.speechSynthesis.cancel()
    }
  }, [])

  const cancel = useCallback(() => {
    if (typeof window === 'undefined' || !window.speechSynthesis) return
    window.speechSynthesis.cancel()
    setSpeaking(false)
  }, [])

  const speak = useCallback((text, { onEnd } = {}) => {
    if (!enabled || !text || typeof window === 'undefined' || !window.speechSynthesis) {
      onEnd?.()
      return
    }
    window.speechSynthesis.cancel()

    const utterance = new SpeechSynthesisUtterance(String(text))
    if (voiceRef.current) utterance.voice = voiceRef.current
    utterance.rate = 0.98   // a touch under default reads as measured, not rushed
    utterance.pitch = 1.0
    utterance.volume = 1.0
    utterance.onstart = () => setSpeaking(true)
    utterance.onend = () => { setSpeaking(false); onEnd?.() }
    utterance.onerror = () => { setSpeaking(false); onEnd?.() }

    utteranceRef.current = utterance
    window.speechSynthesis.speak(utterance)
  }, [enabled])

  return { supported, speaking, speak, cancel }
}
