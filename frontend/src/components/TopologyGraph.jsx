import React, { useMemo, useState } from 'react'

const RISK_COLORS = {
  critical: '#ef4444',
  high: '#f97316',
  medium: '#eab308',
  low: '#22c55e',
}

export default function TopologyGraph({ topology, onSelectHost }) {
  const { nodes = [], edges = [] } = topology || {}
  const [hovered, setHovered] = useState(null)

  const layout = useMemo(() => {
    const w = 720
    const h = 340
    const cx = w / 2
    const cy = h / 2
    const pos = {}

    const internalNodes = [...nodes]
      .filter((n) => n.role === 'internal' || !n.role)
      .sort((a, b) => (b.risk_score || 0) - (a.risk_score || 0))
      .slice(0, 10)
    const peerNodes = [...nodes]
      .filter((n) => n.role && n.role !== 'internal')
      .sort((a, b) => (b.risk_score || 0) - (a.risk_score || 0))
      .slice(0, 12)

    // Place internal hosts in inner ring, external/destination peers in outer ring
    const innerR = peerNodes.length ? 85 : 120
    const outerR = 148

    internalNodes.forEach((n, idx) => {
      const angle = (2 * Math.PI * idx) / Math.max(internalNodes.length, 1) - Math.PI / 2
      pos[n.id] = {
        x: cx + innerR * Math.cos(angle) * 1.45,
        y: cy + innerR * Math.sin(angle),
        node: n,
      }
    })

    peerNodes.forEach((n, idx) => {
      const angle = (2 * Math.PI * idx) / Math.max(peerNodes.length, 1) - Math.PI / 3
      pos[n.id] = {
        x: cx + outerR * Math.cos(angle) * 1.65,
        y: cy + outerR * Math.sin(angle),
        node: n,
      }
    })

    const allPlaced = [...internalNodes, ...peerNodes]
    return { w, h, pos, allPlaced }
  }, [nodes])

  if (!nodes.length) {
    return (
      <div className="flex h-80 items-center justify-center rounded-xl border border-slate-800/80 bg-slate-950/60 text-sm text-slate-400">
        No east-west traffic flows observed yet. Run synthetic replay or connect sensor.
      </div>
    )
  }

  return (
    <div className="relative overflow-hidden rounded-xl border border-slate-800/80 bg-[radial-gradient(ellipse_at_center,_rgba(30,41,59,0.55)_0%,_rgba(2,6,23,0.95)_75%)]">
      {/* Legend */}
      <div className="absolute left-3 top-2.5 z-10 flex flex-wrap items-center gap-3 rounded-lg border border-slate-800/80 bg-slate-900/80 px-2.5 py-1 text-[10px] text-slate-300 backdrop-blur">
        <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-red-500" /> Critical</span>
        <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-orange-500" /> High</span>
        <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-amber-500" /> Medium</span>
        <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-emerald-500" /> Low</span>
        <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-purple-500" /> Quarantined</span>
      </div>

      {hovered && (
        <div className="absolute right-3 top-2.5 z-10 rounded-lg border border-slate-700 bg-slate-900/95 px-3 py-1.5 text-[11px] shadow-lg">
          <p className="font-mono font-semibold text-white">{hovered.id}</p>
          <p className="text-slate-400">
            Risk: <span className="font-mono text-slate-200">{hovered.risk_score}</span> ({hovered.risk_level})
          </p>
        </div>
      )}

      <svg viewBox={`0 0 ${layout.w} ${layout.h}`} className="h-80 w-full select-none">
        <defs>
          <marker id="arrow-normal" markerWidth="6" markerHeight="6" refX="15" refY="3" orient="auto">
            <path d="M0,0 L0,6 L6,3 z" fill="#475569" />
          </marker>
          <marker id="arrow-hot" markerWidth="7" markerHeight="7" refX="15" refY="3.5" orient="auto">
            <path d="M0,0 L0,7 L7,3.5 z" fill="#ef4444" />
          </marker>
          <filter id="glow">
            <feGaussianBlur stdDeviation="2.5" result="coloredBlur" />
            <feMerge>
              <feMergeNode in="coloredBlur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {edges.map((e, idx) => {
          const s = layout.pos[e.source]
          const t = layout.pos[e.target]
          if (!s || !t) return null
          const isHot = e.max_risk >= 75
          const isMed = e.max_risk >= 40 && e.max_risk < 75
          return (
            <line
              key={idx}
              x1={s.x}
              y1={s.y}
              x2={t.x}
              y2={t.y}
              stroke={isHot ? '#ef4444' : isMed ? '#f59e0b' : '#334155'}
              strokeWidth={isHot ? 2.2 : 1.2}
              strokeDasharray={isHot ? '5 3' : undefined}
              strokeOpacity={isHot ? 0.9 : 0.55}
              markerEnd={isHot ? 'url(#arrow-hot)' : 'url(#arrow-normal)'}
            />
          )
        })}

        {layout.allPlaced.map((n) => {
          const p = layout.pos[n.id]
          const color = n.quarantined ? '#a855f7' : RISK_COLORS[n.risk_level] || '#38bdf8'
          const isHigh = n.risk_level === 'critical' || n.risk_level === 'high' || n.quarantined
          return (
            <g
              key={n.id}
              transform={`translate(${p.x}, ${p.y})`}
              className="cursor-pointer transition-transform"
              onClick={() => onSelectHost?.(n.id)}
              onMouseEnter={() => setHovered(n)}
              onMouseLeave={() => setHovered(null)}
            >
              {isHigh && <circle r={16} fill={color} fillOpacity={0.14} />}
              <circle
                r={10}
                fill="#0f172a"
                stroke={color}
                strokeWidth={2.4}
                filter={isHigh ? 'url(#glow)' : undefined}
              />
              <circle r={4} fill={color} />
              <rect
                x={-44}
                y={13}
                width={88}
                height={14}
                rx={4}
                fill="#020617"
                fillOpacity={0.85}
              />
              <text
                y={23}
                textAnchor="middle"
                className="fill-slate-200 text-[9px] font-mono font-medium"
              >
                {n.id}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}
