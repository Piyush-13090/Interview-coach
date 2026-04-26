"use client";
import { useState, useEffect } from 'react'
import { getReport } from '../../api.js'
import { Download, Loader2 } from 'lucide-react'

export default function ReportTab({ analyses, transcripts }) {
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (analyses.length === 0) return
    setLoading(true)
    setError('')
    getReport(analyses, transcripts)
      .then(setReport)
      .catch(() => setError('Could not generate report. Check the backend.'))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return (
    <div className="flex flex-col items-center justify-center py-20 text-gray-500 animate-in fade-in duration-500">
      <Loader2 className="w-10 h-10 animate-spin text-blue-600 mb-4" />
      <span className="font-medium text-lg">Generating your session report…</span>
    </div>
  )

  if (error) return <div className="max-w-3xl mx-auto mt-10 bg-red-50 text-red-600 p-6 rounded-xl border border-red-100 font-medium">{error}</div>
  if (!report) return null

  const { overall_score, strengths, improvements, summary, avg_pace_wpm, avg_sentiment, total_fillers, top_fillers } = report

  const downloadReport = () => {
    const text = `
CAREERPILOT INTERVIEW REPORT
----------------------------
Overall Score: ${overall_score}/100
Questions Answered: ${analyses.length}

SUMMARY
${summary}

STRENGTHS
${strengths?.map(s => `- ${s}`).join('\n') || 'None noted'}

IMPROVEMENTS
${improvements?.map(s => `- ${s}`).join('\n') || 'None noted'}

METRICS
- Average Pace: ${Math.round(avg_pace_wpm)} wpm
- Sentiment: ${avg_sentiment >= 0.1 ? 'Positive' : avg_sentiment <= -0.1 ? 'Negative' : 'Neutral'}
- Total Filler Words: ${total_fillers}
- Top Fillers: ${top_fillers?.map(([w, c]) => `"${w}" (${c}x)`).join(', ') || 'None'}

TRANSCRIPTS
${transcripts.map((t, i) => `\nQuestion ${i + 1}:\n${t}`).join('\n')}
    `.trim();

    const blob = new Blob([text], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `Interview_Report_${new Date().toISOString().split('T')[0]}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="max-w-5xl mx-auto w-full space-y-8 pb-12 animate-in fade-in slide-in-from-bottom-4 duration-500">
      <div className="bg-white border border-gray-200 rounded-3xl p-8 md:p-12 shadow-sm flex flex-col md:flex-row items-center md:items-start gap-8 justify-between relative overflow-hidden">
        <div className="absolute top-0 right-0 w-64 h-64 bg-blue-50 rounded-full blur-3xl -translate-y-1/2 translate-x-1/3"></div>
        
        <div className="flex flex-col md:flex-row items-center gap-8 relative z-10">
          <div className="relative w-32 h-32 flex items-center justify-center shrink-0">
            <svg className="absolute inset-0 w-full h-full transform -rotate-90" viewBox="0 0 100 100">
              <circle cx="50" cy="50" r="45" fill="none" stroke="#f1f5f9" strokeWidth="8" />
              <circle cx="50" cy="50" r="45" fill="none" stroke={overall_score >= 80 ? '#22c55e' : overall_score >= 60 ? '#f59e0b' : '#ef4444'} strokeWidth="8" strokeDasharray={`${overall_score * 2.83} 283`} className="transition-all duration-1000 ease-out" />
            </svg>
            <div className="flex flex-col items-center">
              <span className="text-4xl font-extrabold text-gray-900 leading-none">{overall_score}</span>
              <span className="text-sm font-bold text-gray-400 uppercase tracking-wider">Score</span>
            </div>
          </div>
          <div className="text-center md:text-left">
            <h2 className="text-3xl font-extrabold text-gray-900 mb-2">Session Complete</h2>
            <p className="text-gray-500 text-lg">{analyses.length} question{analyses.length !== 1 ? 's' : ''} answered</p>
          </div>
        </div>
        
        <button 
          onClick={downloadReport}
          className="relative z-10 flex items-center gap-2 bg-blue-600 hover:bg-blue-700 text-white px-6 py-3 rounded-full font-semibold transition-all shadow-md hover:shadow-lg hover:-translate-y-0.5 shrink-0"
        >
          <Download className="w-4 h-4" />
          Download Report
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-white border border-gray-200 rounded-2xl p-6 shadow-sm">
          <span className="text-xs font-bold text-gray-400 uppercase tracking-wider block mb-2">Avg pace</span>
          <span className="text-2xl font-bold text-gray-900">{Math.round(avg_pace_wpm)} <span className="text-lg text-gray-500 font-medium">wpm</span></span>
        </div>
        <div className="bg-white border border-gray-200 rounded-2xl p-6 shadow-sm">
          <span className="text-xs font-bold text-gray-400 uppercase tracking-wider block mb-2">Avg sentiment</span>
          <span className={`text-2xl font-bold capitalize ${avg_sentiment >= 0.1 ? 'text-green-600' : avg_sentiment <= -0.1 ? 'text-rose-600' : 'text-gray-700'}`}>
            {avg_sentiment >= 0.1 ? 'Positive' : avg_sentiment <= -0.1 ? 'Negative' : 'Neutral'}
          </span>
        </div>
        <div className="bg-white border border-gray-200 rounded-2xl p-6 shadow-sm">
          <span className="text-xs font-bold text-gray-400 uppercase tracking-wider block mb-2">Total fillers</span>
          <span className={`text-2xl font-bold ${total_fillers <= analyses.length * 2 ? 'text-green-600' : 'text-rose-600'}`}>{total_fillers}</span>
        </div>
      </div>

      {summary && (
        <div className="bg-white border border-gray-200 rounded-2xl p-8 shadow-sm">
          <span className="text-xs font-bold text-gray-400 uppercase tracking-wider block mb-4 border-b border-gray-100 pb-2">Summary</span>
          <p className="text-gray-800 text-lg leading-relaxed">{summary}</p>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
        {strengths?.length > 0 && (
          <div className="bg-green-50 border border-green-100 rounded-2xl p-8 shadow-sm">
            <span className="text-xs font-bold text-green-700 uppercase tracking-wider block mb-4 border-b border-green-200/50 pb-2">Strengths</span>
            <ul className="space-y-3">
              {strengths.map((s, i) => (
                <li key={i} className="flex gap-3 text-green-900 leading-relaxed">
                  <span className="text-green-500 font-bold shrink-0">✓</span>
                  {s}
                </li>
              ))}
            </ul>
          </div>
        )}
        {improvements?.length > 0 && (
          <div className="bg-rose-50 border border-rose-100 rounded-2xl p-8 shadow-sm">
            <span className="text-xs font-bold text-rose-700 uppercase tracking-wider block mb-4 border-b border-rose-200/50 pb-2">Areas for Improvement</span>
            <ul className="space-y-3">
              {improvements.map((s, i) => (
                <li key={i} className="flex gap-3 text-rose-900 leading-relaxed">
                  <span className="text-rose-500 font-bold shrink-0">→</span>
                  {s}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {top_fillers?.length > 0 && (
        <div className="bg-white border border-gray-200 rounded-2xl p-8 shadow-sm">
          <span className="text-xs font-bold text-gray-400 uppercase tracking-wider block mb-4 border-b border-gray-100 pb-2">Top filler words used</span>
          <div className="flex flex-wrap gap-3">
            {top_fillers.map(([w, c]) => (
              <div key={w} className="bg-gray-100 text-gray-700 px-4 py-2 rounded-full font-medium flex items-center gap-2">
                "{w}" <span className="bg-gray-200 text-gray-600 px-2 py-0.5 rounded-full text-sm font-bold">{c}×</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
