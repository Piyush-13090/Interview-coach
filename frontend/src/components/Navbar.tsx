import Link from "next/link";
import { UserCircle } from "lucide-react";

export default function Navbar() {
  return (
    <nav className="fixed w-full bg-white/80 backdrop-blur-md z-50 border-b border-gray-100">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex justify-between items-center h-16">
          <div className="flex-shrink-0 flex items-center">
            <Link href="/" className="flex items-center gap-2">
              <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center text-white font-bold text-xl">
                A
              </div>
              <span className="font-bold text-xl text-gray-900 tracking-tight">AI Coach</span>
            </Link>
          </div>
          
          <div className="hidden md:flex items-center space-x-8">
            <Link href="#" className="text-gray-600 hover:text-blue-600 transition-colors font-medium">Home</Link>
            <Link href="#" className="text-gray-600 hover:text-blue-600 transition-colors font-medium">Features</Link>
            <Link href="#" className="text-gray-600 hover:text-blue-600 transition-colors font-medium">About</Link>
          </div>

          <div className="flex items-center space-x-4">
            <button className="text-gray-600 hover:text-blue-600 transition-colors">
              <UserCircle className="w-6 h-6" />
            </button>
            <Link href="/interview" className="bg-blue-600 hover:bg-blue-700 text-white px-5 py-2 rounded-full font-medium transition-colors shadow-sm hover:shadow-md">
              Get Started
            </Link>
          </div>
        </div>
      </div>
    </nav>
  );
}
