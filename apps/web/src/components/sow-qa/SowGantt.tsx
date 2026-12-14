"use client";

/**
 * The SOW's timeline preview: one bar per phase, coloured by who does the
 * work (as in the PDF), optional phases hatched, the buffer in grey and the
 * key milestones as dashed lines. The bars come from the API's analysis.
 */

import type { SowAnalysis } from "@/lib/api";

export function SowGantt({ chart }: { chart: SowAnalysis["timeline"] }) {
  const total = Math.max(1, chart.total_weeks);
  if (!chart.bars.length) return null;
  const step = total <= 16 ? 1 : total <= 32 ? 2 : 4;
  const ticks = Array.from({ length: Math.ceil(total / step) }, (_, i) => 1 + i * step);
  return (
    <figure className="gantt sowqa-gantt" aria-label={`Indicative timeline: about ${total} weeks`}>
      <div className="gantt-row gantt-axis" aria-hidden>
        <span />
        <span className="gantt-track">
          {ticks.map((w) => (
            <span key={w} className="gantt-tick" style={{ left: `${((w - 1) / total) * 100}%` }}>
              W{w}
            </span>
          ))}
        </span>
      </div>
      {chart.bars.map((bar, i) => (
        <div key={`${bar.phase}-${i}`} className="gantt-row">
          <span className={`gantt-label${bar.buffer ? " gantt-label-buffer" : ""}`}>{bar.phase}</span>
          <span className="gantt-track">
            <span
              className="gantt-bar"
              data-owner={bar.buffer ? "buffer" : bar.optional ? "optional" : bar.owner}
              style={{ left: `${((bar.start - 1) / total) * 100}%`, width: `${(bar.weeks / total) * 100}%` }}
              title={`${bar.phase}: weeks ${bar.start}-${bar.start + bar.weeks - 1} (${bar.buffer ? "buffer" : bar.owner})`}
            >
              {bar.weeks} wk
            </span>
            {chart.milestones.map((m) => (
              <span key={m.name} className="sowqa-milestone" style={{ left: `${((m.week - 0.5) / total) * 100}%` }} aria-hidden />
            ))}
          </span>
        </div>
      ))}
      <figcaption className="sowqa-legend">
        {[
          ["SonaMation", "SonaMation"],
          ["Client", "Client"],
          ["Joint", "Joint"],
          ["optional", "Optional"],
          ["buffer", "Buffer"],
        ].map(([owner, label]) => (
          <span key={owner}>
            <i className="gantt-bar" data-owner={owner} /> {label}
          </span>
        ))}
        {chart.milestones.length > 0 && (
          <span>
            <i className="sowqa-milestone-key" /> Milestone
          </span>
        )}
        <span className="t-caption">About {total} weeks. Drawn the same way in the PDF.</span>
      </figcaption>
    </figure>
  );
}
