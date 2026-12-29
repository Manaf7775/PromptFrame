import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig, Easing } from "remotion";

type Props = { title: string; values: number[] };

// Kinetic title + an animated bar chart: the two things Remotion is used for most in this studio.
export const StudioStarter: React.FC<Props> = ({ title, values }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const words = title.split(" ");
  const max = Math.max(...values);
  return (
    <AbsoluteFill style={{ backgroundColor: "#05060B", fontFamily: "Inter, Segoe UI, sans-serif", color: "#F2F5FF" }}>
      <div style={{ position: "absolute", left: 132, top: 360, width: 800 }}>
        {words.map((w, i) => {
          const s = spring({ frame: frame - i * 6, fps, config: { damping: 200 } });
          return (
            <div key={i} style={{ fontSize: 128, fontWeight: 900, letterSpacing: "-0.04em", lineHeight: 0.95, textTransform: "uppercase",
              opacity: s, transform: `translateX(${(1 - s) * -60}px)`, color: i === words.length - 1 ? "#2E8BFF" : undefined }}>{w}</div>
          );
        })}
      </div>
      <div style={{ position: "absolute", left: 132, top: 900, width: 800, height: 360, display: "flex", alignItems: "flex-end", gap: 28 }}>
        {values.map((v, i) => {
          const p = interpolate(frame, [30 + i * 5, 75 + i * 5], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
          return <div key={i} style={{ flex: 1, height: `${(v / max) * 100 * p}%`, background: i % 2 ? "#8B5CF6" : "#2E8BFF", borderRadius: 12 }} />;
        })}
      </div>
    </AbsoluteFill>
  );
};
