"use client";

function scoreColor(val, max = 10) {
  const pct = val / max
  if (pct >= 0.7) return 'text-green-700 bg-green-100 border-green-200'
  if (pct >= 0.4) return 'text-amber-700 bg-amber-100 border-amber-200'
  return 'text-rose-700 bg-rose-100 border-rose-200'
}

function paceLabel(label) {
  if (label === 'good') return { text: 'Good pace', cls: 'text-green-600' }
  if (label === 'fast') return { text: 'Too fast', cls: 'text-rose-600' }
  return { text: 'Too slow', cls: 'text-amber-600' }
}

export default function FeedbackPanel({ analysis, transcript }) {
  if (!analysis) return null
  const { filler_count, sentiment_label, pace_label: pl, pace_wpm, star, fillers } = analysis
  const starScore = star?.score ?? null
  const pace = paceLabel(pl)
  const topFillers = Object.entries(fillers || {})
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3)

  return (
    <div className="w-full max-w-4xl bg-white border border-gray-200 rounded-2xl shadow-sm overflow-hidden mb-8">
      <div className="bg-gray-50 border-b border-gray-200 px-6 py-4 flex items-center justify-between">
        <h3 className="font-bold text-gray-900 text-lg">Answer Feedback</h3>
        {starScore !== null && (
          <div className={`px-4 py-1.5 rounded-full font-bold text-sm border ${scoreColor(starScore)}`}>
            STAR Score: {starScore}/10
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-gray-100 border-b border-gray-100">
        <div className="p-6 flex flex-col items-center text-center">
          <span className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-2">Sentiment</span>
          <span className={`text-2xl font-bold capitalize ${sentiment_label === 'positive' ? 'text-green-600' : sentiment_label === 'negative' ? 'text-rose-600' : 'text-amber-600'}`}>
            {sentiment_label}
          </span>
        </div>
        <div className="p-6 flex flex-col items-center text-center">
          <span className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-2">Pace</span>
          <span className={`text-2xl font-bold ${pace.cls}`}>{pace.text}</span>
          <span className="text-sm font-medium text-gray-400 mt-1">{Math.round(pace_wpm)} wpm</span>
        </div>
        <div className="p-6 flex flex-col items-center text-center">
          <span className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-2">Filler words</span>
          <span className={`text-2xl font-bold ${filler_count <= 3 ? 'text-green-600' : filler_count <= 7 ? 'text-amber-600' : 'text-rose-600'}`}>
            {filler_count}
          </span>
          {topFillers.length > 0 && (
            <span className="text-sm font-medium text-gray-400 mt-1">{topFillers.map(([w, c]) => `"${w}" ×${c}`).join(', ')}</span>
          )}
        </div>
      </div>

      {star?.feedback && (
        <div className="p-6 bg-blue-50/50">
          <span className="text-sm font-bold text-blue-800 uppercase tracking-wider mb-3 block">STAR Method Feedback</span>
          <p className="text-gray-800 leading-relaxed">{star.feedback}</p>
        </div>
      )}
    </div>
  )
}
