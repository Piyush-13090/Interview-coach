import Link from "next/link";

export default function Hero() {
  return (
    <section className="relative pt-36 pb-24 lg:pt-48 lg:pb-32">
      <div className="mx-auto max-w-6xl px-6 lg:px-10">
        <div className="max-w-3xl">
          <p className="eyebrow mb-7">Adaptive interview practice</p>

          <h1 className="font-display text-[3.25rem] leading-[1.04] tracking-[-0.015em] text-ink sm:text-[4.25rem] lg:text-[5rem]">
            Practise with an interviewer
            <br />
            that <em className="italic">digs deeper</em>.
          </h1>

          <p className="mt-9 max-w-xl text-lg leading-relaxed text-ink-2">
            Most practice tools ask a question, accept whatever you say, and hand back a
            flattering number. This one reads the job description, plans its questions around
            what the role actually needs, and follows up when an answer is thin.
          </p>

          <div className="mt-11 flex flex-wrap items-center gap-4">
            <Link href="/interview" className="btn btn-primary btn-lg">
              Start an interview
            </Link>
            <a href="#how" className="btn btn-secondary btn-lg">
              See how it works
            </a>
          </div>
        </div>

        {/* The loop, stated plainly — it is the product. */}
        <div
          id="how"
          className="mt-24 lg:mt-32 border-t border-line pt-12 scroll-mt-24"
        >
          <div className="grid gap-x-10 gap-y-12 sm:grid-cols-3">
            {[
              {
                step: "01",
                title: "It reads the role",
                body:
                  "The job description becomes a structured brief — seniority, ranked skills, domain. Your resume becomes a set of claims worth challenging.",
              },
              {
                step: "02",
                title: "It asks, then presses",
                body:
                  "Every question carries criteria a complete answer must meet. Miss them and the follow-up quotes your own words back at you.",
              },
              {
                step: "03",
                title: "It tells you the truth",
                body:
                  "Scores come from which criteria you actually met, not from a model's mood. You see the checklist that produced the number.",
              },
            ].map((item) => (
              <div key={item.step}>
                <div className="font-display text-3xl text-ink-4">{item.step}</div>
                <h3 className="mt-4 text-[15px] font-semibold text-ink">{item.title}</h3>
                <p className="mt-2.5 text-sm leading-relaxed text-ink-2">{item.body}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
