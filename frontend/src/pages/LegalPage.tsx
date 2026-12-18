import { Link } from "react-router-dom";
import { ArrowLeft } from "@phosphor-icons/react";

export interface LegalSection {
  heading: string;
  body: string;
}

interface LegalPageProps {
  title: string;
  subtitle: string;
  sections: LegalSection[];
}

export function LegalPage({ title, subtitle, sections }: LegalPageProps) {
  return (
    <div className="min-h-screen bg-[#0c0e0d] text-[#faf9f8] pt-28 pb-24 px-6">
      <div className="max-w-3xl mx-auto space-y-8">
        <Link
          to="/"
          className="caption-3 inline-flex items-center gap-2 text-[#faf9f8]/60 hover:text-[#cbff45] transition-colors"
        >
          <ArrowLeft size={14} aria-hidden="true" />
          <span>Back to home</span>
        </Link>

        <div className="border border-white/10 bg-white/[0.02] p-8 sm:p-10 space-y-8">
          <div className="border-b border-white/10 pb-6 space-y-2">
            <p className="caption-4 uppercase tracking-[0.2em] text-[#cbff45]">
              Legal
            </p>
            <h1 className="heading-2 text-[#faf9f8]">{title}</h1>
            <p className="body-6 text-[#faf9f8]/60">{subtitle}</p>
          </div>

          <div className="space-y-6">
            {sections.map((section) => (
              <section key={section.heading} className="space-y-2">
                <h2 className="heading-5 text-[#faf9f8]">{section.heading}</h2>
                <p className="body-6 text-[#faf9f8]/70 leading-relaxed">
                  {section.body}
                </p>
              </section>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
