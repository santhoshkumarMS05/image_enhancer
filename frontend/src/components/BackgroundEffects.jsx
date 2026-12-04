import React from 'react';

// Static radial-gradient glows. The old version animated three 120–150px
// CSS blur() layers forever, which forced a full-screen repaint every frame.
// Gradients look the same and cost nothing to draw.
export default function BackgroundEffects() {
  return (
    <div className="fixed inset-0 pointer-events-none overflow-hidden z-0" aria-hidden="true">
      <div
        className="absolute -top-60 -left-60 w-[640px] h-[640px] rounded-full opacity-[0.18]"
        style={{ background: 'radial-gradient(closest-side, #ec4899, transparent)' }}
      />
      <div
        className="absolute top-1/3 -right-72 w-[760px] h-[760px] rounded-full opacity-[0.14]"
        style={{ background: 'radial-gradient(closest-side, #06b6d4, transparent)' }}
      />
      <div
        className="absolute -bottom-72 left-1/4 w-[820px] h-[560px] rounded-full opacity-[0.08]"
        style={{ background: 'radial-gradient(closest-side, #10b981, transparent)' }}
      />
    </div>
  );
}
