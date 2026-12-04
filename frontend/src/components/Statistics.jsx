import React from 'react';

const stats = [
  { value: "3", label: "AI models" },
  { value: "19%", label: "Better LPIPS vs bicubic" },
  { value: "2×", label: "Max upscale" },
  { value: "100%", label: "Local, no cloud" }
];

export default function Statistics() {
  return (
    <section className="py-20 relative z-10 border-y border-card-border bg-card/30">
      <div className="max-w-6xl mx-auto px-6">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-8 md:gap-12 text-center">
          {stats.map((stat) => (
            <div key={stat.label} className="flex flex-col items-center">
              <div className="text-4xl md:text-5xl font-extrabold text-transparent bg-clip-text bg-gradient-to-r from-foreground to-muted-foreground mb-2">
                {stat.value}
              </div>
              <p className="text-sm md:text-base font-medium text-muted-foreground uppercase tracking-wide">
                {stat.label}
              </p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
