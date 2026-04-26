"use client";

export default function QuestionCard({ question, tips, number }) {
  return (
    <div className="bg-white border border-gray-200 rounded-2xl p-8 shadow-sm w-full max-w-3xl mx-auto mb-8 animate-in fade-in slide-in-from-bottom-4 duration-500">
      <div className="flex items-center gap-3 mb-6">
        <span className="bg-blue-100 text-blue-700 font-bold px-3 py-1 rounded-full text-sm">
          Q{number}
        </span>
        <span className="bg-rose-100 text-rose-700 font-medium px-3 py-1 rounded-full text-xs uppercase tracking-wider">
          Interview Question
        </span>
      </div>
      <h2 className="text-2xl md:text-3xl font-bold text-gray-900 mb-6 leading-relaxed">
        {question}
      </h2>
      {tips && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 flex gap-3 items-start">
          <span className="bg-amber-200 text-amber-800 font-bold px-2 py-1 rounded text-xs uppercase tracking-wider shrink-0 mt-0.5">
            Tip
          </span>
          <span className="text-amber-800 text-sm">{tips}</span>
        </div>
      )}
    </div>
  )
}
