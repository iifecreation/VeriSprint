const NODES: { x: number; y: number; r: number; delay: number }[] = [
  { x: 60, y: 40, r: 2.6, delay: 0 },
  { x: 180, y: 90, r: 2.0, delay: 0.6 },
  { x: 320, y: 30, r: 2.4, delay: 1.2 },
  { x: 470, y: 70, r: 1.8, delay: 0.3 },
  { x: 620, y: 25, r: 2.8, delay: 1.8 },
  { x: 760, y: 85, r: 2.0, delay: 0.9 },
  { x: 900, y: 45, r: 2.4, delay: 1.5 },
  { x: 1040, y: 95, r: 1.9, delay: 0.2 },
  { x: 1160, y: 35, r: 2.5, delay: 1.1 },
  { x: 240, y: 140, r: 1.8, delay: 2.1 },
  { x: 540, y: 130, r: 2.2, delay: 0.7 },
  { x: 850, y: 140, r: 1.8, delay: 1.6 },
  { x: 1100, y: 130, r: 2.0, delay: 2.4 },
];

const EDGES: [number, number][] = [
  [0, 1], [1, 2], [2, 3], [3, 4], [4, 5], [5, 6], [6, 7], [7, 8],
  [1, 9], [9, 10], [3, 10], [10, 11], [7, 11], [8, 12], [11, 12], [5, 10],
];

export function ConstellationHero() {
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden>
      <div className="bg-grid-mesh absolute inset-0 opacity-75 [mask-image:radial-gradient(ellipse_85%_60%_at_50%_15%,black,transparent)]" />
      <svg
        viewBox="0 0 1200 220"
        preserveAspectRatio="xMidYMin slice"
        className="absolute inset-x-0 top-0 h-[300px] w-full opacity-90 sm:h-[360px]"
      >
        <defs>
          <radialGradient id="horizon-glow" cx="50%" cy="0%" r="75%">
            <stop offset="0%" stopColor="#4fb8c4" stopOpacity="0.28" />
            <stop offset="45%" stopColor="#1b5660" stopOpacity="0.18" />
            <stop offset="100%" stopColor="#060b0d" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="fade-mask-grad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="white" stopOpacity="1" />
            <stop offset="100%" stopColor="white" stopOpacity="0" />
          </linearGradient>
          <mask id="fade-mask">
            <rect x="0" y="0" width="1200" height="220" fill="url(#fade-mask-grad)" />
          </mask>
        </defs>

        <rect x="0" y="0" width="1200" height="220" fill="url(#horizon-glow)" />

        <g mask="url(#fade-mask)" stroke="#4fb8c4" strokeOpacity="0.32" strokeWidth="1">
          {EDGES.map(([a, b], i) => (
            <line
              key={i}
              x1={NODES[a].x}
              y1={NODES[a].y}
              x2={NODES[b].x}
              y2={NODES[b].y}
              className={i % 2 === 0 ? "animate-signal-flow" : undefined}
            />
          ))}
        </g>

        <g mask="url(#fade-mask)">
          {NODES.map((n, i) => (
            <circle
              key={i}
              cx={n.x}
              cy={n.y}
              r={n.r}
              fill="#5ed0dc"
              className="animate-node-pulse"
              style={{ animationDelay: `${n.delay}s` }}
            />
          ))}
        </g>
      </svg>
    </div>
  );
}
