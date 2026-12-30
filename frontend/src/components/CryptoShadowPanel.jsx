import React, { useCallback, useEffect, useState } from 'react'
import { ShieldCheck, Bot, UserCheck, ThumbsUp, ThumbsDown, Download, CheckCircle2, Ban } from 'lucide-react'

const HNDL_BADGE = {
  critical: 'bg-red-500/20 text-red-300 border-red-500/40',
  high: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
  medium: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  low: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
}

export default function CryptoShadowPanel() {
  const [posture, setPosture] = useState({ hosts: [], kex_distribution: {} })
  const [shadowData, setShadowData] = useState({ events: [], providers: [], approved_domains: [], blocked_domains: [] })
  const [identities, setIdentities] = useState([])
  const [feedbackMsg, setFeedbackMsg] = useState('')

  const refresh = useCallback(async () => {
    try {
      const [p, s, i] = await Promise.all([
        fetch('/api/v1/soc/crypto-posture').then((r) => r.json()),
        fetch('/api/v1/soc/shadow-ai').then((r) => r.json()),
        fetch('/api/v1/soc/identities').then((r) => r.json()),
      ])
      setPosture(p)
      setShadowData(s)
      setIdentities(i.identities || [])
    } catch {
      // ignore
    }
  }, [])

  useEffect(() => {
    refresh()
    const t = setInterval(refresh, 4000)
    return () => clearInterval(t)
  }, [refresh])

  const sendFeedback = async (ip, verdict) => {
    const res = await fetch('/api/v1/soc/feedback', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ip, verdict, analyst: 'soc-lead' }),
    }).then((r) => r.json())
    setFeedbackMsg(`Feedback saved for ${ip}: ${verdict.toUpperCase()} (threshold offset: ${res.feedback?.threshold_offset})`)
    refresh()
  }

  const setAiPolicy = async (domain, policy) => {
    await fetch('/api/v1/soc/shadow-ai/policy', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ domain, policy }),
    })
    setFeedbackMsg(`Shadow AI policy updated: ${domain} -> ${policy.toUpperCase()}`)
    refresh()
  }

  const exportCisoReport = () => {
    const pqcFindings = (posture.hosts || []).map((h) => ({
      ...h,
      why_suspicious:
        h.hndl_risk === 'HIGH' || h.hndl_risk === 'CRITICAL'
          ? 'Traffic uses classical/legacy cryptography without Post-Quantum ML-KEM hybrid key exchange, exposing sessions to Harvest-Now-Decrypt-Later (HNDL) interception.'
          : 'Monitor cryptographic posture for full CNSA 2.0 / NIST PQC compliance.',
      how_detected:
        'Passively audited TLS handshake versions, cipher suites, X.509 metadata, and key-exchange groups (X25519MLKEM768 vs RSA/ECDHE).',
      what_caused: `Host ${h.ip} observed with TLS ${(h.tls_versions || ['unknown']).join(', ')} (PQC score ${h.pqc_score}%, HNDL risk ${h.hndl_risk}).`,
    }))
    const shadowFindings = (shadowData.events || []).map((ev) => ({
      ...ev,
      why_suspicious:
        'Outbound prompts followed by steady Server-Sent Event (SSE) token streaming indicate unauthorized external GenAI/LLM usage and potential source-code/PII exfiltration.',
      how_detected:
        'Detected by analyzing encrypted TLS packet-size asymmetry and SSE token-streaming inter-arrival cadence without decryption.',
      what_caused: `Host ${ev.src_ip} sent ${ev.bytes_out} B outbound to ${ev.domain} across ${ev.sse_chunks} SSE response chunks.`,
    }))
    const report = {
      generated_at: new Date().toISOString(),
      pqc_posture: { ...posture, hosts: pqcFindings },
      shadow_ai: { ...shadowData, events: shadowFindings },
    }
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `ciso-pqc-shadowai-report-${Date.now()}.json`
    a.click()
    URL.revokeObjectURL(url)
  }

  const shadowEvents = shadowData.events || []

  return (
    <div className="space-y-5">
      {feedbackMsg && (
        <div className="rounded-lg border border-indigo-500/40 bg-indigo-500/10 px-4 py-2 text-xs text-indigo-300">
          {feedbackMsg}
        </div>
      )}

      {/* CISO PQC & Shadow AI KPI Strip */}
      <section className="grid grid-cols-2 gap-4 md:grid-cols-6">
        {[
          { label: 'Audited Hosts', value: posture.total_audited_hosts ?? 0, color: 'text-sky-400' },
          { label: 'Avg PQC Readiness', value: `${posture.avg_pqc_readiness_score ?? 0}%`, color: 'text-emerald-400' },
          { label: 'NIST / CNSA 2.0', value: `${posture.nist_cnsa_compliance_pct ?? 0}%`, color: 'text-cyan-400' },
          { label: 'ML-KEM Compliant', value: posture.pqc_compliant_hosts ?? 0, color: 'text-emerald-300' },
          { label: 'HNDL High/Crit Risk', value: posture.hndl_high_risk_hosts ?? 0, color: 'text-orange-400' },
          { label: 'Shadow AI Events', value: shadowEvents.length, color: 'text-rose-400' },
        ].map((k) => (
          <div key={k.label} className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <p className="text-[11px] text-slate-400">{k.label}</p>
            <p className={`mt-1.5 font-mono text-2xl font-bold ${k.color}`}>{k.value}</p>
          </div>
        ))}
      </section>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Next-Level PQC, HNDL & Remediation Table */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <ShieldCheck className="h-4 w-4 text-emerald-400" /> PQC & Harvest-Now-Decrypt-Later (HNDL) Auditor
            </h2>
            <button
              onClick={exportCisoReport}
              className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] text-slate-200 hover:bg-slate-700"
            >
              <Download className="h-3 w-3" /> CISO Report
            </button>
          </div>

          <div className="max-h-80 overflow-y-auto pr-2">
            <table className="w-full text-left font-mono text-xs">
              <thead className="sticky top-0 border-b border-slate-800 bg-slate-900 text-[11px] text-slate-400">
                <tr>
                  <th className="py-2 pr-2">Host IP</th>
                  <th className="py-2 pr-2">TLS / KEX</th>
                  <th className="py-2 pr-2">HNDL Risk</th>
                  <th className="py-2 pr-2">Remediation</th>
                  <th className="py-2 pr-2 text-right">Score</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {(posture.hosts || []).map((h) => (
                  <tr key={h.ip}>
                    <td className="whitespace-nowrap py-2 pr-2 text-sky-400">{h.ip}</td>
                    <td className="py-2 pr-2 text-[11px] text-slate-300">
                      {(h.tls_versions || []).join(', ') || '—'}
                      {h.kex_algorithms?.length > 0 && (
                        <span className="block text-[10px] text-cyan-300">{h.kex_algorithms.join(', ')}</span>
                      )}
                    </td>
                    <td className="py-2 pr-2 font-sans">
                      <span className={`rounded border px-1.5 py-0.5 text-[10px] uppercase ${HNDL_BADGE[h.hndl_risk_level] || HNDL_BADGE.low}`}>
                        {h.hndl_risk_level || 'low'}
                      </span>
                    </td>
                    <td className="max-w-[200px] py-2 pr-2 font-sans text-[11px] text-slate-400">{h.remediation}</td>
                    <td className="py-2 pr-2 text-right font-semibold text-white">{h.pqc_readiness_score}%</td>
                  </tr>
                ))}
                {!(posture.hosts || []).length && (
                  <tr>
                    <td colSpan={5} className="py-6 text-center font-sans text-slate-500">
                      No TLS/QUIC sessions audited yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Next-Level Shadow AI & Covert LLM Exfiltration */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Bot className="h-4 w-4 text-rose-400" /> Shadow AI & LLM Exfiltration Monitor
            </h2>
            <span className="text-[11px] text-slate-400">
              Approved: {(shadowData.approved_domains || []).length} • Blocked: {(shadowData.blocked_domains || []).length}
            </span>
          </div>
          <div className="max-h-80 space-y-2.5 overflow-y-auto pr-1">
            {shadowEvents.map((ev, idx) => (
              <div key={idx} className="rounded-lg border border-rose-500/30 bg-rose-950/20 p-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-mono font-semibold text-white">
                      {ev.src_ip} → {ev.evidence?.provider_sni}
                    </span>
                    <span className="ml-2 rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-amber-300">
                      {ev.evidence?.leak_classification || 'GenAI Upload'}
                    </span>
                  </div>
                  <span className="rounded bg-rose-500/20 px-2 py-0.5 font-mono text-[10px] text-rose-300">
                    Conf {(ev.confidence * 100).toFixed(0)}%
                  </span>
                </div>
                <p className="mt-1 text-[11px] text-slate-300">
                  Provider: <strong className="text-sky-300">{ev.evidence?.provider_name || ev.evidence?.matched_genai_domain}</strong> • Outbound:{' '}
                  <strong className="text-amber-300">{ev.evidence?.outbound_prompt_bytes} B</strong> • SSE Chunks: {ev.evidence?.inbound_sse_chunks}
                </p>
                {ev.evidence?.provider_sni && ev.evidence.provider_sni !== 'encrypted-sse-llm' && (
                  <div className="mt-2 flex gap-2">
                    <button
                      onClick={() => setAiPolicy(ev.evidence.provider_sni, 'approve')}
                      className="inline-flex items-center gap-1 rounded bg-emerald-600/20 px-2 py-1 text-[10px] text-emerald-300 hover:bg-emerald-600/40"
                    >
                      <CheckCircle2 className="h-3 w-3" /> Approve Provider
                    </button>
                    <button
                      onClick={() => setAiPolicy(ev.evidence.provider_sni, 'block')}
                      className="inline-flex items-center gap-1 rounded bg-red-600/25 px-2 py-1 text-[10px] text-red-300 hover:bg-red-600/45"
                    >
                      <Ban className="h-3 w-3" /> Block Provider
                    </button>
                  </div>
                )}
              </div>
            ))}
            {!shadowEvents.length && (
              <p className="py-6 text-center text-xs text-slate-500">No unauthorized Shadow AI LLM exfiltration detected.</p>
            )}
          </div>
        </div>
      </div>

      {/* Passive Identity Attribution & Analyst Feedback Loop */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
          <UserCheck className="h-4 w-4 text-cyan-400" /> Passive Identity Attribution & False-Positive Feedback Loop
        </h2>
        <div className="max-h-64 overflow-y-auto pr-2">
          <table className="w-full text-left font-mono text-xs">
            <thead className="border-b border-slate-800 text-[11px] text-slate-400">
              <tr>
                <th className="py-2 pr-3">IP Address</th>
                <th className="py-2 pr-3">User / Identity</th>
                <th className="py-2 pr-3">Hostname</th>
                <th className="py-2 pr-3">Asset Role</th>
                <th className="py-2 pr-3">Source</th>
                <th className="py-2 pr-2 text-right">Analyst Feedback (No Retraining)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {identities.slice(0, 25).map((id) => (
                <tr key={id.ip}>
                  <td className="py-2 pr-3 text-sky-400">{id.ip}</td>
                  <td className="py-2 pr-3 text-emerald-300">{id.username || '—'}</td>
                  <td className="py-2 pr-3 text-slate-200">{id.hostname || '—'}</td>
                  <td className="py-2 pr-3 font-sans text-slate-300">{id.role}</td>
                  <td className="py-2 pr-3 text-slate-400">{id.source}</td>
                  <td className="py-2 pr-2 text-right font-sans">
                    <div className="inline-flex gap-1.5">
                      <button
                        onClick={() => sendFeedback(id.ip, 'benign')}
                        className="inline-flex items-center gap-1 rounded bg-emerald-600/20 px-2 py-1 text-[11px] text-emerald-300 hover:bg-emerald-600/40"
                      >
                        <ThumbsUp className="h-3 w-3" /> Mark Benign
                      </button>
                      <button
                        onClick={() => sendFeedback(id.ip, 'threat')}
                        className="inline-flex items-center gap-1 rounded bg-red-600/20 px-2 py-1 text-[11px] text-red-300 hover:bg-red-600/40"
                      >
                        <ThumbsDown className="h-3 w-3" /> Confirm Threat
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
              {!identities.length && (
                <tr>
                  <td colSpan={6} className="py-6 text-center font-sans text-slate-500">
                    No passive asset identities mapped yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
