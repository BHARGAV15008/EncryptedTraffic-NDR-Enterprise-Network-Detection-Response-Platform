import React, { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity,
  Shield,
  ShieldAlert,
  Network,
  Download,
  CheckCircle,
  XCircle,
  Radio,
  Crosshair,
  Search,
  Terminal,
  UploadCloud,
  Play,
  Square,
  LayoutDashboard,
  Settings,
} from 'lucide-react'
import { ndrClient } from './api/ndrClient'
import TopologyGraph from './components/TopologyGraph'
import AssetInvestigationDrawer from './components/AssetInvestigationDrawer'
import PacketFlowInspector from './components/PacketFlowInspector'
import FileUploadAnalyzer from './components/FileUploadAnalyzer'
import SettingsAndAuthPanel from './components/SettingsAndAuthPanel'
import EnterpriseTenantConsole from './components/EnterpriseTenantConsole'
import CryptoShadowPanel from './components/CryptoShadowPanel'

const SEV_BADGE = {
  critical: 'bg-red-500/20 text-red-300 border-red-500/40',
  high: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
  medium: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  low: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
}

function severityFromScore(score) {
  if (score >= 90) return 'critical'
  if (score >= 75) return 'high'
  if (score >= 50) return 'medium'
  return 'low'
}

export default function App() {
  const [activeTab, setActiveTab] = useState('overview') // 'overview' | 'inspector' | 'upload' | 'settings'
  const [orgProfile, setOrgProfile] = useState({ company_name: 'EncryptedTraffic NDR', analyst_name: 'SOC Lead' })
  const [overview, setOverview] = useState({})
  const [alerts, setAlerts] = useState([])
  const [flows, setFlows] = useState([])
  const [packets, setPackets] = useState([])
  const [assets, setAssets] = useState([])
  const [topology, setTopology] = useState({ nodes: [], edges: [] })
  const [mitre, setMitre] = useState([])
  const [playbooks, setPlaybooks] = useState([])
  const [captureStatus, setCaptureStatus] = useState({})
  const [selectedIface, setSelectedIface] = useState('auto')
  const [filePathInput, setFilePathInput] = useState('data/raw/csv/ALLFLOWMETER_HIKARI2021.csv')
  const [fileReport, setFileReport] = useState(null)
  const [analyzingFile, setAnalyzingFile] = useState(false)
  const [captureMsg, setCaptureMsg] = useState('')
  const [wsStatus, setWsStatus] = useState('connecting')
  const [selectedIp, setSelectedIp] = useState(null)
  const [sevFilter, setSevFilter] = useState('all')
  const [searchQuery, setSearchQuery] = useState('')

  const refreshAll = useCallback(async () => {
    try {
      const [ov, al, fl, pk, as, tp, mt, pb, cap, cfg] = await Promise.all([
        ndrClient.getOverview(),
        ndrClient.getAlerts(100),
        ndrClient.getFlows(1000),
        ndrClient.getPackets(1000),
        ndrClient.getAssets(25),
        ndrClient.getTopology(),
        ndrClient.getMitreStats(),
        ndrClient.getPlaybooks(),
        ndrClient.getCaptureStatus(),
        ndrClient.getSettings(),
      ])
      setOverview(ov)
      setAlerts(al.alerts || [])
      setFlows(fl.flows || [])
      setPackets(pk.packets || [])
      setAssets(as.assets || [])
      setTopology(tp)
      setMitre(mt.techniques || [])
      setPlaybooks(pb.actions || [])
      setCaptureStatus(cap)
      if (cfg?.profile) setOrgProfile(cfg.profile)
    } catch {
      // backend may be starting
    }
  }, [])

  useEffect(() => {
    refreshAll()
    const timer = setInterval(refreshAll, 4000)
    const disconnect = ndrClient.connectAlertsWs((msg) => {
      if (msg.type === 'snapshot') {
        setAlerts(msg.data || [])
      } else if (msg.type === 'alert') {
        setAlerts((prev) => [msg.data, ...prev].slice(0, 120))
      } else if (msg.type === 'flow') {
        setFlows((prev) => [msg.data, ...prev].slice(0, 250))
      }
    }, setWsStatus)
    return () => {
      clearInterval(timer)
      disconnect()
    }
  }, [refreshAll])

  const filteredAlerts = useMemo(() => {
    return alerts.filter((al) => {
      const sev = severityFromScore(al.risk_score ?? 0)
      if (sevFilter !== 'all' && sev !== sevFilter) return false
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase()
        const hay = `${al.src_ip} ${al.dst_ip} ${al.threat_class} ${(al.mitre_techniques || []).join(' ')}`.toLowerCase()
        if (!hay.includes(q)) return false
      }
      return true
    })
  }, [alerts, sevFilter, searchQuery])

  const handleApprove = async (actionId, approve) => {
    await ndrClient.approvePlaybook(actionId, approve)
    refreshAll()
  }

  const handleQuickBlock = async (ip) => {
    await ndrClient.quarantineIp(ip)
    refreshAll()
  }

  const handleStartCapture = async () => {
    const res = await ndrClient.startCapture(selectedIface)
    setCaptureMsg(res.note || `Capture started on ${res.interface}`)
    refreshAll()
  }

  const handleStopCapture = async () => {
    await ndrClient.stopCapture()
    setCaptureMsg('Live capture stopped.')
    refreshAll()
  }

  const handleResetTelemetry = async () => {
    await ndrClient.resetTelemetry()
    setAlerts([])
    setFlows([])
    setPackets([])
    setAssets([])
    setTopology({ nodes: [], edges: [] })
    setMitre([])
    setPlaybooks([])
    setCaptureMsg('Cleared all telemetry. Showing only live & newly uploaded traffic.')
    refreshAll()
  }

  const handleAnalyzeFile = async (e) => {
    e.preventDefault()
    setAnalyzingFile(true)
    setFileReport(null)
    try {
      const rep = await ndrClient.analyzeFile(filePathInput, 50)
      setFileReport(rep)
      refreshAll()
    } catch (err) {
      setFileReport({ error: err.message })
    } finally {
      setAnalyzingFile(false)
    }
  }

  return (
    <div className="flex min-h-screen w-full flex-col bg-slate-950 text-slate-100">
      {/* Full-Width Top Command Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-slate-900/90 px-6 py-2.5 backdrop-blur-md">
        <div className="flex w-full flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-6">
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600/20 text-indigo-400 ring-1 ring-indigo-500/40">
                <Shield className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-base font-bold tracking-tight text-white">{orgProfile.company_name}</h1>
                <p className="text-[11px] text-slate-400">
                  {orgProfile.gateway_site || 'Gateway NDR'} • Analyst: {orgProfile.analyst_name}
                </p>
              </div>
            </div>

            {/* Navigation Tabs */}
            <nav className="flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-950/70 p-1">
              {[
                { id: 'overview', label: 'Live Traffic & SOC', icon: LayoutDashboard },
                { id: 'inspector', label: 'Wireshark & Argus', icon: Terminal },
                { id: 'crypto', label: 'PQC & Shadow AI', icon: Shield },
                { id: 'upload', label: 'Upload & Analyze', icon: UploadCloud },
                { id: 'enterprise', label: 'SaaS Tenants & Fleet', icon: Network },
                { id: 'settings', label: 'Gateway Config', icon: Settings },
              ].map((tab) => (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`inline-flex whitespace-nowrap items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition ${
                    activeTab === tab.id
                      ? 'bg-indigo-600 text-white shadow'
                      : 'text-slate-400 hover:bg-slate-800 hover:text-slate-200'
                  }`}
                >
                  <tab.icon className="h-3.5 w-3.5" />
                  {tab.label}
                </button>
              ))}
            </nav>
          </div>

          <div className="flex items-center gap-3 text-xs">
            <span className="rounded-full border border-slate-700 bg-slate-800/70 px-3 py-1 font-mono text-[11px] text-slate-300">
              NIC: {captureStatus.af_packet_interface || captureStatus.default_gateway_interface || 'auto'} (
              {captureStatus.af_packet_active ? 'CAPTURING' : 'STANDBY'})
            </span>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-medium ${
                wsStatus === 'connected'
                  ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
                  : 'border-amber-500/40 bg-amber-500/10 text-amber-300'
              }`}
            >
              <Radio className="h-3.5 w-3.5 animate-pulse" />
              Live Stream: {wsStatus}
            </span>
          </div>
        </div>
      </header>

      {/* Full-Screen Fluid Content */}
      <main className="w-full flex-1 space-y-5 p-5">
        {activeTab === 'inspector' ? (
          <PacketFlowInspector
            flows={flows}
            packets={packets}
            captureStatus={captureStatus}
            onApplyCapture={async (iface, subnet) => {
              await ndrClient.startCapture(iface, subnet)
              refreshAll()
            }}
            onSelectHost={setSelectedIp}
            onBlockIp={handleQuickBlock}
          />
        ) : activeTab === 'crypto' ? (
          <CryptoShadowPanel />
        ) : activeTab === 'upload' ? (
          <FileUploadAnalyzer onAnalyzed={refreshAll} />
        ) : activeTab === 'enterprise' ? (
          <EnterpriseTenantConsole />
        ) : activeTab === 'settings' ? (
          <SettingsAndAuthPanel onProfileUpdated={(p) => { setOrgProfile(p); refreshAll() }} />
        ) : (
          <>
            {/* Live Gateway Capture Quick Bar */}
            <section className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/70 px-4 py-2.5 text-xs">
              <div className="flex flex-wrap items-center gap-3">
                <span className="font-semibold text-white">Live Gateway Capture:</span>
                <select
                  value={selectedIface}
                  onChange={(e) => setSelectedIface(e.target.value)}
                  className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1 font-mono text-xs text-slate-200"
                >
                  <option value="auto">auto ({captureStatus.default_gateway_interface || 'default'})</option>
                  <option value="any">any (all gateway NICs)</option>
                  {(captureStatus.available_interfaces || []).map((iface) => (
                    <option key={iface} value={iface}>{iface}</option>
                  ))}
                </select>
                <button
                  onClick={handleStartCapture}
                  className="inline-flex items-center gap-1 rounded-md bg-emerald-600 px-3 py-1 font-semibold text-white hover:bg-emerald-500"
                >
                  <Play className="h-3 w-3" /> Start Capture
                </button>
                <button
                  onClick={handleStopCapture}
                  className="inline-flex items-center gap-1 rounded-md bg-slate-700 px-3 py-1 font-semibold text-white hover:bg-slate-600"
                >
                  <Square className="h-3 w-3" /> Stop
                </button>
                <button
                  onClick={handleResetTelemetry}
                  className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-950 px-3 py-1 font-semibold text-slate-300 hover:border-red-500 hover:text-red-300"
                >
                  Clear Data
                </button>
                {captureMsg && <span className="text-amber-300">{captureMsg}</span>}
              </div>
              <div className="flex items-center gap-4 font-mono text-[11px] text-slate-400">
                <span>Pkts: <strong className="text-slate-200">{captureStatus.packets_captured ?? 0}</strong></span>
                <span>NetFlow: <strong className="text-slate-200">{captureStatus.netflow_records ?? 0}</strong></span>
                <span>Ring: <strong className="text-slate-200">{captureStatus.packets_buffered ?? 0}</strong></span>
              </div>
            </section>
            {/* Full-Width KPI Strip */}
            <section className="grid grid-cols-2 gap-4 md:grid-cols-6">
              {[
                { label: 'Total Flows', value: overview.total_flows ?? flows.length, icon: Activity, color: 'text-cyan-400', border: 'border-t-cyan-500/60' },
                { label: 'Monitored Hosts', value: overview.total_hosts ?? 0, icon: Network, color: 'text-sky-400', border: 'border-t-sky-500/60' },
                { label: 'Critical / High', value: (overview.critical_hosts ?? 0) + (overview.high_risk_hosts ?? 0), icon: ShieldAlert, color: 'text-red-400', border: 'border-t-red-500/60' },
                { label: 'Active Alerts', value: overview.total_alerts ?? 0, icon: Activity, color: 'text-amber-400', border: 'border-t-amber-500/60' },
                { label: 'Quarantined', value: overview.quarantined_hosts ?? 0, icon: Shield, color: 'text-purple-400', border: 'border-t-purple-500/60' },
                { label: 'Pending SOAR', value: overview.pending_playbooks ?? 0, icon: Crosshair, color: 'text-emerald-400', border: 'border-t-emerald-500/60' },
              ].map((kpi) => (
                <div key={kpi.label} className={`rounded-xl border border-slate-800 border-t-2 ${kpi.border} bg-slate-900/70 p-4 shadow-sm`}>
                  <div className="flex items-center justify-between text-xs text-slate-400">
                    <span>{kpi.label}</span>
                    <kpi.icon className={`h-4 w-4 ${kpi.color}`} />
                  </div>
                  <p className="mt-2 font-mono text-2xl font-bold text-white">{kpi.value}</p>
                </div>
              ))}
            </section>

            {/* Topology + Host Risk Leaderboard */}
            <section className="grid grid-cols-1 gap-5 lg:grid-cols-3">
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 lg:col-span-2">
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-white">East-West Network Topology & Threat Map</h2>
                  <span className="text-xs text-slate-400">Click any node to open AI investigation</span>
                </div>
                <TopologyGraph topology={topology} onSelectHost={setSelectedIp} />
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <div className="mb-3 flex items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold text-white">Host Risk Leaderboard</h2>
                  <div className="flex items-center gap-2">
                    <span className="text-[11px] text-slate-400">{assets.length} hosts</span>
                    <button
                      onClick={() => {
                        const report = {
                          generated_at: new Date().toISOString(),
                          total_hosts: assets.length,
                          hosts: assets.map((a) => ({
                            ip: a.ip,
                            subnet: a.subnet,
                            risk_score: a.risk_score,
                            risk_level: a.risk_level,
                            alert_count: a.alert_count,
                            quarantined: a.quarantined,
                            suspicious_reasons: a.suspicious_reasons || [],
                          })),
                        }
                        const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' })
                        const url = URL.createObjectURL(blob)
                        const link = document.createElement('a')
                        link.href = url
                        link.download = `ndr-host-risk-report-${Date.now()}.json`
                        link.click()
                        URL.revokeObjectURL(url)
                      }}
                      className="rounded border border-slate-700 bg-slate-800 px-2 py-0.5 text-[10px] text-slate-200 hover:bg-slate-700"
                    >
                      Risk Report
                    </button>
                  </div>
                </div>
                <div className="max-h-80 space-y-2 overflow-y-auto pr-2">
                  {assets.map((asset) => (
                    <div
                      key={asset.ip}
                      onClick={() => setSelectedIp(asset.ip)}
                      className="flex cursor-pointer items-start justify-between rounded-lg border border-slate-800/90 bg-slate-950/70 px-3 py-2.5 transition hover:border-indigo-500/60 hover:bg-slate-900"
                    >
                      <div className="min-w-0 pr-2">
                        <div className="flex items-center gap-2">
                          <p className="font-mono text-xs font-semibold text-white">{asset.ip}</p>
                          {asset.quarantined && (
                            <span className="rounded bg-purple-500/20 px-1.5 py-0.5 text-[9px] font-semibold uppercase text-purple-300">
                              Quarantined
                            </span>
                          )}
                        </div>
                        <p className="mt-0.5 text-[11px] text-slate-400">
                          {asset.subnet} • {asset.alert_count} {asset.alert_count === 1 ? 'alert' : 'alerts'}
                        </p>
                        {(asset.suspicious_reasons || []).length > 0 && (
                          <div className="mt-1.5 space-y-1">
                            {asset.suspicious_reasons.slice(0, 2).map((sr) => (
                              <p key={sr.id} className="truncate text-[10.5px] text-amber-300" title={`${sr.why} | Cause: ${sr.what_caused}`}>
                                • {sr.title}
                              </p>
                            ))}
                          </div>
                        )}
                      </div>
                      <span
                        className={`shrink-0 rounded border px-2 py-0.5 font-mono text-xs font-semibold ${
                          SEV_BADGE[asset.risk_level] || SEV_BADGE.low
                        }`}
                      >
                        {asset.risk_score}
                      </span>
                    </div>
                  ))}
                  {!assets.length && <p className="text-xs text-slate-500">No host profiles recorded yet.</p>}
                </div>
              </div>
            </section>

            {/* Live Threat Feed + MITRE & SOAR */}
            <section className="grid grid-cols-1 gap-5 lg:grid-cols-3">
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 lg:col-span-2">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold text-white">Live Threat Feed</h2>
                  <div className="flex items-center gap-2">
                    <div className="relative">
                      <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
                      <input
                        type="text"
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        placeholder="Filter IP, class, MITRE..."
                        className="w-48 rounded-md border border-slate-700 bg-slate-950 py-1 pl-8 pr-2 text-xs text-slate-200 placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
                      />
                    </div>
                    <select
                      value={sevFilter}
                      onChange={(e) => setSevFilter(e.target.value)}
                      className="rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-slate-200 focus:border-indigo-500 focus:outline-none"
                    >
                      <option value="all">All Severities</option>
                      <option value="critical">Critical</option>
                      <option value="high">High</option>
                      <option value="medium">Medium</option>
                      <option value="low">Low</option>
                    </select>
                  </div>
                </div>

                <div className="max-h-96 overflow-y-auto pr-2">
                  <table className="w-full text-left text-xs">
                    <thead className="sticky top-0 bg-slate-900/95 text-slate-400 backdrop-blur">
                      <tr className="border-b border-slate-800">
                        <th className="py-2 pr-3">Source → Dest</th>
                        <th className="py-2 pr-3">Detection</th>
                        <th className="py-2 pr-3">MITRE</th>
                        <th className="py-2 pr-3">Risk</th>
                        <th className="py-2 pr-2 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {filteredAlerts.map((al) => {
                        const computedSev = severityFromScore(al.risk_score ?? 0)
                        const uniqueMitre = [...new Set(al.mitre_techniques || [])]
                        return (
                          <tr key={al.alert_id} className="hover:bg-slate-800/35">
                            <td className="whitespace-nowrap py-2.5 pr-3 font-mono">
                              <button onClick={() => setSelectedIp(al.src_ip)} className="font-semibold text-sky-400 hover:underline">
                                {al.src_ip}
                              </button>
                              <span className="mx-1 text-slate-500">→</span>
                              <span className="text-slate-300">
                                {al.dst_ip}:{al.dst_port}
                              </span>
                            </td>
                            <td className="py-2.5 pr-3">
                              <span className="font-medium text-slate-200">{al.threat_class}</span>
                              {al.behavioral_detections?.length > 0 && (
                                <span className="ml-1.5 inline-block rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-medium text-amber-300">
                                  {al.behavioral_detections[0].detector_name}
                                </span>
                              )}
                            </td>
                            <td className="py-2.5 pr-3">
                              <div className="flex flex-wrap gap-1">
                                {uniqueMitre.length > 0 ? (
                                  uniqueMitre.map((tid) => (
                                    <span
                                      key={tid}
                                      className="rounded bg-indigo-500/15 px-1.5 py-0.5 font-mono text-[10px] text-indigo-300"
                                    >
                                      {tid}
                                    </span>
                                  ))
                                ) : (
                                  <span className="text-slate-500">—</span>
                                )}
                              </div>
                            </td>
                            <td className="py-2.5 pr-3">
                              <span
                                className={`rounded border px-2 py-0.5 font-mono text-[11px] font-semibold ${
                                  SEV_BADGE[computedSev]
                                }`}
                              >
                                {al.risk_score}
                              </span>
                            </td>
                            <td className="whitespace-nowrap py-2.5 pr-2 text-right">
                              <div className="inline-flex items-center gap-1.5">
                                {al.pcap_available && (
                                  <a
                                    href={ndrClient.getPcapDownloadUrl(al.alert_id)}
                                    className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2 py-1 text-[11px] text-slate-200 hover:bg-slate-700"
                                    title="Download Forensic PCAP Slice"
                                  >
                                    <Download className="h-3 w-3" /> PCAP
                                  </a>
                                )}
                                <button
                                  onClick={() => handleQuickBlock(al.src_ip)}
                                  className="rounded bg-red-600/85 px-2 py-1 text-[11px] font-medium text-white hover:bg-red-500"
                                >
                                  Block
                                </button>
                              </div>
                            </td>
                          </tr>
                        )
                      })}
                      {!filteredAlerts.length && (
                        <tr>
                          <td colSpan={5} className="py-8 text-center text-slate-500">
                            No matching alerts.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="space-y-5">
                {/* MITRE ATT&CK Matrix Stats */}
                <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                  <h2 className="mb-3 text-sm font-semibold text-white">MITRE ATT&CK Detections</h2>
                  <div className="space-y-2">
                    {mitre.slice(0, 6).map((m) => (
                      <div key={m.technique} className="flex items-center justify-between gap-2 rounded-lg border border-slate-800/80 bg-slate-950/60 px-3 py-2 text-xs">
                        <div className="min-w-0">
                          <span className="font-mono font-semibold text-indigo-400">{m.technique}</span>
                          <p className="truncate text-[11px] text-slate-300" title={m.name}>{m.name}</p>
                        </div>
                        <span className="shrink-0 rounded bg-indigo-500/20 px-2 py-0.5 font-mono text-indigo-300">{m.count}</span>
                      </div>
                    ))}
                    {!mitre.length && <p className="text-xs text-slate-500">No ATT&CK techniques triggered yet.</p>}
                  </div>
                </div>

                {/* SOAR Playbooks */}
                <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                  <h2 className="mb-3 text-sm font-semibold text-white">Autonomous SOAR Playbooks</h2>
                  <div className="max-h-52 space-y-2 overflow-y-auto pr-1">
                    {playbooks.slice(0, 8).map((act) => (
                      <div key={act.action_id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 text-xs">
                        <div className="flex items-center justify-between">
                          <span className="font-mono font-semibold text-white">{act.target_ip}</span>
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                              act.status === 'executed' || act.status === 'approved'
                                ? 'bg-emerald-500/20 text-emerald-300'
                                : act.status === 'pending'
                                ? 'bg-amber-500/20 text-amber-300'
                                : 'bg-slate-800 text-slate-300'
                            }`}
                          >
                            {act.status}
                          </span>
                        </div>
                        <p className="mt-1 text-[11px] text-slate-400">{act.reason}</p>
                        {act.status === 'pending' && (
                          <div className="mt-2 flex gap-2">
                            <button
                              onClick={() => handleApprove(act.action_id, true)}
                              className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2 py-1 text-[11px] text-white hover:bg-emerald-500"
                            >
                              <CheckCircle className="h-3 w-3" /> Approve Block
                            </button>
                            <button
                              onClick={() => handleApprove(act.action_id, false)}
                              className="inline-flex items-center gap-1 rounded bg-slate-700 px-2 py-1 text-[11px] text-slate-200 hover:bg-slate-600"
                            >
                              <XCircle className="h-3 w-3" /> Dismiss
                            </button>
                          </div>
                        )}
                      </div>
                    ))}
                    {!playbooks.length && <p className="text-xs text-slate-500">No SOAR actions triggered yet.</p>}
                  </div>
                </div>
              </div>
            </section>
          </>
        )}
      </main>

      <AssetInvestigationDrawer
        ip={selectedIp}
        onClose={() => setSelectedIp(null)}
        onQuarantined={refreshAll}
      />
    </div>
  )
}
