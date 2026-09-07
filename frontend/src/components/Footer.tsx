import Link from "next/link";

export default function Footer() {
  return (
    <footer className="border-t border-line bg-paper">
      <div className="mx-auto flex max-w-6xl flex-col gap-6 px-6 py-10 lg:flex-row lg:items-center lg:justify-between lg:px-10">
        <div className="flex items-baseline gap-3">
          <span className="font-display text-xl text-ink">CareerPilot</span>
          <span className="text-xs text-ink-3">
            &copy; {new Date().getFullYear()}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-x-7 gap-y-2 text-sm text-ink-3">
          <Link href="/interview" className="hover:text-ink transition-colors">
            Start an interview
          </Link>
          <a href="#capabilities" className="hover:text-ink transition-colors">
            Capabilities
          </a>
          <a href="#privacy" className="hover:text-ink transition-colors">
            Privacy
          </a>
        </div>
      </div>
    </footer>
  );
}
