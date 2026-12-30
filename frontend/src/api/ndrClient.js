const API_BASE = ''

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || `HTTP ${res.status}`)
  }
  return res.json()
}

export const ndrClient = {
  getOverview: () => request('/api/v1/soc/overview'),
  getAlerts: (limit = 100) => request(`/api/v1/soc/alerts?limit=${limit}`),
  getFlows: (limit = 1000) => request(`/api/v1/soc/flows?limit=${limit}`),
  getPackets: (limit = 1000) => request(`/api/v1/soc/packets?limit=${limit}`),
  getAssets: (limit = 30) => request(`/api/v1/soc/assets?limit=${limit}`),
  getAssetTimeline: (ip) => request(`/api/v1/soc/assets/${encodeURIComponent(ip)}/timeline`),
  getNarrative: (ip) => request(`/api/v1/soc/narratives/${encodeURIComponent(ip)}`),
  getTopology: () => request('/api/v1/soc/topology'),
  getMitreStats: () => request('/api/v1/soc/mitre'),
  getPlaybooks: () => request('/api/v1/soc/playbooks'),
  getCaptureStatus: () => request('/api/v1/soc/capture/status'),
  startCapture: (iface = 'auto', subnetFilter = '') =>
    request('/api/v1/soc/capture/start', {
      method: 'POST',
      body: JSON.stringify({ interface: iface, subnet_filter: subnetFilter || null }),
    }),
  stopCapture: () => request('/api/v1/soc/capture/stop', { method: 'POST' }),
  resetTelemetry: () => request('/api/v1/soc/reset', { method: 'POST' }),
  analyzeFile: (filePath, maxRecords = 100) =>
    request('/api/v1/soc/analyze-file', {
      method: 'POST',
      body: JSON.stringify({ file_path: filePath, max_records: maxRecords, ingest_to_soc: true }),
    }),
  async uploadAnalyzeFile(file, maxRecords = 150) {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('max_records', String(maxRecords))
    formData.append('ingest_to_soc', 'true')
    const res = await fetch('/api/v1/soc/upload-analyze', {
      method: 'POST',
      body: formData,
    })
    if (!res.ok) {
      throw new Error((await res.text()) || `HTTP ${res.status}`)
    }
    return res.json()
  },
  login: (payload) =>
    request('/api/v1/soc/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getSettings: () => request('/api/v1/soc/settings'),
  saveSettings: (payload) =>
    request('/api/v1/soc/settings', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  approvePlaybook: (actionId, approve = true) =>
    request(`/api/v1/soc/playbooks/${actionId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ approve, analyst: 'soc-lead' }),
    }),
  quarantineIp: (ip, reason = 'One-click SOC quarantine') =>
    request('/api/v1/soc/quarantine', {
      method: 'POST',
      body: JSON.stringify({ ip, reason, analyst: 'soc-lead' }),
    }),
  getPcapDownloadUrl: (alertId) => `${API_BASE}/api/v1/soc/pcap/${encodeURIComponent(alertId)}`,

  connectAlertsWs(onMessage, onStatus) {
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsUrl = `${proto}//${window.location.host}/ws/alerts`
    let ws
    let closed = false

    const connect = () => {
      ws = new WebSocket(wsUrl)
      ws.onopen = () => onStatus?.('connected')
      ws.onmessage = (evt) => {
        try {
          onMessage(JSON.parse(evt.data))
        } catch {
          // ignore malformed frame
        }
      }
      ws.onclose = () => {
        onStatus?.('disconnected')
        if (!closed) setTimeout(connect, 3000)
      }
      ws.onerror = () => ws.close()
    }
    connect()
    return () => {
      closed = true
      ws?.close()
    }
  },
}
