<div align="center">

# 🎯 CareerPilot — AI Interview Coach

[![Next.js](https://img.shields.io/badge/Next.js-16-black.svg?style=for-the-badge&logo=nextdotjs)](https://nextjs.org)
[![React](https://img.shields.io/badge/React-19-blue.svg?style=for-the-badge&logo=react)](https://react.dev)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-green.svg?style=for-the-badge&logo=fastapi)](https://fastapi.tiangolo.com)
[![Python](https://img.shields.io/badge/Python-3.10+-yellow.svg?style=for-the-badge&logo=python)](https://www.python.org/)
[![Groq](https://img.shields.io/badge/LLM-Groq-black.svg?style=for-the-badge)](https://groq.com)
[![Tests](https://img.shields.io/badge/tests-54_passing-brightgreen.svg?style=for-the-badge)](tests/)

**A practice interview that plans its questions from the real job description,
cross-questions you when an answer is thin, and scores you against an explicit rubric.**

</div>

---

## What makes this different

Most interview-practice tools ask a canned question, accept whatever you say, and hand back a
flattering number. CareerPilot is built around three ideas:

**1. Questions are planned, not improvised.** The job description is parsed into a structured
role spec — title, seniority, ranked skills, responsibilities. Your resume is mined for specific,
checkable claims. A question *blueprint* is then built to cover the highest-value skills
deliberately, escalating in difficulty, with at least one question that challenges a claim you made.

**2. The interviewer follows up.** Each question carries a rubric: the criteria a complete answer
must contain. After you answer, the system checks which criteria you actually met — and if the
answer was vague, it digs in rather than moving on.

```
ASK(topic) → EVALUATE(answer) → ┌ PROBE      vague or incomplete → dig into what is missing
                                ├ CHALLENGE  confident but questionable → push back on it
                                └ ADVANCE    topic covered → next planned question
```

Follow-ups are typed — *quantify*, *ownership*, *tradeoff*, *failure*, *depth*, *contradiction*,
*specificity* — and capped at two per topic so you can never get stuck in a loop.

**3. Scores are computed, not requested.** The model judges *whether each rubric criterion was
met*. Every number is then calculated in Python from that coverage, so the same answer always
gets the same score and you can see exactly which criteria produced it.

---

## Features

### 🧠 Question quality
- **Role parsing** — JD → title, seniority, ranked skills, domain, responsibilities.
- **Resume mining** — extracts specific claims and flags the unquantified ones as worth pressing.
- **Question blueprint** — deliberate skill coverage, escalating difficulty, no duplicate topics.
- **Six interview modes** — recruiter screen, behavioural, technical deep-dive, system design,
  full loop, and a stress interview that challenges every claim.
- **Adaptive difficulty** — sustained strong answers make the next question harder; struggling
  eases it back.
- **Explicit rubrics** — every question ships with 3–5 observable criteria.

### 🔁 Cross-questioning
- Probes only what the answer actually missed, quoting your own words back at you.
- Guard rails: depth cap, duplicate-follow-up rejection, non-answers are never probed.
- Red flags (claiming team work as your own, contradictions, evasion) force a challenge even when
  the rubric is satisfied.
- Follow-ups render threaded under their parent question, so it is obvious you are still on
  the same topic.

### 🎥 Video monitoring
- Eye contact, head stability, expression and presence via MediaPipe Face Landmarker.
- **Runs entirely in your browser.** Only aggregate numbers reach the server — no frames, no
  video, no landmarks are ever uploaded.
- Live on-screen indicators while you answer; flags for looking away, leaving frame, or a second
  face appearing.
- Fully optional — denied camera permission degrades to audio-only without breaking anything.

### 🎙️ Speech & delivery
- **Spoken questions** via browser speech synthesis — hear the question, don't read it.
- Whisper transcription with **word-level timestamps**, so pace is measured from real speaking
  time rather than wall clock (thinking silence used to be counted as speech).
- Pace, filler-word rate, pause structure, hesitation ratio, vocabulary richness.
- **Play back your own answer** before submitting — the fastest self-review loop there is.
- Type-instead-of-speak fallback for when a mic is not available.

### 📊 Feedback & reporting
- Per-answer: rubric checklist (met/missed with evidence), content/structure/delivery sub-scores,
  coaching, and a **model answer** showing how a strong candidate would have responded.
- Session debrief: hire recommendation, skill ratings, delivery metrics, question-by-question
  breakdown, and concrete next steps.
- Export as PDF (print) or plain text.
- **History and trend** — every session is stored, so you can see whether you are actually improving.

### 🔒 Engineering
- Server-side session state in SQLite — refresh the tab (or restart the server) and the interview
  survives.
- Rate limiting, upload size caps, restricted CORS, transcription off the event loop.
- 54 tests covering the state machine, scoring maths and the HTTP layer, all running offline
  against a stubbed model.

---

## Setup

### Prerequisites
- Python 3.10+
- Node 18+
- A [Groq API key](https://console.groq.com/keys) (free tier is plenty)

### 1. Backend

```bash
python3 -m venv venv
source venv/bin/activate          # Windows: .\venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env              # then add your CAREERPILOT_GROQ_KEY
```

### 2. Frontend

```bash
cd frontend
npm install
```

### 3. Run both

```bash
# from frontend/
npm run dev
```

| | |
|---|---|
| App | http://localhost:3000/interview |
| Landing page | http://localhost:3000 |
| API docs | http://localhost:8000/docs |

To run them separately: `npm run dev:web` and `npm run dev:api`.

### Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The suite stubs the language model, so it runs offline, deterministically, and costs nothing.

---

## Architecture

```mermaid
sequenceDiagram
    participant U as Candidate
    participant W as Next.js client
    participant A as FastAPI
    participant E as Interview engine
    participant G as Groq

    U->>W: Job description + resume + mode
    W->>A: POST /api/session
    A->>E: create_session
    E->>G: parse role · mine resume claims · build blueprint
    G-->>E: RoleSpec + PlannedQuestion[]
    A-->>W: session_id + first question

    loop each turn
        W->>U: speak question (TTS) + camera preview
        U->>W: spoken answer
        Note over W: face analysis runs locally,<br/>only aggregates leave the browser
        W->>A: POST /api/transcribe (audio)
        A-->>W: transcript + word timings
        W->>A: POST /api/session/{id}/answer
        A->>E: submit_answer
        E->>E: measure delivery (pace, fillers, pauses, video)
        E->>G: grade each rubric criterion
        E->>G: probe · challenge · advance?
        Note over E: guard rails: depth cap,<br/>duplicate rejection, non-answer handling
        E-->>A: evaluation + next turn
        A-->>W: feedback + follow-up or next question
    end

    W->>A: GET /api/session/{id}/report
    A->>G: write the debrief
    A-->>W: scores · skills · per-question breakdown
```

### Backend modules

| File | Responsibility |
|---|---|
| [`src/config.py`](src/config.py) | Every tunable: weights, thresholds, limits, models |
| [`src/schemas.py`](src/schemas.py) | Pydantic models shared by the API and engine |
| [`src/prompts.py`](src/prompts.py) | All prompt templates — the question-quality layer |
| [`src/planner.py`](src/planner.py) | JD parsing, resume mining, question blueprint |
| [`src/interview.py`](src/interview.py) | Session state and the cross-questioning state machine |
| [`src/evaluator.py`](src/evaluator.py) | Rubric grading; scores computed in Python |
| [`src/analysis.py`](src/analysis.py) | Deterministic delivery metrics from text + word timings |
| [`src/report.py`](src/report.py) | End-of-session debrief |
| [`src/store.py`](src/store.py) | SQLite persistence with an in-memory cache |
| [`src/stt.py`](src/stt.py) | Whisper transcription with word timestamps |

### API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/session` | Parse the role, plan the interview, return question 1 |
| `GET` | `/api/session/{id}` | Rehydrate an interview after a refresh |
| `POST` | `/api/session/{id}/answer` | Grade an answer, return the interviewer's next move |
| `POST` | `/api/session/{id}/skip` | Abandon the current topic |
| `POST` | `/api/session/{id}/finish` | End early and build the report |
| `GET` | `/api/session/{id}/report` | The session debrief |
| `GET` | `/api/sessions` | History and score trend |
| `POST` | `/api/transcribe` | Audio → transcript + word timings |
| `GET` | `/api/config` · `/api/health` | Options and status |

### Frontend

| File | Responsibility |
|---|---|
| [`src/app/interview/page.tsx`](frontend/src/app/interview/page.tsx) | Tabs, settings, session restore |
| [`src/components/interview/InterviewTab.jsx`](frontend/src/components/interview/InterviewTab.jsx) | The turn loop |
| [`src/components/interview/VideoMonitor.jsx`](frontend/src/components/interview/VideoMonitor.jsx) | Camera + live composure indicators |
| [`src/components/interview/RecordingControls.jsx`](frontend/src/components/interview/RecordingControls.jsx) | Capture, transcribe, review, submit |
| [`src/components/interview/FeedbackPanel.jsx`](frontend/src/components/interview/FeedbackPanel.jsx) | Rubric checklist and model answer |
| [`src/components/interview/ReportTab.jsx`](frontend/src/components/interview/ReportTab.jsx) | Debrief and exports |
| [`src/components/interview/HistoryTab.jsx`](frontend/src/components/interview/HistoryTab.jsx) | Past sessions and trend |
| [`src/lib/faceAnalyzer.js`](frontend/src/lib/faceAnalyzer.js) | Local MediaPipe face analysis |
| [`src/lib/useSpeech.js`](frontend/src/lib/useSpeech.js) | Question text-to-speech |

---

## How scoring works

Every answer produces three sub-scores, combined with the weights in
[`src/config.py`](src/config.py):

| Component | Weight | Source |
|---|---|---|
| **Content** | 55% | Fraction of rubric criteria met |
| **Structure** | 25% | Situation / task / action / result completeness, weighted by question kind |
| **Delivery** | 20% | Pace, filler rate, fluency, and video presence when available |

Delivery renormalises automatically when the camera is off, so audio-only sessions are never
penalised for missing video.

Two deliberate departures from the earlier version:

- **No leniency instructions.** The previous prompts told the model to score 8–10 for any decent
  answer and 85–95 overall. Those are gone; the model is asked for honest judgement.
- **No polarity sentiment.** Lexicon polarity measured adjective choice, not confidence, and it
  was 40% of the score. It is replaced by rubric coverage, hedging density and measured delivery.

## Privacy

- Video is analysed **in your browser**. Frames never leave your machine; only percentages and
  scores are sent.
- Audio is uploaded for transcription, written to a temporary file, and deleted immediately
  afterwards — it is never stored.
- Resume text is sent to the model to build questions, and is deliberately excluded from
  browser storage.
- Sessions live in a local SQLite file scoped to an anonymous browser id. No accounts, no email.

## Configuration

Everything in [`.env.example`](.env.example) is optional except the API key. Useful knobs:

| Variable | Default | Effect |
|---|---|---|
| `CAREERPILOT_MAX_PROBE_DEPTH` | `2` | Follow-ups allowed per topic |
| `CAREERPILOT_SATISFACTION` | `0.75` | Rubric coverage that counts a topic as covered |
| `CAREERPILOT_WHISPER_MODEL` | `small` | `tiny` is faster, `distil-large-v3` is more accurate |
| `CAREERPILOT_ALLOWED_ORIGINS` | localhost | CORS allowlist — set this before deploying |
| `CAREERPILOT_RATE_LIMIT` | `60` | Requests per minute per IP |

## Roadmap

Ideas that would extend this further:

- Real accounts, so history follows you across devices.
- A coding round (Monaco + judge) for technical loops.
- Prosody analysis from the waveform — pitch variance, volume, energy.
- Interviewer personas (friendly, sceptical, distracted).
- Peer comparison against anonymised score distributions.

## License

MIT. Use it to ace your next interview.
