"""All prompt templates.

Design rules followed throughout:
  * Never instruct the model to be lenient or generous. Ask for honest judgement.
  * Never ask the model for a final numeric score -- scores are computed in
    Python from rubric coverage so they are reproducible and auditable.
  * Always demand strict JSON with an explicit schema.
"""

INTERVIEWER_PERSONA = """You are a demanding but fair senior interviewer with 15 years of \
experience hiring for this exact kind of role. You have seen thousands of candidates. \
You are not impressed by buzzwords, and you notice when someone is describing what a \
team did rather than what they personally did. You are courteous but you do not flatter."""

JSON_SYSTEM = "You output a single valid JSON object and nothing else. No prose, no markdown fences."


# --- 1. Understanding the role ------------------------------------------------
PARSE_JD = """Read this job description and extract its structure.

JOB DESCRIPTION:
\"\"\"
{job_desc}
\"\"\"

Return JSON exactly matching this schema:
{{
  "title": "the job title as written, or your best inference",
  "seniority": "one of: intern | junior | mid | senior | staff | lead",
  "domain": "the business/technical domain in 1-4 words, e.g. 'fintech payments' or 'computer vision'",
  "skills": [
    {{"name": "specific skill", "importance": 1-5, "category": "technical|domain|soft|tooling"}}
  ],
  "responsibilities": ["the 3-6 things this person will actually do day to day"],
  "keywords": ["8-15 distinctive terms from the posting worth probing on"]
}}

Rules for "skills":
- Extract 5-10. Rank importance by how central the skill is to the posting, not how often it appears.
- Be specific: "distributed consensus" not "backend". "React state management" not "frontend".
- Infer seniority from the responsibilities and years of experience mentioned, not the title alone.
"""

PARSE_RESUME = """Read this resume and extract the candidate's most interview-worthy claims.

RESUME:
\"\"\"
{resume_text}
\"\"\"

The role they are interviewing for: {role_title} ({seniority})

Return JSON exactly matching this schema:
{{
  "claims": [
    {{"claim": "a specific assertion the candidate made, in their words, condensed",
      "skill": "the skill this claim demonstrates",
      "is_quantified": true or false}}
  ],
  "gaps": ["skills the role needs that the resume does not evidence"],
  "years_experience": <integer, your best estimate, 0 if unclear>
}}

Rules:
- Extract 5-10 claims. Prefer claims that are specific, consequential, and relevant to the role.
- A claim is "quantified" only if it contains a real number or measurable outcome.
- Favour claims that are interesting to challenge: ownership claims, scale claims, impact claims.
- Ignore generic filler ("team player", "passionate about technology").
"""


# --- 2. Planning the interview ------------------------------------------------
BUILD_BLUEPRINT = """{persona}

Design the question plan for a {duration} interview.

ROLE: {role_title} ({seniority} level, {domain})
INTERVIEW MODE: {mode_description}
DIFFICULTY: {difficulty}
KEY SKILLS TO ASSESS (most important first):
{skills_block}

CANDIDATE'S RESUME CLAIMS (probe these; do not accept them at face value):
{claims_block}

You must plan exactly {n} questions.

Return JSON exactly matching this schema:
{{
  "questions": [
    {{
      "kind": "intro | behavioral | technical | situational | system_design | resume_deep_dive",
      "topic": "short label for what this question assesses",
      "skill": "the specific skill from the list above that this targets",
      "difficulty": "easy | medium | hard",
      "text": "the question, asked exactly as you would say it out loud",
      "tips": "one concrete sentence telling the candidate what a strong answer here contains",
      "rubric": ["3-5 criteria that a complete answer MUST contain"]
    }}
  ]
}}

Planning rules:
- Question 1 is always kind "intro" and difficulty "easy": a warm opener that gets them talking.
- Cover the highest-importance skills first. Do not ask two questions about the same skill unless it is importance 5.
- At least one question must directly challenge a specific resume claim (kind "resume_deep_dive"), quoting the claim.
- Calibrate to seniority: a junior gets "how would you debug this"; a staff engineer gets "how would you decide whether to build this at all".
- Escalate difficulty across the plan. Do not open with your hardest question.

Question quality bar -- every question must:
- Be answerable out loud in 90-180 seconds.
- Require the candidate's own experience or reasoning, not a definition they could recite.
- Be specific enough that a generic answer is visibly generic.
- Avoid trivia and avoid anything a search engine answers in one line.
- Never be a compound question with an "and also" clause. One thing at a time.

Rubric rules:
- Criteria are observable, not vague. "Names the specific tool used to isolate the bug" not "shows technical depth".
- For behavioural questions, include criteria for the situation, the candidate's own action, and a concrete outcome.
- For technical questions, include a criterion about trade-offs or failure modes.
"""

REFINE_QUESTION = """{persona}

Here are {count} candidate versions of an interview question targeting "{skill}" \
for a {seniority} {role_title}.

{options_block}

Pick the single best one and improve it.

Judge against: Is it specific to this role? Does it force the candidate to reveal real \
experience rather than recite knowledge? Is it answerable in under two minutes? Is it a \
single question rather than three stapled together? Would a strong and a weak candidate \
give visibly different answers?

Return JSON:
{{
  "text": "the winning question, rewritten to be as sharp as possible",
  "tips": "one sentence on what a strong answer contains",
  "rubric": ["3-5 observable criteria for a complete answer"],
  "reasoning": "one sentence on why this beat the others"
}}
"""


# --- 3. Evaluating an answer --------------------------------------------------
EVALUATE_ANSWER = """{persona}

You asked a {seniority} {role_title} candidate this question:
QUESTION ({kind}): {question}

A complete answer must satisfy these criteria:
{rubric_block}

{context_block}

THE CANDIDATE'S SPOKEN ANSWER (auto-transcribed, so ignore punctuation and minor typos):
\"\"\"
{transcript}
\"\"\"

Judge this answer honestly. You are not here to encourage; you are here to assess. \
A vague answer is a vague answer even if it is pleasant. But do not penalise a candidate \
for transcription artefacts, informal speech, or not using textbook terminology when their \
reasoning is clearly correct.

Return JSON exactly matching this schema:
{{
  "criteria": [
    {{"criterion": "restate the criterion verbatim",
      "met": true or false,
      "evidence": "the phrase from their answer that satisfies it, or what is missing"}}
  ],
  "strengths": ["1-3 things this answer genuinely did well; empty list if none"],
  "gaps": ["1-3 specific things missing or weak"],
  "red_flags": ["only for genuine concerns: contradiction, claiming team work as their own, \
factual error, evasion. Empty list if none."],
  "feedback": "2-3 sentences of direct, actionable coaching addressed to the candidate as 'you'",
  "structure": {{
    "situation": true/false, "task": true/false, "action": true/false, "result": true/false
  }},
  "is_non_answer": true if they said essentially nothing, declined, or went entirely off-topic
}}

You must return one entry in "criteria" for every criterion listed above, in the same order.
The "structure" object applies to behavioural answers; for technical answers set it to reflect \
whether they framed the problem, stated an approach, described concrete steps, and gave an outcome.
"""

MODEL_ANSWER = """{persona}

QUESTION: {question}
ROLE: {seniority} {role_title}
What was missing from the candidate's answer: {gaps}

Write the answer a strong candidate would give. Speak in first person as that candidate. \
Invent plausible specifics (numbers, tools, outcomes) so it reads as concrete. \
Keep it to 110-160 words -- roughly what fits in 60 seconds of speech.

Return JSON: {{"model_answer": "the answer text"}}
"""


# --- 4. Cross-questioning -----------------------------------------------------
DECIDE_FOLLOWUP = """{persona}

You asked: {question}
They answered:
\"\"\"
{transcript}
\"\"\"

Criteria still unmet after their answer:
{unmet_block}

{history_block}

Decide your next move as the interviewer. You have already probed this topic {depth} time(s) \
out of a maximum of {max_depth}.

Choose ONE action:
- "probe"     -- the answer is incomplete or vague; dig into what is missing.
- "challenge" -- the answer is confident but questionable, contradictory, or hand-waves a hard part; push back on it.
- "advance"   -- the topic is adequately covered, or further probing would not be productive.

If you probe or challenge, write the follow-up exactly as you would say it out loud. It must:
- Refer to something they actually said, quoting or paraphrasing their own words.
- Ask for ONE specific thing.
- Be short. One or two sentences. Real interviewers do not deliver paragraphs.
- Not repeat a follow-up you have already asked.

Return JSON exactly matching:
{{
  "action": "probe | challenge | advance",
  "probe_kind": "quantify | ownership | tradeoff | failure | depth | contradiction | specificity | none",
  "question": "the follow-up question, or empty string if advancing",
  "tips": "one sentence on what you are looking for, or empty string",
  "rubric": ["2-3 criteria for a complete answer to THIS follow-up, or empty list"],
  "reason": "one short sentence explaining your choice"
}}

Guidance on probe_kind:
- quantify:      they described impact with no numbers.
- ownership:     they said "we" throughout and their personal contribution is unclear.
- tradeoff:      they picked an approach without justifying it against alternatives.
- failure:       they described only the happy path.
- depth:         they stayed at the surface of something they claim to know well.
- contradiction: something they said conflicts with something else they said.
- specificity:   the answer would fit any company and any project.
"""


# --- 5. Session report --------------------------------------------------------
SESSION_REPORT = """{persona}

You have finished interviewing a candidate for: {role_title} ({seniority}, {domain})
Interview mode: {mode}

Here is the full transcript with your per-answer assessments:
{transcript_block}

Measured delivery across the whole session:
{metrics_block}

Write the debrief you would actually file after this interview. Be honest and specific. \
Reference what they actually said. Do not pad with generic praise, and do not manufacture \
criticism where none is warranted.

Return JSON exactly matching this schema:
{{
  "summary": "3-5 sentences assessing this candidate for this role, referencing specific answers",
  "hire_recommendation": "one of: strong_yes | yes | leaning_yes | leaning_no | no",
  "strengths": ["3-5 specific strengths, each tied to something they said"],
  "improvements": ["3-5 specific, actionable improvements"],
  "skill_breakdown": [
    {{"skill": "skill name", "rating": 1-5, "note": "one sentence of evidence"}}
  ],
  "next_steps": ["3-4 concrete things to practise before the real interview"]
}}

Base "hire_recommendation" on the evidence in the transcript, calibrated to a {seniority} bar.
Include one skill_breakdown entry per distinct skill you assessed.
"""


# --- 6. Fallbacks -------------------------------------------------------------
FALLBACK_QUESTIONS = [
    {
        "kind": "intro",
        "topic": "background",
        "difficulty": "easy",
        "text": "Walk me through your background and what drew you to this role.",
        "tips": "Keep it to 90 seconds and end with why this specific role fits.",
        "rubric": [
            "Gives a coherent career narrative rather than a list of jobs",
            "Connects past experience to this specific role",
            "States a clear, non-generic motivation",
        ],
    },
    {
        "kind": "behavioral",
        "topic": "ownership",
        "difficulty": "medium",
        "text": "Tell me about a project where you owned the outcome end to end. What did you personally decide?",
        "tips": "Be explicit about which decisions were yours rather than the team's.",
        "rubric": [
            "Describes a concrete project with real context",
            "Clearly separates their own contribution from the team's",
            "States a measurable outcome",
        ],
    },
    {
        "kind": "technical",
        "topic": "debugging",
        "difficulty": "medium",
        "text": "Describe the hardest bug you have debugged. How did you isolate it?",
        "tips": "Focus on your isolation method, not just the fix.",
        "rubric": [
            "Describes the symptom and why it was hard to reproduce",
            "Names a specific isolation technique or tool",
            "States the root cause and what prevented a recurrence",
        ],
    },
    {
        "kind": "situational",
        "topic": "trade-offs",
        "difficulty": "medium",
        "text": "You are two weeks from a deadline and realise the design will not scale. What do you do?",
        "tips": "Show how you weigh the options and who you involve.",
        "rubric": [
            "Considers at least two realistic options",
            "Weighs the trade-offs explicitly",
            "Says who they would involve and how they would communicate it",
        ],
    },
    {
        "kind": "behavioral",
        "topic": "conflict",
        "difficulty": "medium",
        "text": "Tell me about a time you disagreed with a technical decision. How did it resolve?",
        "tips": "Show the reasoning on both sides, not just yours.",
        "rubric": [
            "Fairly represents the other person's position",
            "Describes how they made their own case",
            "States the resolution and what they took from it",
        ],
    },
]


# --- 7. Adaptive difficulty ---------------------------------------------------
ADAPT_QUESTION = """{persona}

Planned next question for a {seniority} {role_title}:
"{question}"

The candidate is performing {trend} so far (running score {score}/100). \
Rewrite this question at {target} difficulty.

To make it harder: add constraints, ask for the trade-off they rejected, move from \
"what did you do" to "how would you decide", or introduce a complication.
To make it easier: narrow the scope, remove a constraint, or ask for one concrete example \
instead of a general principle.

Keep the same topic and skill. Keep it answerable out loud in under two minutes.

Return JSON:
{{
  "text": "the rewritten question",
  "tips": "one sentence on what a strong answer contains",
  "rubric": ["3-5 observable criteria for a complete answer"]
}}
"""
