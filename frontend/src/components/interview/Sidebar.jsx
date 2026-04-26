"use client";
import { useRef } from 'react'
import { Upload, RotateCcw } from 'lucide-react'

export default function Sidebar({ jobDesc, setJobDesc, setResumeText, questionCount, totalQuestions, setTotalQuestions, onReset }) {
  const fileRef = useRef()
  const hasStarted = questionCount > 0

  async function handlePDF(e) {
    const file = e.target.files[0]
    if (!file) return
    const pdfjsLib = await import('pdfjs-dist')
    pdfjsLib.GlobalWorkerOptions.workerSrc = `https://cdnjs.cloudflare.com/ajax/libs/pdf.js/4.4.168/pdf.worker.min.mjs`
    const doc = await pdfjsLib.getDocument(URL.createObjectURL(file)).promise
    let text = ''
    for (let i = 1; i <= doc.numPages; i++) {
      const page = await doc.getPage(i)
      const content = await page.getTextContent()
      text += content.items.map(s => s.str).join(' ') + '\n'
    }
    setResumeText(text)
  }

  return (
    <aside className="w-80 bg-white border-r border-gray-200 flex flex-col h-full shrink-0 shadow-sm z-20 relative">
      <div className="p-6 border-b border-gray-100 flex items-center gap-3">
        <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center text-white font-bold text-xl">
          A
        </div>
        <span className="font-bold text-xl text-gray-900 tracking-tight">AI Coach</span>
      </div>

      <div className="flex-1 overflow-y-auto p-6 space-y-6">
        <div>
          <label className="block text-sm font-semibold text-gray-700 mb-2">Job Description</label>
          <textarea
            rows={8}
            placeholder="Paste the job description here…"
            value={jobDesc}
            onChange={e => setJobDesc(e.target.value)}
            disabled={hasStarted}
            className="w-full p-3 bg-gray-50 border border-gray-200 rounded-xl text-sm text-gray-800 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:bg-white transition-all resize-none disabled:opacity-60 disabled:cursor-not-allowed"
          />
        </div>

        <div>
          <label className="block text-sm font-semibold text-gray-700 mb-2">Number of Questions</label>
          <input
            type="number"
            min="1"
            max="20"
            value={totalQuestions}
            onChange={e => setTotalQuestions(parseInt(e.target.value) || 1)}
            disabled={hasStarted}
            className="w-full p-3 bg-gray-50 border border-gray-200 rounded-xl text-sm text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:bg-white transition-all disabled:opacity-60 disabled:cursor-not-allowed"
          />
        </div>

        <div>
          <label className="block text-sm font-semibold text-gray-700 mb-2">Resume (optional)</label>
          <button 
            onClick={() => fileRef.current.click()} 
            disabled={hasStarted}
            className="w-full flex items-center justify-center gap-2 p-3 bg-white border-2 border-dashed border-gray-300 rounded-xl text-sm font-medium text-gray-600 hover:border-blue-500 hover:text-blue-600 transition-colors disabled:opacity-60 disabled:cursor-not-allowed disabled:hover:border-gray-300 disabled:hover:text-gray-600"
          >
            <Upload className="w-4 h-4" />
            Upload PDF
          </button>
          <input ref={fileRef} type="file" accept=".pdf" className="hidden" onChange={handlePDF} />
        </div>
      </div>

      <div className="p-6 bg-gray-50 border-t border-gray-200">
        <div className="flex justify-between items-end mb-4">
          <div>
            <div className="text-3xl font-bold text-gray-900 tracking-tight">{questionCount} <span className="text-gray-400 text-xl font-normal">/ {totalQuestions}</span></div>
            <div className="text-xs font-semibold text-gray-500 uppercase tracking-wider mt-1">Progress</div>
          </div>
        </div>
        
        {hasStarted && (
          <button 
            onClick={onReset}
            className="w-full flex items-center justify-center gap-2 p-3 bg-white border border-gray-200 rounded-xl text-sm font-semibold text-red-600 hover:bg-red-50 hover:border-red-200 transition-colors"
          >
            <RotateCcw className="w-4 h-4" />
            Reset Session
          </button>
        )}
      </div>
    </aside>
  )
}
