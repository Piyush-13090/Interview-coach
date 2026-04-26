"use client";
import { useState } from 'react'
import QuestionCard from './QuestionCard.jsx'
import RecordingControls from './RecordingControls.jsx'
import FeedbackPanel from './FeedbackPanel.jsx'
import { getQuestion, analyzeAnswer, checkStar } from '../../api.js'

export default function InterviewTab({
  jobDesc, resumeText, history, currentQuestion,
  onNewQuestion, onAnswerComplete, questionCount, totalQuestions
}) {
  const [loadingQ, setLoadingQ] = useState(false)
  const [phase, setPhase] = useState('start') // start | question | recording | processing | done
  const [lastAnalysis, setLastAnalysis] = useState(null)
  const [lastTranscript, setLastTranscript] = useState('')
  const [error, setError] = useState('')

  async function handleGetQuestion() {
    if (!jobDesc.trim()) { setError('Please enter a job description in the sidebar first.'); return }
    setError('')
    setLoadingQ(true)
    try {
      const q = await getQuestion(jobDesc + (resumeText ? '\n\nResume:\n' + resumeText : ''), history)
      onNewQuestion(q)
      setPhase('question')
      setLastAnalysis(null)
      setLastTranscript('')
    } catch {
      setError('Could not reach the backend. Make sure the FastAPI server is running on port 8000.')
    } finally {
      setLoadingQ(false)
    }
  }

  async function handleTranscriptReady(transcript, durationSeconds) {
    setPhase('processing')
    setLastTranscript(transcript)
    try {
      const [analysis, star] = await Promise.all([
        analyzeAnswer(transcript, durationSeconds),
        checkStar(transcript)
      ])
      setLastAnalysis({ ...analysis, star })
      onAnswerComplete(transcript, analysis, star)
      setPhase('done')
    } catch {
      setError('Analysis failed. Check that the backend is running.')
      setPhase('question')
    }
  }

  return (
    <div className="max-w-4xl mx-auto w-full flex flex-col items-center">
      {error && <div className="w-full bg-red-50 text-red-600 p-4 rounded-xl mb-6 text-sm font-medium border border-red-100">{error}</div>}

      {phase === 'start' && (
        <div className="flex flex-col items-center justify-center py-20 text-center animate-in fade-in duration-500">
          <h1 className="text-4xl md:text-5xl font-extrabold text-gray-900 tracking-tight mb-4">Ready when you are.</h1>
          <p className="text-lg text-gray-500 mb-10 max-w-lg">Make sure your job description is in the sidebar, then get your first question to start the simulation.</p>
          <button 
            className="bg-blue-600 hover:bg-blue-700 text-white px-8 py-4 rounded-full font-semibold text-lg transition-all shadow-md hover:shadow-lg disabled:opacity-70 disabled:cursor-not-allowed"
            onClick={handleGetQuestion} 
            disabled={loadingQ}
          >
            {loadingQ ? 'Loading…' : 'Get First Question'}
          </button>
        </div>
      )}

      {phase !== 'start' && currentQuestion && (
        <QuestionCard
          question={currentQuestion.question}
          tips={currentQuestion.tips}
          number={questionCount + 1}
        />
      )}

      {phase === 'question' && (
        <div className="w-full mt-8">
          <RecordingControls onTranscriptReady={handleTranscriptReady} />
        </div>
      )}

      {phase === 'processing' && (
        <div className="flex flex-col items-center justify-center py-16 animate-in fade-in duration-500">
          <div className="w-10 h-10 border-4 border-blue-200 border-t-blue-600 rounded-full animate-spin mb-4" />
          <span className="text-gray-500 font-medium">Analysing your answer…</span>
        </div>
      )}

      {phase === 'done' && lastAnalysis && (
        <div className="w-full mt-8 animate-in fade-in slide-in-from-bottom-4 duration-500">
          <FeedbackPanel analysis={lastAnalysis} transcript={lastTranscript} />
          <div className="flex justify-center mt-10">
            {questionCount < totalQuestions ? (
              <button 
                className="bg-gray-900 hover:bg-gray-800 text-white px-8 py-4 rounded-full font-semibold text-lg transition-all shadow-md hover:shadow-lg disabled:opacity-70"
                onClick={handleGetQuestion} 
                disabled={loadingQ}
              >
                {loadingQ ? 'Loading…' : 'Next Question →'}
              </button>
            ) : (
              <div className="bg-green-50 border border-green-200 p-8 rounded-2xl text-center w-full max-w-lg">
                <h3 className="text-2xl font-bold text-green-800 mb-2">Session Complete!</h3>
                <p className="text-green-700">You've answered all {totalQuestions} questions. Check the Report tab for your detailed performance summary.</p>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
