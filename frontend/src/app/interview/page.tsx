"use client";

import { useCallback, useEffect, useState } from 'react';
import Sidebar from '@/components/interview/Sidebar.jsx';
import InterviewTab from '@/components/interview/InterviewTab.jsx';
import ReportTab from '@/components/interview/ReportTab.jsx';
import HistoryTab from '@/components/interview/HistoryTab.jsx';
import { readSession, getHealth } from '@/api.js';

const STORAGE_KEY = 'careerpilot:active-session';
const SETTINGS_KEY = 'careerpilot:settings';

// Free hosting tiers suspend idle services and take up to a minute to wake.
// A single health check would report a perfectly healthy backend as dead, so
// retry across that window before giving up.
const WAKE_RETRY_DELAYS_MS = [2000, 5000, 10000, 20000, 30000];

const sleep = (ms: number) => new Promise(resolve => setTimeout(resolve, ms));

async function waitForBackend(
  onAttempt: (attempt: number, total: number) => void,
): Promise<{ llm_configured: boolean } | null> {
  const total = WAKE_RETRY_DELAYS_MS.length + 1;
  for (let attempt = 0; attempt <= WAKE_RETRY_DELAYS_MS.length; attempt++) {
    try {
      return await getHealth();
    } catch {
      if (attempt === WAKE_RETRY_DELAYS_MS.length) return null;
      onAttempt(attempt + 1, total);
      await sleep(WAKE_RETRY_DELAYS_MS[attempt]);
    }
  }
  return null;
}

type Role = {
  title?: string;
  seniority?: string;
  domain?: string;
  skills?: { name: string; importance: number; category: string }[];
};

type Question = {
  question_id: string;
  text: string;
  tips?: string;
  kind?: string;
  is_followup?: boolean;
  probe_kind?: string;
  index?: number;
  total?: number;
};

type Progress = {
  answered_topics: number;
  total_topics: number;
  answered_turns: number;
  followups: number;
};

type SessionState = {
  id: string;
  role?: Role;
  question: Question | null;
  pendingNext?: Question | null;
  totalQuestions?: number;
  blueprint?: unknown[];
  resumeGaps?: string[];
  progress?: Progress;
  parentQuestion?: string;
};

type Settings = {
  jobDesc: string;
  resumeText: string;
  mode: string;
  difficulty: string;
  numQuestions: number;
  enableFollowups: boolean;
  enableVideo: boolean;
  enableTts: boolean;
};

const DEFAULT_SETTINGS: Settings = {
  jobDesc: '',
  resumeText: '',
  mode: 'mixed',
  difficulty: 'adaptive',
  numQuestions: 5,
  enableFollowups: true,
  enableVideo: true,
  enableTts: true,
};

/** Read saved preferences during initialisation; the server render falls back
 *  to defaults, and the app shows a spinner until restoration finishes, so the
 *  two initial renders never disagree on visible markup. */
function loadSettings(): Settings {
  if (typeof window === 'undefined') return DEFAULT_SETTINGS;
  try {
    const saved = window.localStorage.getItem(SETTINGS_KEY);
    return saved ? { ...DEFAULT_SETTINGS, ...JSON.parse(saved) } : DEFAULT_SETTINGS;
  } catch {
    return DEFAULT_SETTINGS;
  }
}

export default function InterviewApp() {
  const [tab, setTab] = useState<'interview' | 'report' | 'history'>('interview');
  const [settings, setSettings] = useState<Settings>(loadSettings);
  const [session, setSession] = useState<SessionState | null>(null);
  const [reportSessionId, setReportSessionId] = useState<string>('');
  const [restoring, setRestoring] = useState(true);
  const [backendDown, setBackendDown] = useState(false);
  const [modelMissing, setModelMissing] = useState(false);
  const [waking, setWaking] = useState(0);

  // Restore any interview that was in progress.
  useEffect(() => {
    const savedId = (() => {
      try { return localStorage.getItem(STORAGE_KEY); } catch { return null; }
    })();

    async function restore() {
      const health = await waitForBackend(attempt => setWaking(attempt));
      if (!health) {
        setBackendDown(true);
        setRestoring(false);
        return;
      }
      setWaking(0);
      setModelMissing(!health.llm_configured);

      if (!savedId) { setRestoring(false); return; }
      try {
        const data = await readSession(savedId);
        if (data.status === 'finished') {
          setReportSessionId(savedId);
          setSession({ id: savedId, role: data.role, question: null, progress: data.progress });
        } else {
          setSession({
            id: savedId,
            role: data.role,
            question: data.question,
            totalQuestions: data.total_questions,
            progress: data.progress,
            parentQuestion: '',
          });
        }
      } catch {
        // The session is gone server-side; start clean.
        try { localStorage.removeItem(STORAGE_KEY); } catch { /* ignore */ }
      } finally {
        setRestoring(false);
      }
    }

    restore();
  }, []);

  // Persist preferences (but not the resume text, which can be large).
  useEffect(() => {
    try {
      // The resume text is skipped deliberately: it can be large and is the
      // most sensitive thing on the page.
      const { resumeText: _omitted, ...persistable } = settings;
      void _omitted;
      localStorage.setItem(SETTINGS_KEY, JSON.stringify(persistable));
    } catch {
      /* ignore */
    }
  }, [settings]);

  useEffect(() => {
    try {
      if (session?.id) localStorage.setItem(STORAGE_KEY, session.id);
      else localStorage.removeItem(STORAGE_KEY);
    } catch {
      /* ignore */
    }
  }, [session?.id]);

  const reset = useCallback(() => {
    setSession(null);
    setReportSessionId('');
    setTab('interview');
    try { localStorage.removeItem(STORAGE_KEY); } catch { /* ignore */ }
  }, []);

  const openReport = useCallback((id: string) => {
    setReportSessionId(id);
    setTab('report');
  }, []);

  const started = Boolean(session?.id);
  const canSeeReport = Boolean(reportSessionId || (started && (session?.progress?.answered_turns ?? 0) > 0));

  if (restoring) {
    return (
      <div className="flex h-screen w-full flex-col items-center justify-center gap-5 bg-paper">
        <div className="h-6 w-6 animate-spin rounded-full border-2 border-line-2 border-t-ink" />
        {waking > 0 && (
          <p className="max-w-xs text-center text-[13px] leading-relaxed text-ink-3">
            Waking the server up — free hosting suspends it when idle. This can take
            about a minute the first time.
          </p>
        )}
      </div>
    );
  }

  return (
    <div className="app-shell flex min-h-screen w-full flex-col bg-paper text-ink md:h-screen md:flex-row md:overflow-hidden">
      <Sidebar
        settings={settings}
        setSettings={setSettings}
        started={started}
        progress={session?.progress}
        role={session?.role}
        onReset={reset}
        starting={false}
      />

      <div className="main-area relative flex min-w-0 flex-1 flex-col md:h-full">
        <header className="top-bar sticky top-0 z-10 flex items-center justify-between gap-4 border-b border-line bg-paper/90 px-5 py-3.5 backdrop-blur-md print:hidden">
          <div className="min-w-0">
            {session?.role?.title ? (
              <>
                <p className="eyebrow leading-none">Interview</p>
                <p className="mt-1 truncate text-sm font-semibold text-ink">{session.role.title}</p>
              </>
            ) : (
              <p className="font-display text-xl leading-none text-ink">Interview</p>
            )}
          </div>
          <nav className="tabs flex shrink-0 items-center gap-0.5 rounded-md border border-line bg-surface p-0.5">
            <TabButton active={tab === 'interview'} onClick={() => setTab('interview')}>
              Interview
            </TabButton>
            <TabButton
              active={tab === 'report'}
              onClick={() => {
                setReportSessionId(prev => prev || session?.id || '');
                setTab('report');
              }}
              disabled={!canSeeReport}
            >
              Report
            </TabButton>
            <TabButton active={tab === 'history'} onClick={() => setTab('history')}>
              History
            </TabButton>
          </nav>
        </header>

        {backendDown && (
          <div className="border-b border-ochre/20 bg-ochre-soft px-5 py-2.5 text-center text-sm text-ochre print:hidden">
            Can&rsquo;t reach the backend at{' '}
            <code className="rounded bg-white/60 px-1.5 py-0.5 font-mono text-xs">
              {process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}
            </code>
            .{' '}
            <button
              onClick={() => window.location.reload()}
              className="underline underline-offset-2 hover:text-ink"
            >
              Retry
            </button>
          </div>
        )}

        {!backendDown && modelMissing && (
          <div className="border-b border-ochre/20 bg-ochre-soft px-5 py-2.5 text-center text-sm text-ochre print:hidden">
            No language model configured. Copy{' '}
            <code className="rounded bg-white/60 px-1.5 py-0.5 font-mono text-xs">.env.example</code> to{' '}
            <code className="rounded bg-white/60 px-1.5 py-0.5 font-mono text-xs">.env</code>, set{' '}
            <code className="rounded bg-white/60 px-1.5 py-0.5 font-mono text-xs">CAREERPILOT_GROQ_KEY</code>,
            and restart the API.
          </div>
        )}

        <div className="tab-content flex-1 px-5 py-8 md:overflow-y-auto md:px-10 md:py-12">
          {tab === 'interview' && (
            <InterviewTab
              settings={settings}
              session={session}
              setSession={setSession}
              onFinished={() => setReportSessionId(session?.id || '')}
              onGoToReport={() => {
                setReportSessionId(session?.id || '');
                setTab('report');
              }}
            />
          )}
          {tab === 'report' && (
            <ReportTab
              key={reportSessionId || session?.id || 'none'}
              sessionId={reportSessionId || session?.id}
              role={session?.role}
            />
          )}
          {tab === 'history' && <HistoryTab onOpenReport={openReport} />}
        </div>
      </div>
    </div>
  );
}

function TabButton({
  active, onClick, disabled, children,
}: {
  active: boolean; onClick: () => void; disabled?: boolean; children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={`cursor-pointer rounded px-3.5 py-1.5 text-[13px] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
        active ? 'bg-ink text-paper' : 'text-ink-2 hover:bg-paper-2 hover:text-ink'
      }`}
    >
      {children}
    </button>
  );
}
