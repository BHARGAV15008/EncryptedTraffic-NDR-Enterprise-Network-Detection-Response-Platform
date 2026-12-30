import React, { useMemo, useState } from 'react'
import { Search, Download, ShieldAlert, Terminal, Layers, X, Play, FileJson, ChevronRight, ChevronDown } from 'lucide-react'
import { ndrClient } from '../api/ndrClient'

function ipToBytes(ip) {
  const parts = String(ip || '0.0.0.0').split('.').map((n) => Math.max(0, Math.min(255, parseInt(n, 10) || 0)))
  while (parts.length < 4) parts.push(0)
  return parts.slice(0, 4)
}

function buildFallbackHex(flow) {
  const src = ipToBytes(flow?.src_ip)
  const dst = ipToBytes(flow?.dst_ip)
  const sp = Number(flow?.src_port || 0) & 0xffff
  const dp = Number(flow?.dst_port || 0) & 0xffff
  const proto = String(flow?.protocol || 'TCP').toUpperCase() === 'UDP' ? 17 : 6
  const bytes = [
    0x66, 0x77, 0x88, 0x99, 0xaa, 0xbb, // Dst MAC
    0x00, 0x11, 0x22, 0x33, 0x44, 0x55, // Src MAC
    0x08, 0x00, // EtherType IPv4
    0x45, 0x00, 0x00, 0x3c, 0x1a, 0x2b, 0x40, 0x00, 0x40, proto, 0x00, 0x00,
    ...src,
    ...dst,
    (sp >> 8) & 0xff, sp & 0xff,
    (dp >> 8) & 0xff, dp & 0xff,
    0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01, 0x50, 0x18, 0x01, 0xf6, 0x00, 0x00, 0x00, 0x00,
    0x16, 0x03, 0x01, 0x00, 0x48, 0x01, 0x00, 0x00, 0x44, 0x03, 0x03, 0x4e, 0x44, 0x52, 0x21, 0x00,
  ]
  return bytes.map((b) => b.toString(16).padStart(2, '0')).join('')
}

function parseHexBytes(hexStr) {
  const clean = String(hexStr || '').replace(/[^0-9a-fA-F]/g, '')
  const bytes = []
  for (let i = 0; i + 1 < clean.length; i += 2) {
    bytes.push(parseInt(clean.slice(i, i + 2), 16))
  }
  return bytes
}

function formatMac(bytes, start) {
  if (bytes.length < start + 6) return '00:00:00:00:00:00'
  return bytes
    .slice(start, start + 6)
    .map((b) => b.toString(16).padStart(2, '0'))
    .join(':')
}

function formatIpv6(bytes, start) {
  if (bytes.length < start + 16) return '::'
  const groups = []
  for (let i = 0; i < 16; i += 2) {
    groups.push(((bytes[start + i] << 8) | bytes[start + i + 1]).toString(16))
  }
  return groups.join(':')
}

function formatHexDumpLines(bytes) {
  const rows = []
  for (let offset = 0; offset < bytes.length; offset += 16) {
    const chunk = bytes.slice(offset, offset + 16).map((b, i) => ({
      idx: offset + i,
      hex: b.toString(16).padStart(2, '0'),
      char: b >= 32 && b <= 126 ? String.fromCharCode(b) : '.',
    }))
    rows.push({
      offset: offset.toString(16).padStart(4, '0'),
      chunk,
    })
  }
  return rows
}

const CAT_BADGE = {
  'Encrypted TLS/HTTPS': 'bg-sky-500/15 text-sky-300 border-sky-500/30',
  'VPN Tunnel': 'bg-purple-500/15 text-purple-300 border-purple-500/30',
  'Tor/Darknet': 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  DNS: 'bg-teal-500/15 text-teal-300 border-teal-500/30',
  'SSH/Remote Admin': 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  'Cleartext/Legacy': 'bg-slate-700/50 text-slate-300 border-slate-600',
}

export default function PacketFlowInspector({
  flows = [],
  packets = [],
  captureStatus = {},
  onApplyCapture,
  onSelectHost,
  onBlockIp,
}) {
  const [subMode, setSubMode] = useState('flows') // 'flows' (Argus) | 'packets' (Wireshark)
  const [filter, setFilter] = useState('')
  const [protoFilter, setProtoFilter] = useState('ALL')
  const [onlySuspicious, setOnlySuspicious] = useState(false)
  const [iface, setIface] = useState(captureStatus.af_packet_interface || 'auto')
  const [subnetCidr, setSubnetCidr] = useState('')
  const [selectedFlow, setSelectedFlow] = useState(null)
  const [activeLayer, setActiveLayer] = useState(null)
  const [activeRange, setActiveRange] = useState(null)
  const [expandedLayers, setExpandedLayers] = useState({
    frame: false,
    eth: false,
    ip: false,
    transport: false,
    ndr: false,
  })

  const selectAndToggleLayer = (key, range) => {
    setActiveLayer(key)
    setActiveRange(range)
    setExpandedLayers((prev) => ({ ...prev, [key]: !prev[key] }))
  }

  const selectField = (key, range) => {
    setActiveLayer(key)
    setActiveRange(range)
  }

  const filteredFlows = useMemo(() => {
    return flows.filter((f) => {
      if (protoFilter !== 'ALL' && (f.protocol || '').toUpperCase() !== protoFilter) return false
      if (onlySuspicious && (f.risk_score ?? 0) < 40 && f.threat_class === 'Normal') return false
      if (subnetCidr.trim()) {
        const prefix = subnetCidr.split('/')[0].split('.').slice(0, 3).join('.')
        if (!(`${f.src_ip} ${f.dst_ip}`).includes(prefix)) return false
      }
      if (filter.trim()) {
        const q = filter.toLowerCase()
        const hay = `${f.src_ip} ${f.dst_ip} ${f.protocol} ${f.traffic_category} ${f.threat_class} ${f.ja4 || ''} ${f.sni || ''}`.toLowerCase()
        if (!hay.includes(q)) return false
      }
      return true
    })
  }, [flows, filter, protoFilter, onlySuspicious, subnetCidr])

  const filteredPackets = useMemo(() => {
    return packets.filter((p) => {
      if (protoFilter !== 'ALL' && (p.protocol || '').toUpperCase() !== protoFilter) return false
      if (subnetCidr.trim()) {
        const prefix = subnetCidr.split('/')[0].split('.').slice(0, 3).join('.')
        if (!(`${p.src_ip} ${p.dst_ip}`).includes(prefix)) return false
      }
      if (filter.trim()) {
        const q = filter.toLowerCase()
        if (!`${p.src_ip} ${p.dst_ip} ${p.protocol} ${p.info || ''}`.toLowerCase().includes(q)) return false
      }
      return true
    })
  }, [packets, filter, protoFilter, subnetCidr])

  const handlePacketClick = (pkt) => {
    setActiveLayer(null)
    setActiveRange(null)
    if (pkt.flow_ref) {
      setSelectedFlow({
        ...pkt.flow_ref,
        src_ip: pkt.src_ip,
        dst_ip: pkt.dst_ip,
        src_port: pkt.src_port,
        dst_port: pkt.dst_port,
        protocol: pkt.protocol,
        timestamp: pkt.timestamp,
        raw_hex: pkt.raw_hex || pkt.flow_ref.raw_hex,
      })
    } else {
      setSelectedFlow({
        flow_id: `pkt-${pkt.timestamp}`,
        src_ip: pkt.src_ip,
        src_port: pkt.src_port,
        dst_ip: pkt.dst_ip,
        dst_port: pkt.dst_port,
        protocol: pkt.protocol,
        bytes_out: pkt.length,
        bytes_in: 0,
        packet_count: 1,
        traffic_category: pkt.traffic_category || 'Live Packet',
        threat_class: 'Normal',
        risk_score: 0,
        suspicious_score: 0,
        ja4: pkt.ja4,
        sni: pkt.sni,
        source_format: 'af_packet',
        timestamp: pkt.timestamp,
        raw_hex: pkt.raw_hex,
      })
    }
  }

  const exportFlowJson = (flow) => {
    const blob = new Blob([JSON.stringify(flow, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `flow-${flow.src_ip}-${flow.dst_ip}.json`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="flex h-[calc(100vh-105px)] flex-col gap-3">
      {/* Toolbar: Mode + Interface/Network Selector + Filters */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-900/80 px-4 py-2.5 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => setSubMode('flows')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-semibold transition ${
              subMode === 'flows' ? 'bg-indigo-600 text-white' : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
            }`}
          >
            <Layers className="h-3.5 w-3.5" /> Argus Flows ({filteredFlows.length})
          </button>
          <button
            onClick={() => setSubMode('packets')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-semibold transition ${
              subMode === 'packets' ? 'bg-indigo-600 text-white' : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
            }`}
          >
            <Terminal className="h-3.5 w-3.5" /> Wireshark Packets ({filteredPackets.length})
          </button>

          {/* Interface & Network CIDR Selector */}
          <div className="ml-2 flex items-center gap-1.5 border-l border-slate-700 pl-3">
            <select
              value={iface}
              onChange={(e) => setIface(e.target.value)}
              className="rounded-md border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-[11px] text-slate-200"
              title="Select Network Interface"
            >
              <option value="auto">auto ({captureStatus.default_gateway_interface || 'default'})</option>
              <option value="any">any (all NICs)</option>
              {(captureStatus.available_interfaces || []).map((i) => (
                <option key={i} value={i}>{i}</option>
              ))}
            </select>
            <input
              type="text"
              value={subnetCidr}
              onChange={(e) => setSubnetCidr(e.target.value)}
              placeholder="Network CIDR (e.g. 10.180.196.0/24)"
              className="w-44 rounded-md border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-[11px] text-slate-200 placeholder-slate-500"
            />
            <button
              onClick={() => onApplyCapture?.(iface, subnetCidr)}
              className="inline-flex items-center gap-1 rounded-md bg-emerald-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-emerald-500"
              title="Apply interface & network filter to live capture"
            >
              <Play className="h-3 w-3" /> Capture
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={protoFilter}
            onChange={(e) => setProtoFilter(e.target.value)}
            className="rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] text-slate-200"
          >
            <option value="ALL">All Protocols</option>
            <option value="TCP">TCP</option>
            <option value="UDP">UDP</option>
            <option value="ICMP">ICMP</option>
          </select>
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1 text-[11px] text-slate-300">
            <input
              type="checkbox"
              checked={onlySuspicious}
              onChange={(e) => setOnlySuspicious(e.target.checked)}
              className="h-3.5 w-3.5 rounded border-slate-600 bg-slate-900 text-red-500"
            />
            Suspicious Only
          </label>
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1.5 h-3.5 w-3.5 text-slate-500" />
            <input
              type="text"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder="Filter IP, TLS, JA4, SNI..."
              className="w-44 rounded-md border border-slate-700 bg-slate-950 py-1 pl-8 pr-2 font-mono text-[11px] text-slate-200 placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>
      </div>

      {/* Main Split View: Top Table + Bottom Full Dissector */}
      <div className="flex min-h-0 flex-1 flex-col gap-3">
        <div className="min-h-0 flex-1 overflow-auto rounded-xl border border-slate-800 bg-slate-950/90">
          {subMode === 'flows' ? (
            <table className="w-full text-left font-mono text-xs">
              <thead className="sticky top-0 z-10 border-b border-slate-800 bg-slate-900 text-[11px] text-slate-400">
                <tr>
                  <th className="px-3 py-2">Time</th>
                  <th className="px-3 py-2">Source</th>
                  <th className="px-3 py-2">Destination</th>
                  <th className="px-3 py-2">Proto</th>
                  <th className="px-3 py-2">Category</th>
                  <th className="px-3 py-2">Bytes (Out/In)</th>
                  <th className="px-3 py-2">JA4 / SNI</th>
                  <th className="px-3 py-2">IDS Verdict</th>
                  <th className="px-3 py-2 text-right">Susp. Score</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {filteredFlows.map((f, idx) => {
                  const isSelected = selectedFlow?.flow_id === f.flow_id && selectedFlow?.timestamp === f.timestamp
                  const score = f.suspicious_score ?? f.risk_score ?? 0
                  const isAlert = score >= 40 || f.threat_class !== 'Normal'
                  return (
                    <tr
                      key={`${f.flow_id}-${idx}`}
                      onClick={() => {
                        setActiveLayer(null)
                        setActiveRange(null)
                        setSelectedFlow(f)
                      }}
                      className={`cursor-pointer transition ${
                        isSelected
                          ? 'bg-indigo-950/70'
                          : isAlert
                          ? 'bg-red-950/20 hover:bg-red-950/35'
                          : 'hover:bg-slate-900/70'
                      }`}
                    >
                      <td className="whitespace-nowrap px-3 py-2 text-slate-400">
                        {new Date(f.timestamp * 1000).toLocaleTimeString()}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2 text-sky-400">
                        <button
                          onClick={(e) => {
                            e.stopPropagation()
                            onSelectHost?.(f.src_ip)
                          }}
                          className="hover:underline"
                        >
                          {f.src_ip}:{f.src_port}
                        </button>
                      </td>
                      <td className="whitespace-nowrap px-3 py-2 text-slate-200">
                        {f.dst_ip}:{f.dst_port}
                      </td>
                      <td className="px-3 py-2 text-slate-300">{f.protocol}</td>
                      <td className="px-3 py-2">
                        <span
                          className={`inline-block rounded border px-1.5 py-0.5 font-sans text-[10px] font-medium ${
                            CAT_BADGE[f.traffic_category] || 'bg-slate-800 text-slate-300 border-slate-700'
                          }`}
                        >
                          {f.traffic_category || 'Flow'}
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-3 py-2 text-slate-300">
                        {f.bytes_out ?? 0} / {f.bytes_in ?? 0}
                      </td>
                      <td className="max-w-[200px] truncate px-3 py-2 text-cyan-300">
                        {f.sni || f.ja4 || '—'}
                      </td>
                      <td className="px-3 py-2 font-sans">
                        <span className={f.threat_class !== 'Normal' ? 'font-semibold text-amber-300' : 'text-emerald-400'}>
                          {f.threat_class}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-right">
                        <span
                          className={`rounded px-1.5 py-0.5 font-semibold ${
                            score >= 90
                              ? 'bg-red-500/20 text-red-300'
                              : score >= 75
                              ? 'bg-orange-500/20 text-orange-300'
                              : score >= 40
                              ? 'bg-amber-500/20 text-amber-300'
                              : 'bg-emerald-500/15 text-emerald-300'
                          }`}
                        >
                          {score}
                        </span>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          ) : (
            <table className="w-full text-left font-mono text-xs">
              <thead className="sticky top-0 z-10 border-b border-slate-800 bg-slate-900 text-[11px] text-slate-400">
                <tr>
                  <th className="px-3 py-2">No.</th>
                  <th className="px-3 py-2">Time</th>
                  <th className="px-3 py-2">Source</th>
                  <th className="px-3 py-2">Destination</th>
                  <th className="px-3 py-2">Protocol</th>
                  <th className="px-3 py-2">Length</th>
                  <th className="px-3 py-2">Info / Dissection (Click any packet for full details)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {filteredPackets.map((p, idx) => (
                  <tr
                    key={idx}
                    onClick={() => handlePacketClick(p)}
                    className="cursor-pointer hover:bg-indigo-950/40"
                  >
                    <td className="px-3 py-1.5 text-slate-500">{idx + 1}</td>
                    <td className="whitespace-nowrap px-3 py-1.5 text-slate-400">
                      {new Date(p.timestamp * 1000).toLocaleTimeString()}
                    </td>
                    <td className="whitespace-nowrap px-3 py-1.5 text-sky-400">
                      {p.src_ip}:{p.src_port}
                    </td>
                    <td className="whitespace-nowrap px-3 py-1.5 text-slate-200">
                      {p.dst_ip}:{p.dst_port}
                    </td>
                    <td className="px-3 py-1.5 text-emerald-300">{p.protocol}</td>
                    <td className="px-3 py-1.5 text-slate-300">{p.length}</td>
                    <td className="px-3 py-1.5 text-slate-300">{p.info}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        {/* Bottom Wireshark-Style 2-Pane Protocol Tree & Hex/ASCII Dissector */}
        {selectedFlow && (() => {
          const hexStr = selectedFlow.raw_hex || buildFallbackHex(selectedFlow)
          const rawBytes = parseHexBytes(hexStr)
          const hexRows = formatHexDumpLines(rawBytes)
          const dstMac = formatMac(rawBytes, 0)
          const srcMac = formatMac(rawBytes, 6)
          const ethType = rawBytes.length >= 14 ? (rawBytes[12] << 8) | rawBytes[13] : 0x0800
          const isIpv6 = ethType === 0x86dd
          const ipStart = 14
          const ihl = !isIpv6 && rawBytes.length > 14 ? Math.max(20, (rawBytes[14] & 0x0f) * 4) : 40
          const ipEnd = Math.min(rawBytes.length, ipStart + ihl)
          const ttl = isIpv6
            ? rawBytes.length > 21 ? rawBytes[21] : 64
            : rawBytes.length > 22 ? rawBytes[22] : 64
          const ipProtoNum = isIpv6
            ? rawBytes.length > 20 ? rawBytes[20] : 6
            : rawBytes.length > 23 ? rawBytes[23] : (String(selectedFlow.protocol).toUpperCase() === 'UDP' ? 17 : 6)
          const decodedSrcIp = isIpv6
            ? rawBytes.length >= 38 ? formatIpv6(rawBytes, 22) : selectedFlow.src_ip
            : rawBytes.length >= 30
            ? `${rawBytes[26]}.${rawBytes[27]}.${rawBytes[28]}.${rawBytes[29]}`
            : selectedFlow.src_ip
          const decodedDstIp = isIpv6
            ? rawBytes.length >= 54 ? formatIpv6(rawBytes, 38) : selectedFlow.dst_ip
            : rawBytes.length >= 34
            ? `${rawBytes[30]}.${rawBytes[31]}.${rawBytes[32]}.${rawBytes[33]}`
            : selectedFlow.dst_ip
          const isUdp = ipProtoNum === 17
          const l4Name = isUdp ? 'User Datagram Protocol' : 'Transmission Control Protocol'
          const l4ProtoLabel = isUdp ? 'UDP' : ipProtoNum === 6 ? 'TCP' : String(selectedFlow.protocol || 'TCP')
          const l4Start = ipEnd
          const tcpHdrLen = !isUdp && rawBytes.length > l4Start + 12 ? Math.max(20, ((rawBytes[l4Start + 12] >> 4) & 0x0f) * 4) : 20
          const l4Len = isUdp ? 8 : tcpHdrLen
          const l4End = Math.min(rawBytes.length, l4Start + l4Len)
          const decodedSrcPort = rawBytes.length >= l4Start + 2 ? (rawBytes[l4Start] << 8) | rawBytes[l4Start + 1] : selectedFlow.src_port
          const decodedDstPort = rawBytes.length >= l4Start + 4 ? (rawBytes[l4Start + 2] << 8) | rawBytes[l4Start + 3] : selectedFlow.dst_port
          const payloadLen = Math.max(0, rawBytes.length - l4End)
          const frameBytes = rawBytes.length
          const ifaceLabel = (
            selectedFlow.source_format ||
            captureStatus.af_packet_interface ||
            'wlp3s0'
          ).replace(/^live:/, '')
          const [hlStart, hlEnd] = activeRange || [-1, -1]

          return (
            <div className="flex h-64 shrink-0 flex-col overflow-hidden rounded-lg border border-slate-700/80 bg-[#1e1f22] font-mono text-xs shadow-2xl">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-[#25262b] px-3 py-1">
                <div className="flex items-center gap-2 font-sans">
                  <span className="text-xs font-semibold text-slate-200">
                    {decodedSrcIp}:{decodedSrcPort} → {decodedDstIp}:{decodedDstPort}
                  </span>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-sky-300">
                    {l4ProtoLabel} • {selectedFlow.traffic_category}
                  </span>
                </div>
                <div className="flex items-center gap-1.5 font-sans">
                  <button
                    onClick={() => exportFlowJson(selectedFlow)}
                    className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2 py-0.5 text-[11px] text-slate-200 hover:bg-slate-700"
                  >
                    <FileJson className="h-3 w-3" /> Export JSON
                  </button>
                  {selectedFlow.pcap_available && (
                    <a
                      href={ndrClient.getPcapDownloadUrl(selectedFlow.alert_id)}
                      className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-200 hover:bg-slate-700"
                    >
                      <Download className="h-3 w-3" /> PCAP
                    </a>
                  )}
                  <button
                    onClick={() => onBlockIp?.(decodedSrcIp)}
                    className="inline-flex items-center gap-1 rounded bg-red-600 px-2 py-0.5 text-[11px] text-white hover:bg-red-500"
                  >
                    <ShieldAlert className="h-3 w-3" /> Quarantine {decodedSrcIp}
                  </button>
                  <button
                    onClick={() => setSelectedFlow(null)}
                    className="rounded p-0.5 text-slate-400 hover:bg-slate-800 hover:text-white"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              <div className="grid min-h-0 flex-1 grid-cols-1 divide-y divide-[#2c2e33] lg:grid-cols-2 lg:divide-x lg:divide-y-0">
                {/* Left Pane: Wireshark Protocol Layer Tree */}
                <div className="overflow-auto bg-[#1e1f22] py-0.5 text-[12px] leading-5 text-[#dcdfe4]">
                  {/* Layer 1: Frame */}
                  <div>
                    <button
                      type="button"
                      onClick={() => selectAndToggleLayer('frame', [0, frameBytes])}
                      className={`flex w-full items-center gap-1.5 whitespace-nowrap px-2 py-0.5 text-left ${
                        activeLayer === 'frame' ? 'bg-[#32353d]' : 'hover:bg-[#2a2d34]'
                      }`}
                    >
                      {expandedLayers.frame ? (
                        <ChevronDown className="h-3 w-3 shrink-0 text-slate-400" />
                      ) : (
                        <ChevronRight className="h-3 w-3 shrink-0 text-slate-400" />
                      )}
                      <span>
                        Frame 1: Packet, {frameBytes} bytes on wire ({frameBytes * 8} bits), {frameBytes} bytes captured ({frameBytes * 8} bits) on interface {ifaceLabel}, id 0
                      </span>
                    </button>
                    {expandedLayers.frame && (
                      <div className="ml-5 space-y-0.5 border-l border-slate-700 pl-3 py-0.5 text-[11px] text-slate-300">
                        <div>Interface: {ifaceLabel}</div>
                        <div>Arrival Time: {new Date((selectedFlow.timestamp || 0) * 1000).toISOString()}</div>
                        <div>Frame Length: {frameBytes} bytes ({frameBytes * 8} bits)</div>
                        <div>Flow ID: {selectedFlow.flow_id}</div>
                      </div>
                    )}
                  </div>

                  {/* Layer 2: Ethernet II */}
                  <div>
                    <button
                      type="button"
                      onClick={() => selectAndToggleLayer('eth', [0, 14])}
                      className={`flex w-full items-center gap-1.5 whitespace-nowrap px-2 py-0.5 text-left ${
                        activeLayer === 'eth' ? 'bg-[#32353d]' : 'hover:bg-[#2a2d34]'
                      }`}
                    >
                      {expandedLayers.eth ? (
                        <ChevronDown className="h-3 w-3 shrink-0 text-slate-400" />
                      ) : (
                        <ChevronRight className="h-3 w-3 shrink-0 text-slate-400" />
                      )}
                      <span>
                        Ethernet II, Src: {srcMac} ({srcMac}), Dst: {dstMac} ({dstMac})
                      </span>
                    </button>
                    {expandedLayers.eth && (
                      <div className="ml-5 space-y-0.5 border-l border-slate-700 pl-3 py-0.5 text-[11px] text-slate-300">
                        <div
                          onClick={() => selectField('eth.dst', [0, 6])}
                          className={`cursor-pointer px-1 ${activeLayer === 'eth.dst' ? 'bg-[#32353d] text-white' : 'hover:bg-[#2a2d34]'}`}
                        >
                          Destination: {dstMac}
                        </div>
                        <div
                          onClick={() => selectField('eth.src', [6, 12])}
                          className={`cursor-pointer px-1 ${activeLayer === 'eth.src' ? 'bg-[#32353d] text-white' : 'hover:bg-[#2a2d34]'}`}
                        >
                          Source: {srcMac}
                        </div>
                        <div
                          onClick={() => selectField('eth.type', [12, 14])}
                          className={`cursor-pointer px-1 ${activeLayer === 'eth.type' ? 'bg-[#32353d] text-white' : 'hover:bg-[#2a2d34]'}`}
                        >
                          Type: {isIpv6 ? 'IPv6 (0x86dd)' : 'IPv4 (0x0800)'}
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Layer 3: IPv4 / IPv6 */}
                  <div>
                    <button
                      type="button"
                      onClick={() => selectAndToggleLayer('ip', [ipStart, ipEnd])}
                      className={`flex w-full items-center gap-1.5 whitespace-nowrap px-2 py-0.5 text-left ${
                        activeLayer === 'ip' ? 'bg-[#32353d]' : 'hover:bg-[#2a2d34]'
                      }`}
                    >
                      {expandedLayers.ip ? (
                        <ChevronDown className="h-3 w-3 shrink-0 text-slate-400" />
                      ) : (
                        <ChevronRight className="h-3 w-3 shrink-0 text-slate-400" />
                      )}
                      <span>
                        Internet Protocol Version {isIpv6 ? '6' : '4'}, Src: {decodedSrcIp}, Dst: {decodedDstIp}
                      </span>
                    </button>
                    {expandedLayers.ip && (
                      <div className="ml-5 space-y-0.5 border-l border-slate-700 pl-3 py-0.5 text-[11px] text-slate-300">
                        <div
                          onClick={() => selectField('ip.ver', [ipStart, ipStart + 1])}
                          className={`cursor-pointer px-1 ${activeLayer === 'ip.ver' ? 'bg-[#32353d] text-white' : 'hover:bg-[#2a2d34]'}`}
                        >
                          Version: {isIpv6 ? 6 : 4}, Header Length: {ihl} bytes ({ihl / 4})
                        </div>
                        <div
                          onClick={() => selectField('ip.ttl', isIpv6 ? [21, 22] : [22, 23])}
                          className={`cursor-pointer px-1 ${activeLayer === 'ip.ttl' ? 'bg-[#32353d] text-white' : 'hover:bg-[#2a2d34]'}`}
                        >
                          {isIpv6 ? 'Hop Limit' : 'Time to Live'}: {ttl}
                        </div>
                        <div
                          onClick={() => selectField('ip.proto', isIpv6 ? [20, 21] : [23, 24])}
                          className={`cursor-pointer px-1 ${activeLayer === 'ip.proto' ? 'bg-[#32353d] text-white' : 'hover:bg-[#2a2d34]'}`}
                        >
                          Protocol: {l4ProtoLabel} ({ipProtoNum})
                        </div>
                        <div
                          onClick={() => selectField('ip.src', isIpv6 ? [22, 38] : [26, 30])}
                          className={`cursor-pointer px-1 ${activeLayer === 'ip.src' ? 'bg-[#32353d] text-white' : 'hover:bg-[#2a2d34]'}`}
                        >
                          Source Address: {decodedSrcIp}
                        </div>
                        <div
                          onClick={() => selectField('ip.dst', isIpv6 ? [38, 54] : [30, 34])}
                          className={`cursor-pointer px-1 ${activeLayer === 'ip.dst' ? 'bg-[#32353d] text-white' : 'hover:bg-[#2a2d34]'}`}
                        >
                          Destination Address: {decodedDstIp}
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Layer 4: TCP / UDP */}
                  <div>
                    <button
                      type="button"
                      onClick={() => selectAndToggleLayer('transport', [l4Start, l4End])}
                      className={`flex w-full items-center gap-1.5 whitespace-nowrap px-2 py-0.5 text-left ${
                        activeLayer === 'transport' ? 'bg-[#32353d]' : 'hover:bg-[#2a2d34]'
                      }`}
                    >
                      {expandedLayers.transport ? (
                        <ChevronDown className="h-3 w-3 shrink-0 text-slate-400" />
                      ) : (
                        <ChevronRight className="h-3 w-3 shrink-0 text-slate-400" />
                      )}
                      <span>
                        {l4Name}, Src Port: {decodedSrcPort}, Dst Port: {decodedDstPort}, Len: {payloadLen}
                      </span>
                    </button>
                    {expandedLayers.transport && (
                      <div className="ml-5 space-y-0.5 border-l border-slate-700 pl-3 py-0.5 text-[11px] text-slate-300">
                        <div
                          onClick={() => selectField('l4.sport', [l4Start, l4Start + 2])}
                          className={`cursor-pointer px-1 ${activeLayer === 'l4.sport' ? 'bg-[#32353d] text-white' : 'hover:bg-[#2a2d34]'}`}
                        >
                          Source Port: {decodedSrcPort}
                        </div>
                        <div
                          onClick={() => selectField('l4.dport', [l4Start + 2, l4Start + 4])}
                          className={`cursor-pointer px-1 ${activeLayer === 'l4.dport' ? 'bg-[#32353d] text-white' : 'hover:bg-[#2a2d34]'}`}
                        >
                          Destination Port: {decodedDstPort}
                        </div>
                        <div
                          onClick={() => selectField('l4.payload', [l4End, frameBytes])}
                          className={`cursor-pointer px-1 ${activeLayer === 'l4.payload' ? 'bg-[#32353d] text-white' : 'hover:bg-[#2a2d34]'}`}
                        >
                          Payload Length: {payloadLen} bytes (Flow Out/In: {selectedFlow.bytes_out ?? 0} / {selectedFlow.bytes_in ?? 0})
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Layer 5: TLS & NDR Deep Inspection */}
                  <div>
                    <button
                      type="button"
                      onClick={() => selectAndToggleLayer('ndr', [l4End, frameBytes])}
                      className={`flex w-full items-center gap-1.5 whitespace-nowrap px-2 py-0.5 text-left ${
                        activeLayer === 'ndr' ? 'bg-[#32353d]' : 'hover:bg-[#2a2d34]'
                      }`}
                    >
                      {expandedLayers.ndr ? (
                        <ChevronDown className="h-3 w-3 shrink-0 text-slate-400" />
                      ) : (
                        <ChevronRight className="h-3 w-3 shrink-0 text-slate-400" />
                      )}
                      <span>
                        Transport Layer Security, {selectedFlow.traffic_category || 'Encrypted'} | {selectedFlow.threat_class || 'Normal'} (Risk {selectedFlow.suspicious_score ?? selectedFlow.risk_score ?? 0}/100)
                      </span>
                    </button>
                    {expandedLayers.ndr && (
                      <div className="ml-5 space-y-0.5 border-l border-slate-700 pl-3 py-0.5 text-[11px] text-slate-300">
                        <div>SNI: {selectedFlow.sni || '—'}</div>
                        <div>TLS Version: {selectedFlow.tls_version || '—'}</div>
                        <div>JA3: {selectedFlow.ja3 || '—'}</div>
                        <div>JA4: {selectedFlow.ja4 || '—'}</div>
                        <div>Verdict: {selectedFlow.threat_class} | Host Risk: {selectedFlow.host_risk_score ?? 0}/100</div>
                        <div>MITRE ATT&CK: {(selectedFlow.mitre_techniques || []).join(', ') || '—'}</div>
                        {(selectedFlow.anomaly_reasons || []).map((r, i) => (
                          <div key={i} className="text-amber-300">• {r}</div>
                        ))}
                        {Object.entries(selectedFlow.shap_features || {}).slice(0, 4).map(([k, v]) => (
                          <div key={k}>SHAP {k}: {v}</div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>

                {/* Right Pane: Wireshark Hex + ASCII Byte Dump with Synchronized Layer Highlight */}
                <div className="overflow-auto bg-[#1e1f22] px-3 py-1 font-mono text-[11.5px] leading-5">
                  {hexRows.map((row) => {
                    const leftBytes = row.chunk.slice(0, 8)
                    const rightBytes = row.chunk.slice(8, 16)
                    const padLeft = Math.max(0, 8 - leftBytes.length)
                    const padRight = Math.max(0, 8 - rightBytes.length)
                    return (
                      <div key={row.offset} className="whitespace-pre">
                        <span className="text-[#767c87]">{row.offset}  </span>
                        {leftBytes.map((b) => {
                          const hl = b.idx >= hlStart && b.idx < hlEnd
                          return (
                            <span
                              key={b.idx}
                              className={hl ? 'bg-[#2d4f7c] text-white' : 'text-[#dcdfe4]'}
                            >
                              {b.hex}{' '}
                            </span>
                          )
                        })}
                        {'   '.repeat(padLeft)}
                        <span> </span>
                        {rightBytes.map((b) => {
                          const hl = b.idx >= hlStart && b.idx < hlEnd
                          return (
                            <span
                              key={b.idx}
                              className={hl ? 'bg-[#2d4f7c] text-white' : 'text-[#dcdfe4]'}
                            >
                              {b.hex}{' '}
                            </span>
                          )
                        })}
                        {'   '.repeat(padRight)}
                        <span className="ml-2">
                          {row.chunk.map((b) => {
                            const hl = b.idx >= hlStart && b.idx < hlEnd
                            return (
                              <span
                                key={b.idx}
                                className={hl ? 'bg-[#2d4f7c] text-white' : 'text-[#b8bec8]'}
                              >
                                {b.char}
                              </span>
                            )
                          })}
                        </span>
                      </div>
                    )
                  })}
                </div>
              </div>
            </div>
          )
        })()}
      </div>
    </div>
  )
}
