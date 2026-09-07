import Link from "next/link";

export default function Navbar() {
  return (
    <nav className="fixed inset-x-0 top-0 z-50 bg-paper/85 backdrop-blur-md border-b border-line">
      <div className="mx-auto max-w-6xl px-6 lg:px-10">
        <div className="flex h-16 items-center justify-between gap-8">
          <Link href="/" className="flex items-baseline gap-2.5 group">
            <span className="font-display text-2xl leading-none text-ink">CareerPilot</span>
            <span className="hidden sm:inline text-[11px] text-ink-3 tracking-wide">
              Interview practice
            </span>
          </Link>

          <div className="hidden md:flex items-center gap-8 text-sm text-ink-2">
            <a href="#how" className="hover:text-ink transition-colors">How it works</a>
            <a href="#capabilities" className="hover:text-ink transition-colors">Capabilities</a>
            <a href="#privacy" className="hover:text-ink transition-colors">Privacy</a>
          </div>

          <Link href="/interview" className="btn btn-primary">
            Start an interview
          </Link>
        </div>
      </div>
    </nav>
  );
}
