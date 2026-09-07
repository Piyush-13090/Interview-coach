const capabilities = [
  {
    label: "Question quality",
    title: "Built from the role, not from a list",
    body:
      "The posting is parsed into ranked skills and a seniority level, then a question plan is drawn up to cover them deliberately — escalating in difficulty, with at least one question that quotes a claim from your resume back at you.",
  },
  {
    label: "Cross-questioning",
    title: "It follows up",
    body:
      "Vague answer? It presses for the number, for what you personally did, for the trade-off you skipped. Capped at two follow-ups per topic, so it digs without grinding.",
  },
  {
    label: "Video",
    title: "Composure, measured locally",
    body:
      "Eye contact, head stability and presence, analysed entirely in your browser. Only the summary numbers are sent — no frames ever leave your machine.",
  },
  {
    label: "Delivery",
    title: "Pace from real speaking time",
    body:
      "Word-level timestamps separate speech from silence, so thinking time is not counted against your pace. Filler rate, pause structure and hesitation come from the same source.",
  },
  {
    label: "Scoring",
    title: "A checklist, not a verdict",
    body:
      "Each question ships with observable criteria. The model judges whether each was met; the score is arithmetic on that. Same answer, same number, every time.",
  },
  {
    label: "Progress",
    title: "Evidence you are improving",
    body:
      "Every session is kept. Come back in three weeks and see whether your filler rate actually fell and your scores actually moved.",
  },
];

export default function Features() {
  return (
    <section id="capabilities" className="scroll-mt-24 border-t border-line bg-surface">
      <div className="mx-auto max-w-6xl px-6 py-24 lg:px-10 lg:py-32">
        <div className="max-w-2xl">
          <p className="eyebrow mb-6">Capabilities</p>
          <h2 className="font-display text-4xl leading-tight tracking-[-0.01em] text-ink sm:text-5xl">
            A practice interview that pushes back
          </h2>
        </div>

        <div className="mt-16 grid gap-px border border-line bg-line sm:grid-cols-2 lg:grid-cols-3">
          {capabilities.map((item) => (
            <div key={item.label} className="bg-surface p-8 lg:p-9">
              <p className="eyebrow">{item.label}</p>
              <h3 className="mt-5 text-lg font-semibold leading-snug text-ink">{item.title}</h3>
              <p className="mt-3 text-sm leading-relaxed text-ink-2">{item.body}</p>
            </div>
          ))}
        </div>

        <div id="privacy" className="mt-24 scroll-mt-24 border-t border-line pt-12">
          <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_1.4fr]">
            <div>
              <p className="eyebrow mb-5">Privacy</p>
              <h2 className="font-display text-3xl leading-tight text-ink">
                Nothing leaves your machine that does not have to
              </h2>
            </div>
            <dl className="space-y-6 self-center">
              {[
                ["Video", "Analysed in the browser. Frames are never uploaded — only percentages."],
                ["Audio", "Sent for transcription, written to a temporary file, deleted immediately after."],
                ["Resume", "Used to build questions. Deliberately excluded from browser storage."],
                ["Sessions", "Stored locally against an anonymous browser id. No accounts, no email."],
              ].map(([term, description]) => (
                <div key={term} className="flex flex-col gap-1 border-b border-line pb-6 last:border-0 sm:flex-row sm:gap-8">
                  <dt className="w-28 shrink-0 text-sm font-semibold text-ink">{term}</dt>
                  <dd className="text-sm leading-relaxed text-ink-2">{description}</dd>
                </div>
              ))}
            </dl>
          </div>
        </div>
      </div>
    </section>
  );
}
