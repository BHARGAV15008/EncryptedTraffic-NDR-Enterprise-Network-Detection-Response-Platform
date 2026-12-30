import React, { useEffect, useState } from 'react'
import { ShieldAlert, Download, X, Sparkles, Clock, AlertTriangle } from 'lucide-react'
import { ndrClient } from '../api/ndrClient'

const REASON_SEV_BADGE = {
  critical: 'bg-red-500/20 text-red-300 border-red-500/40',
  high: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
  medium: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  low: 'bg-sky-500/20 text-sky-300 border-sky-500/40',
}

export default function AssetInvestigationDrawer({ ip, onClose, onQuarantined }) {
  const [narrative, setNarrative] = useState(null)
  const [timeline, setTimeline] = useState([])
  const [loading, setLoading] = useState(false)
  const [blocking, setBlocking] = useState(false)

  useEffect(() => {
    if (!ip) return
    setLoading(true)
    Promise.all([ndrClient.getNarrative(ip), ndrClient.getAssetTimeline(ip)])
      .then(([nar, tl]) => {
        setNarrative(nar)
        setTimeline(tl.timeline || [])
      })
      .finally(() => setLoading(false))
  }, [ip])

  if (!ip) return null

  const handleQuarantine = async () => {
    setBlocking(true)
    try {
      await ndrClient.quarantineIp(ip, 'Analyst one-click quarantine from Investigation Drawer')
      onQuarantined?.()
    } finally {
      setBlocking(false)
    }
  }

  const exportInvestigationReport = () => {
    const report = {
      generated_at: new Date().toISOString(),
      host_ip: ip,
      risk_score: narrative?.risk_score ?? 0,
      risk_level: narrative?.risk_level ?? 'low',
      kill_chain_stage: narrative?.kill_chain_stage,
      narrative: narrative?.narrative,
      recommended_action: narrative?.recommended_action,
      suspicious_reasons: narrative?.suspicious_reasons || [],
      attack_timeline: timeline,
    }
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `investigation-report-${ip.replace(/[:/]/g, '_')}-${Date.now()}.json`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="fixed inset-y-0 right-0 z-50 flex w-full max-w-2xl flex-col border-l border-slate-800 bg-slate-900 shadow-2xl">
      <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
        <div>
          <p className="text-xs uppercase tracking-wider text-slate-400">Host Investigation & Risk Report</p>
          <h2 className="font-mono text-lg font-semibold text-white">{ip}</h2>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={exportInvestigationReport}
            disabled={!narrative}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700 disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" />
            Export Report
          </button>
          <button
            onClick={handleQuarantine}
            disabled={blocking}
            className="inline-flex items-center gap-1.5 rounded-md bg-red-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-red-500 disabled:opacity-50"
          >
            <ShieldAlert className="h-4 w-4" />
            {blocking ? 'Blocking...' : 'Quarantine IP'}
          </button>
          <button onClick={onClose} className="rounded-md p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white">
            <X className="h-5 w-5" />
          </button>
        </div>
      </div>

      <div className="flex-1 space-y-5 overflow-y-auto p-5">
        {loading ? (
          <p className="text-sm text-slate-400">Loading host telemetry & AI narrative...</p>
        ) : (
          <>
            {narrative && (
              <div className="rounded-lg border border-indigo-500/30 bg-indigo-950/30 p-4">
                <div className="mb-2 flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-indigo-300">
                    <Sparkles className="h-4 w-4" /> AI Incident Narrative
                  </span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-xs text-amber-300">
                    Risk {narrative.risk_score}/100 ({narrative.risk_level})
                  </span>
                </div>
                <p className="text-sm leading-relaxed text-slate-200">{narrative.narrative}</p>
                <p className="mt-2 text-xs text-emerald-300">
                  <strong>Recommended Action:</strong> {narrative.recommended_action}
                </p>
              </div>
            )}

            {/* All Suspicious Reasons: Why, How & What Caused It */}
            <div>
              <h3 className="mb-3 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-amber-300">
                <AlertTriangle className="h-4 w-4" /> All Suspicious Reasons — Why, How & Root Cause ({(narrative?.suspicious_reasons || []).length})
              </h3>
              <div className="space-y-3">
                {(narrative?.suspicious_reasons || []).map((r) => (
                  <div
                    key={r.id}
                    className="rounded-lg border border-slate-700/80 bg-slate-950/80 p-3.5 text-xs space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-white">{r.title}</span>
                      <div className="flex items-center gap-1.5">
                        <span className="rounded border border-slate-700 bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                          {r.category}
                        </span>
                        <span
                          className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                            REASON_SEV_BADGE[r.severity] || REASON_SEV_BADGE.medium
                          }`}
                        >
                          {r.severity}
                        </span>
                      </div>
                    </div>

                    <div className="space-y-1.5 text-[11.5px] leading-relaxed">
                      <p className="text-slate-200">
                        <span className="font-semibold text-rose-300">Why it is suspicious: </span>
                        {r.why}
                      </p>
                      <p className="text-slate-200">
                        <span className="font-semibold text-sky-300">How it works & was detected: </span>
                        {r.how}
                      </p>
                      <p className="text-slate-200">
                        <span className="font-semibold text-amber-300">What caused it (Root Cause): </span>
                        {r.what_caused}
                      </p>
                    </div>

                    {r.mitre_techniques?.length > 0 && (
                      <div className="flex flex-wrap gap-1 pt-1">
                        {r.mitre_techniques.map((tid) => (
                          <span
                            key={tid}
                            className="rounded bg-indigo-500/15 px-1.5 py-0.5 font-mono text-[10px] text-indigo-300"
                          >
                            {tid}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
                {!(narrative?.suspicious_reasons || []).length && (
                  <p className="rounded-lg border border-slate-800 bg-slate-950/50 p-3 text-xs text-slate-400">
                    No suspicious indicators triggered for this host. Traffic matches normal baseline.
                  </p>
                )}
              </div>
            </div>

            <div>
              <h3 className="mb-3 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <Clock className="h-4 w-4" /> Attack Timeline ({timeline.length})
              </h3>
              <div className="space-y-3">
                {timeline.map((ev, idx) => (
                  <div key={idx} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-semibold text-slate-200">
                        {ev.src_ip} → {ev.dst_ip}:{ev.dst_port} ({ev.protocol})
                      </span>
                      <span className="text-slate-400">
                        {new Date(ev.timestamp * 1000).toLocaleTimeString()}
                      </span>
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                      <span className="rounded bg-red-500/20 px-1.5 py-0.5 text-red-300">
                        Risk {ev.instant_risk}
                      </span>
                      {ev.behavioral_hits?.map((b, i) => (
                        <span key={i} className="rounded bg-amber-500/20 px-1.5 py-0.5 text-amber-300">
                          {b.detector_name}
                        </span>
                      ))}
                      {ev.ja4 && (
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-cyan-300">
                          JA4: {ev.ja4.slice(0, 18)}…
                        </span>
                      )}
                    </div>
                    {ev.anomaly_reasons?.length > 0 && (
                      <div className="mt-1.5 space-y-0.5 text-[11px] text-amber-300">
                        {ev.anomaly_reasons.map((ar, ai) => (
                          <div key={ai}>• {ar}</div>
                        ))}
                      </div>
                    )}
                    {ev.mitre?.[0]?.explainability?.top_shap_drivers?.length > 0 && (
                      <div className="mt-2 space-y-1 border-t border-slate-800/80 pt-2">
                        <p className="text-[10px] uppercase tracking-wider text-slate-400">SHAP / Feature Drivers</p>
                        {ev.mitre[0].explainability.top_shap_drivers.slice(0, 3).map((d, di) => (
                          <div key={di} className="flex items-center justify-between gap-2 text-[11px]">
                            <span className="truncate font-mono text-slate-300">{d.feature}</span>
                            <div className="flex items-center gap-1.5">
                              <div className="h-1.5 w-20 overflow-hidden rounded bg-slate-800">
                                <div
                                  className="h-full bg-indigo-400"
                                  style={{ width: `${Math.min(100, Math.abs(d.attribution) * 20)}%` }}
                                />
                              </div>
                              <span className="w-12 text-right font-mono text-indigo-300">{d.attribution}</span>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
                {!timeline.length && <p className="text-xs text-slate-500">No correlated timeline events yet.</p>}
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
