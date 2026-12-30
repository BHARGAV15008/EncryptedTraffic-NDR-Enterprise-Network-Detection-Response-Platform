import React, { useState } from 'react'
import { UploadCloud, FileText, CheckCircle2, AlertTriangle, Download, ShieldAlert } from 'lucide-react'
import { ndrClient } from '../api/ndrClient'

export default function FileUploadAnalyzer({ onAnalyzed }) {
  const [selectedFile, setSelectedFile] = useState(null)
  const [filePathInput, setFilePathInput] = useState('data/raw/csv/ALLFLOWMETER_HIKARI2021.csv')
  const [analyzeAll, setAnalyzeAll] = useState(false)
  const [maxRecords, setMaxRecords] = useState(500)
  const [loading, setLoading] = useState(false)
  const [report, setReport] = useState(null)

  const effectiveLimit = analyzeAll ? 0 : Math.max(1, Number(maxRecords) || 500)

  const handleUploadSubmit = async (e) => {
    e.preventDefault()
    if (!selectedFile) return
    setLoading(true)
    setReport(null)
    try {
      const res = await ndrClient.uploadAnalyzeFile(selectedFile, effectiveLimit)
      setReport(res)
      onAnalyzed?.()
    } catch (err) {
      setReport({ error: err.message })
    } finally {
      setLoading(false)
    }
  }

  const handlePathSubmit = async (e) => {
    e.preventDefault()
    setLoading(true)
    setReport(null)
    try {
      const res = await ndrClient.analyzeFile(filePathInput, effectiveLimit)
      setReport(res)
      onAnalyzed?.()
    } catch (err) {
      setReport({ error: err.message })
    } finally {
      setLoading(false)
    }
  }

  const handleDownloadReport = () => {
    if (!report) return
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `ndr-forensic-report-${Date.now()}.json`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-5">
      {/* Shared Flow Scope Controls */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-slate-900/70 px-5 py-3 text-xs">
        <div className="flex flex-wrap items-center gap-4">
          <span className="font-semibold text-white">Analysis Scope:</span>
          <label className="inline-flex cursor-pointer items-center gap-2 text-slate-200">
            <input
              type="checkbox"
              checked={analyzeAll}
              onChange={(e) => setAnalyzeAll(e.target.checked)}
              className="h-4 w-4 rounded border-slate-700 bg-slate-950 text-indigo-600"
            />
            <span className="font-medium text-indigo-300">Analyze Entire File (All Flows)</span>
          </label>

          {!analyzeAll && (
            <label className="flex items-center gap-2 text-slate-300">
              Custom max flows:
              <input
                type="number"
                min={1}
                value={maxRecords}
                onChange={(e) => setMaxRecords(e.target.value)}
                className="w-28 rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1 font-mono text-xs text-white"
              />
            </label>
          )}
        </div>
        <span className="text-[11px] text-slate-400">
          {analyzeAll ? 'Mode: Full file scan (all rows/packets)' : `Mode: Up to ${effectiveLimit} flows`}
        </span>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Upload Local PCAP / CSV / ARFF / JSONL */}
        <form onSubmit={handleUploadSubmit} className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
          <div>
            <h2 className="text-base font-semibold text-white">1. Upload Capture File (PCAP / PCAPNG / CSV / ARFF / JSONL)</h2>
            <p className="text-xs text-slate-400">
              Upload any network capture to auto-detect format, distinguish traffic categories, and flag all attacks/suspicious flows.
            </p>
          </div>

          <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-700 bg-slate-950/70 p-6 transition hover:border-indigo-500">
            <UploadCloud className="mb-2 h-8 w-8 text-indigo-400" />
            <span className="text-xs font-medium text-slate-200">
              {selectedFile ? selectedFile.name : 'Click to select .pcap, .pcapng, .csv, .arff, or .jsonl'}
            </span>
            <span className="mt-1 text-[11px] text-slate-500">
              {selectedFile ? `${(selectedFile.size / 1024).toFixed(1)} KB ready` : 'Supports Wireshark PCAP, Weka ARFF, CIC/HIKARI/Darknet/ISCX CSV'}
            </span>
            <input
              type="file"
              accept=".pcap,.pcapng,.cap,.csv,.arff,.json,.jsonl,.ndjson"
              onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
              className="hidden"
            />
          </label>

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={!selectedFile || loading}
              className="rounded-lg bg-indigo-600 px-5 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              {loading ? 'Analyzing File...' : 'Upload & Generate IDS Report'}
            </button>
          </div>
        </form>

        {/* Server-Side Dataset Path Analyzer */}
        <form onSubmit={handlePathSubmit} className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
          <div>
            <h2 className="text-base font-semibold text-white">2. Analyze Server Capture / Dataset Path</h2>
            <p className="text-xs text-slate-400">
              Directly inspect repository datasets or gateway PCAP archives on disk without re-uploading.
            </p>
          </div>

          <div className="flex gap-2">
            <input
              type="text"
              value={filePathInput}
              onChange={(e) => setFilePathInput(e.target.value)}
              className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-slate-200 focus:border-indigo-500 focus:outline-none"
              placeholder="Path to .pcap, .csv, .arff, or .jsonl"
            />
            <button
              type="submit"
              disabled={loading}
              className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              {loading ? 'Analyzing...' : 'Analyze Path'}
            </button>
          </div>

          <div>
            <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">Quick Dataset Presets</p>
            <div className="flex flex-wrap gap-2 text-[11px]">
              {[
                { label: 'HIKARI2021 (CSV)', path: 'data/raw/csv/ALLFLOWMETER_HIKARI2021.csv' },
                { label: 'Darknet (CSV)', path: 'data/raw/csv/Darknet.csv' },
                { label: 'CIC-IDS2017 DDoS (CSV)', path: 'data/raw/csv/MachineLearningCVE/Friday-WorkingHours-Afternoon-DDos.pcap_ISCX.csv' },
                { label: 'Scenario B (CSV)', path: 'data/raw/csv/Scenario-B-merged_5s.csv' },
                { label: 'Scenario A1 VPN (ARFF)', path: 'data/raw/arff/Scenario A1-ARFF/TimeBasedFeatures-Dataset-15s-VPN.arff' },
              ].map((p) => (
                <button
                  key={p.path}
                  type="button"
                  onClick={() => setFilePathInput(p.path)}
                  className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1 font-mono text-slate-300 hover:border-indigo-500 hover:text-white"
                >
                  <FileText className="h-3 w-3 text-indigo-400" />
                  {p.label}
                </button>
              ))}
            </div>
          </div>
        </form>
      </div>

      {/* Detailed IDS Forensic Report */}
      {report && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-5 space-y-5">
          {report.error ? (
            <div className="flex items-center gap-2 text-sm text-red-400">
              <AlertTriangle className="h-4 w-4" />
              {report.error}
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
                <div className="flex items-center gap-2 text-sm font-semibold text-emerald-300">
                  <CheckCircle2 className="h-5 w-5" />
                  IDS Forensic Report: {report.filename || report.file} ({report.detected_format?.toUpperCase()})
                </div>
                <button
                  onClick={handleDownloadReport}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
                >
                  <Download className="h-3.5 w-3.5" /> Export JSON Report
                </button>
              </div>

              {/* Report Summary KPIs */}
              <div className="grid grid-cols-2 gap-4 md:grid-cols-6">
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                  <p className="text-[11px] text-slate-400">Total Flows Analyzed</p>
                  <p className="mt-1 font-mono text-xl font-bold text-white">{report.flows_extracted}</p>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                  <p className="text-[11px] text-slate-400">Benign / Normal</p>
                  <p className="mt-1 font-mono text-xl font-bold text-emerald-400">{report.benign_flows ?? 0}</p>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                  <p className="text-[11px] text-slate-400">Suspicious / Attacks</p>
                  <p className="mt-1 font-mono text-xl font-bold text-red-400">{report.suspicious_flows_count ?? 0}</p>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                  <p className="text-[11px] text-slate-400">Unidentified Suspicious</p>
                  <p className="mt-1 font-mono text-xl font-bold text-amber-400">{report.unidentified_suspicious_count ?? 0}</p>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                  <p className="text-[11px] text-slate-400">Avg / Max Susp. Score</p>
                  <p className="mt-1 font-mono text-lg font-bold text-orange-300">
                    {report.avg_suspicious_score ?? 0} / {report.max_suspicious_score ?? 0}
                  </p>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                  <p className="text-[11px] text-slate-400">Analysis Time</p>
                  <p className="mt-1 font-mono text-xl font-bold text-sky-400">{report.processing_time_ms ?? 0} ms</p>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">Traffic Category Distinction</h3>
                  <div className="space-y-1.5 text-xs">
                    {Object.entries(report.traffic_categories || {}).map(([cat, count]) => (
                      <div key={cat} className="flex items-center justify-between">
                        <span className="text-sky-300">{cat}</span>
                        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-slate-200">{count}</span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">IDS Attack & Threat Breakdown</h3>
                  <div className="space-y-1.5 text-xs">
                    {Object.entries(report.threat_breakdown || {}).map(([cls, count]) => (
                      <div key={cls} className="flex items-center justify-between">
                        <span className={cls === 'Normal' ? 'text-emerald-300' : 'font-semibold text-amber-300'}>{cls}</span>
                        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-slate-200">{count}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {/* Detailed Suspicious Flows Table */}
              <div className="rounded-lg border border-slate-800 bg-slate-950/80 p-4">
                <div className="mb-3 flex items-center justify-between">
                  <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-red-300">
                    <ShieldAlert className="h-4 w-4" /> Detailed Suspicious Flows & Attack Evidence (
                    {(report.suspicious_flows || []).length} shown)
                  </h3>
                </div>
                {(report.suspicious_flows || []).length > 0 ? (
                  <div className="max-h-80 overflow-y-auto">
                    <table className="w-full text-left font-mono text-xs">
                      <thead className="sticky top-0 border-b border-slate-800 bg-slate-900 text-[11px] text-slate-400">
                        <tr>
                          <th className="py-2 pr-3">Source → Destination</th>
                          <th className="py-2 pr-3">Proto</th>
                          <th className="py-2 pr-3">Category</th>
                          <th className="py-2 pr-3">Attack / Verdict</th>
                          <th className="py-2 pr-3">Risk</th>
                          <th className="py-2">Reason / Label</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/60">
                        {report.suspicious_flows.map((sf, idx) => (
                          <tr key={idx} className="hover:bg-slate-900/60">
                            <td className="whitespace-nowrap py-2 pr-3 text-sky-400">
                              {sf.src_ip}:{sf.src_port} → <span className="text-slate-200">{sf.dst_ip}:{sf.dst_port}</span>
                            </td>
                            <td className="py-2 pr-3 text-slate-300">{sf.protocol}</td>
                            <td className="py-2 pr-3 font-sans text-slate-300">{sf.traffic_category}</td>
                            <td className="py-2 pr-3 font-sans font-semibold text-amber-300">{sf.threat_class}</td>
                            <td className="py-2 pr-3">
                              <span className="rounded bg-red-500/20 px-1.5 py-0.5 text-red-300">{sf.risk_score}</span>
                            </td>
                            <td className="py-2 font-sans text-slate-400">
                              {sf.reason} {sf.raw_label ? `(${sf.raw_label})` : ''}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="text-xs text-emerald-400">No suspicious or attack flows detected in this capture.</p>
                )}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  )
}
