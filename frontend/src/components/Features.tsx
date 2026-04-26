import { BrainCircuit, Mic, Target, FileSearch } from "lucide-react";

const features = [
  {
    title: "Context-Aware Questions",
    description: "Upload your resume and the job description. Our AI generates highly targeted questions tailored to the specific role.",
    icon: FileSearch,
  },
  {
    title: "Real-time Transcription",
    description: "Speak your answers naturally. Lightning-fast speech-to-text accurately captures your responses as you go.",
    icon: Mic,
  },
  {
    title: "STAR Method Validation",
    description: "Automatically analyzes your behavioral answers to ensure you're hitting the Situation, Task, Action, and Result components.",
    icon: Target,
  },
  {
    title: "Deep Metrics Analysis",
    description: "Track your speaking pace, filler words, confidence score, and vocabulary complexity for actionable feedback.",
    icon: BrainCircuit,
  },
];

export default function Features() {
  return (
    <section className="py-24 bg-white">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="text-center max-w-3xl mx-auto mb-16">
          <h2 className="text-3xl font-bold text-gray-900 mb-4">Intelligent Feedback on Every Answer</h2>
          <p className="text-lg text-gray-600">
            Our platform doesn't just evaluate what you say—it analyzes how you say it, giving you the edge you need to succeed.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-8">
          {features.map((feature, index) => (
            <div 
              key={index} 
              className="bg-white p-8 rounded-2xl border border-gray-100 shadow-sm hover:shadow-md transition-all group"
            >
              <div className="w-14 h-14 bg-blue-50 text-blue-600 rounded-xl flex items-center justify-center mb-6 group-hover:scale-110 group-hover:bg-blue-600 group-hover:text-white transition-all duration-300">
                <feature.icon className="w-7 h-7" />
              </div>
              <h3 className="text-xl font-bold text-gray-900 mb-3">{feature.title}</h3>
              <p className="text-gray-600 leading-relaxed">
                {feature.description}
              </p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
