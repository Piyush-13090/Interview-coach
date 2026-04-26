"use client";

import { useState } from 'react';
import Sidebar from '@/components/interview/Sidebar.jsx';
import InterviewTab from '@/components/interview/InterviewTab.jsx';
import ReportTab from '@/components/interview/ReportTab.jsx';


export default function InterviewApp() {
  const [tab, setTab] = useState('interview');
  const [jobDesc, setJobDesc] = useState('');
  const [resumeText, setResumeText] = useState('');
  const [history, setHistory] = useState<any[]>([]);
  const [analyses, setAnalyses] = useState<any[]>([]);
  const [transcripts, setTranscripts] = useState<any[]>([]);
  const [currentQuestion, setCurrentQuestion] = useState<any>(null);
  const [questionCount, setQuestionCount] = useState(0);
  const [totalQuestions, setTotalQuestions] = useState(5);

  function onAnswerComplete(transcript: any, analysis: any, starResult: any) {
    const updatedHistory: any = [
      ...history,
      { role: 'assistant', content: currentQuestion?.question || '' },
      { role: 'user', content: transcript }
    ];
    setHistory(updatedHistory);
    setAnalyses((prev: any) => [...prev, { ...analysis, star: starResult }]);
    setTranscripts((prev: any) => [...prev, transcript]);
    setQuestionCount(q => q + 1);
  }

  function onNewQuestion(q: any) {
    setCurrentQuestion(q);
  }

  function resetSession() {
    setHistory([]);
    setAnalyses([]);
    setTranscripts([]);
    setCurrentQuestion(null);
    setQuestionCount(0);
  }

  return (
    <div className="app-shell h-screen w-full bg-[#f8f9fa] text-[#2c3e50] font-sans flex overflow-hidden">
      <Sidebar
        jobDesc={jobDesc}
        setJobDesc={setJobDesc}
        setResumeText={setResumeText}
        questionCount={questionCount}
        totalQuestions={totalQuestions}
        setTotalQuestions={setTotalQuestions}
        onReset={resetSession}
      />
      <div className="main-area flex-1 flex flex-col relative h-full">
        <header className="top-bar flex items-center justify-between p-4 bg-white border-b border-[#e2e8f0] sticky top-0 z-10 shadow-sm">
          <span className="brand font-bold text-[#2c3e50] text-xl tracking-tight">AI Interview Coach</span>
          <div className="tabs flex gap-2">
            <button
              className={`tab-btn px-4 py-2 rounded-md font-medium text-sm transition-colors border-none cursor-pointer ${tab === 'interview' ? 'bg-[#3498db] text-white shadow-sm' : 'bg-transparent text-[#64748b] hover:bg-[#f1f5f9]'}`}
              onClick={() => setTab('interview')}
            >Interview</button>
            <button
              className={`tab-btn px-4 py-2 rounded-md font-medium text-sm transition-colors border-none cursor-pointer ${tab === 'report' ? 'bg-[#3498db] text-white shadow-sm' : 'bg-transparent text-[#64748b] hover:bg-[#f1f5f9]'}`}
              onClick={() => setTab('report')}
              disabled={analyses.length === 0}
            >Report {analyses.length > 0 && `(${analyses.length})`}</button>
          </div>
        </header>

        <div className="tab-content flex-1 overflow-y-auto p-4 md:p-6 pb-24">
          {tab === 'interview' ? (
            <InterviewTab
              jobDesc={jobDesc}
              resumeText={resumeText}
              history={history}
              currentQuestion={currentQuestion}
              onNewQuestion={onNewQuestion}
              onAnswerComplete={onAnswerComplete}
              questionCount={questionCount}
              totalQuestions={totalQuestions}
            />
          ) : (
            <ReportTab analyses={analyses} transcripts={transcripts} />
          )}
        </div>
      </div>
    </div>
  );
}
