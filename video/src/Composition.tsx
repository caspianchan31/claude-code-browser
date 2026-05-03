import {
  AbsoluteFill,
  Easing,
  Img,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

const colors = {
  bg: "#faf8f2",
  ink: "#252321",
  muted: "#766d62",
  line: "#ded8cc",
  accent: "#b85c38",
  panel: "#fffdf8",
};

const ease = Easing.bezier(0.16, 1, 0.3, 1);

const fade = (frame: number, start: number, end: number) =>
  interpolate(frame, [start, end], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: ease,
  });

const Scene: React.FC<{
  src: string;
  title: string;
  eyebrow: string;
  start: number;
  end: number;
  zoom?: number;
}> = ({ src, title, eyebrow, start, end, zoom = 1.04 }) => {
  const frame = useCurrentFrame();
  const progress = interpolate(frame, [start, end], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: ease,
  });
  const opacityIn = fade(frame, start, start + 16);
  const opacityOut = interpolate(frame, [end - 16, end], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: ease,
  });
  const scale = interpolate(progress, [0, 1], [zoom, 1]);
  const y = interpolate(progress, [0, 1], [18, 0]);

  return (
    <AbsoluteFill
      style={{
        opacity: opacityIn * opacityOut,
        transform: `translateY(${y}px)`,
      }}
    >
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: colors.bg,
        }}
      />
      <div
        style={{
          position: "absolute",
          inset: 58,
          borderRadius: 24,
          background: colors.panel,
          border: `1px solid ${colors.line}`,
          boxShadow: "0 28px 80px rgba(78, 60, 42, 0.18)",
          overflow: "hidden",
        }}
      >
        <Img
          src={staticFile(src)}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            transform: `scale(${scale})`,
          }}
        />
      </div>
      <div
        style={{
          position: "absolute",
          left: 82,
          bottom: 58,
          padding: "18px 22px",
          borderRadius: 14,
          background: "rgba(255, 253, 248, 0.92)",
          border: `1px solid ${colors.line}`,
          boxShadow: "0 18px 46px rgba(78, 60, 42, 0.14)",
        }}
      >
        <div
          style={{
            color: colors.accent,
            fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace",
            fontSize: 18,
            fontWeight: 700,
            marginBottom: 8,
          }}
        >
          {eyebrow}
        </div>
        <div
          style={{
            color: colors.ink,
            fontFamily:
              "-apple-system, BlinkMacSystemFont, Segoe UI, system-ui, sans-serif",
            fontSize: 34,
            fontWeight: 800,
            letterSpacing: 0,
          }}
        >
          {title}
        </div>
      </div>
    </AbsoluteFill>
  );
};

const CursorPath: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const x = interpolate(frame, [2.2 * fps, 3.2 * fps], [940, 1060], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: ease,
  });
  const y = interpolate(frame, [2.2 * fps, 3.2 * fps], [450, 290], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: ease,
  });
  const opacity = interpolate(frame, [2 * fps, 2.2 * fps, 3.4 * fps, 3.6 * fps], [0, 1, 1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <div
      style={{
        position: "absolute",
        left: x,
        top: y,
        opacity,
        width: 0,
        height: 0,
        borderLeft: "17px solid white",
        borderTop: "11px solid transparent",
        borderBottom: "11px solid transparent",
        filter: "drop-shadow(0 3px 5px rgba(0,0,0,0.35))",
      }}
    />
  );
};

export const Demo: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pulse = interpolate(
    frame,
    [4.4 * fps, 4.65 * fps, 4.9 * fps],
    [0, 1, 0],
    {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
      easing: ease,
    },
  );

  return (
    <AbsoluteFill style={{ background: colors.bg }}>
      <Scene
        src="social-preview.png"
        eyebrow="zero dependencies"
        title="A local launcher for all your repos"
        start={0}
        end={90}
        zoom={1.02}
      />

      <Scene
        src="grid.png"
        eyebrow="project grid"
        title="Open Claude Code where you need it"
        start={70}
        end={165}
        zoom={1.05}
      />
      <CursorPath />

      <Scene
        src="docs.png"
        eyebrow="workspace docs"
        title="Read every top-level Markdown file"
        start={145}
        end={240}
        zoom={1.05}
      />

      <div
        style={{
          position: "absolute",
          inset: 0,
          border: `${Math.round(18 * pulse)}px solid rgba(184, 92, 56, 0.18)`,
          pointerEvents: "none",
        }}
      />
    </AbsoluteFill>
  );
};
