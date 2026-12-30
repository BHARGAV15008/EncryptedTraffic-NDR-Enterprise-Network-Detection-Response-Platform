import React, { useCallback, useEffect, useState } from 'react'
import { Building2, KeyRound, Server, Terminal, ShieldCheck, Copy, Check } from 'lucide-react'

async function entReq(path, token, options = {}) {
  const { headers: optHeaders, ...rest } = options
  const res = await fetch(path, {
    ...rest,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(optHeaders || {}),
    },
  })
  if (!res.ok) throw new Error((await res.text()) || `HTTP ${res.status}`)
  return res.json()
}

export default function EnterpriseTenantConsole() {
  const [token, setToken] = useState('')
  const [user, setUser] = useState(null)
  const [username, setUsername] = useState('superadmin')
  const [password, setPassword] = useState('admin123')
  const [tenants, setTenants] = useState([])
  const [activeTenant, setActiveTenant] = useState('acme-corp')
  const [sensors, setSensors] = useState([])
  const [tenantAlerts, setTenantAlerts] = useState([])
  const [tenantAssets, setTenantAssets] = useState([])
  const [tenantMitre, setTenantMitre] = useState([])
  const [licenseStatus, setLicenseStatus] = useState(null)
  const [installCmd, setInstallCmd] = useState('')
  const [copied, setCopied] = useState(false)
  const [actionMsg, setActionMsg] = useState('')
  const [err, setErr] = useState('')

  const loadTenantData = useCallback(async (jwt, tenantId) => {
    if (!jwt) return
    const hdrs = tenantId ? { 'X-Tenant-Id': tenantId } : {}
    const [tRes, sRes, lRes, aRes, hRes, mRes] = await Promise.all([
      entReq('/api/v1/enterprise/tenants', jwt, { headers: hdrs }),
      entReq('/api/v1/enterprise/sensors', jwt, { headers: hdrs }),
      entReq('/api/v1/enterprise/license', jwt, { headers: hdrs }),
      entReq('/api/v1/enterprise/alerts?limit=50', jwt, { headers: hdrs }),
      entReq('/api/v1/enterprise/assets?limit=15', jwt, { headers: hdrs }),
      entReq('/api/v1/enterprise/mitre', jwt, { headers: hdrs }),
    ])
    setTenants(tRes.tenants || [])
    setSensors(sRes.sensors || [])
    setLicenseStatus(lRes)
    setTenantAlerts(aRes.alerts || [])
    setTenantAssets(hRes.assets || [])
    setTenantMitre(mRes.techniques || [])
  }, [])

  const handleLogin = async (e) => {
    e.preventDefault()
    setErr('')
    try {
      const res = await entReq('/api/v1/enterprise/auth/login', '', {
        method: 'POST',
        body: JSON.stringify({ username, password }),
      })
      setToken(res.token)
      setUser(res.user)
      setActiveTenant(res.user.tenant_id)
      await loadTenantData(res.token, res.user.tenant_id)
    } catch (e2) {
      setErr(e2.message)
    }
  }

  useEffect(() => {
    if (token) loadTenantData(token, activeTenant).catch(() => {})
  }, [token, activeTenant, loadTenantData])

  const generateInstaller = async () => {
    const res = await entReq(`/api/v1/enterprise/tenants/${activeTenant}/enrollment-tokens`, token, {
      method: 'POST',
      headers: { 'X-Tenant-Id': activeTenant },
      body: JSON.stringify({ site_id: 'branch-gw-01' }),
    })
    setInstallCmd(res.install_command)
  }

  const copyCmd = () => {
    navigator.clipboard?.writeText(installCmd)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  const handleTenantQuarantine = async (ip, sensorId) => {
    const res = await entReq('/api/v1/enterprise/quarantine', token, {
      method: 'POST',
      headers: { 'X-Tenant-Id': activeTenant },
      body: JSON.stringify({ ip, sensor_id: sensorId, reason: 'Tenant SOC quarantine' }),
    })
    setActionMsg(`Quarantined ${ip} (pushed to ${res.sensors_notified} sensor(s))`)
    loadTenantData(token, activeTenant)
  }

  const handleRequestPcap = async (alertId, ip, sensorId) => {
    const res = await entReq('/api/v1/enterprise/pcap-request', token, {
      method: 'POST',
      headers: { 'X-Tenant-Id': activeTenant },
      body: JSON.stringify({ alert_id: alertId, ip, sensor_id: sensorId }),
    })
    setActionMsg(`On-demand PCAP slice queued for ${ip} (${res.sensors_notified} sensor(s))`)
  }

  if (!token) {
    return (
      <div className="mx-auto mt-8 max-w-md rounded-xl border border-slate-800 bg-slate-900/80 p-6 space-y-4">
        <div className="flex items-center gap-2 text-white">
          <KeyRound className="h-5 w-5 text-indigo-400" />
          <h2 className="text-base font-bold">Multi-Tenant Enterprise Sign-In</h2>
        </div>
        <p className="text-xs text-slate-400">
          Demo accounts: <code className="text-sky-300">superadmin / admin123</code>,{' '}
          <code className="text-sky-300">alice.acme / acme123</code>,{' '}
          <code className="text-sky-300">bob.globex / globex123</code>
        </p>
        {err && <p className="rounded bg-red-500/20 px-3 py-2 text-xs text-red-300">{err}</p>}
        <form onSubmit={handleLogin} className="space-y-3 text-xs">
          <input
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white"
            placeholder="Username"
          />
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white"
            placeholder="Password"
          />
          <button type="submit" className="w-full rounded-lg bg-indigo-600 py-2 font-semibold text-white hover:bg-indigo-500">
            Sign In to Control Plane
          </button>
        </form>
      </div>
    )
  }

  const lic = licenseStatus?.license || {}
  const usage = licenseStatus?.usage || {}

  return (
    <div className="space-y-5">
      {/* Tenant Switcher & Role Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-slate-900/70 px-5 py-3 text-xs">
        <div className="flex items-center gap-3">
          <Building2 className="h-4 w-4 text-indigo-400" />
          <span className="font-semibold text-white">Tenant:</span>
          <select
            value={activeTenant}
            disabled={user?.role !== 'SuperAdmin'}
            onChange={(e) => setActiveTenant(e.target.value)}
            className="rounded-md border border-slate-700 bg-slate-950 px-3 py-1 font-mono text-white disabled:opacity-70"
          >
            {tenants.map((t) => (
              <option key={t.tenant_id} value={t.tenant_id}>
                {t.name} ({t.tenant_id})
              </option>
            ))}
          </select>
          <span className="rounded bg-indigo-500/20 px-2 py-0.5 font-mono text-indigo-300">
            {user?.username} • {user?.role}
          </span>
        </div>
        <button
          onClick={() => { setToken(''); setUser(null) }}
          className="rounded-md border border-slate-700 bg-slate-800 px-3 py-1 text-slate-300 hover:bg-slate-700"
        >
          Sign Out
        </button>
      </div>

      {/* License & Metering Usage */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-sm font-semibold text-white">
              <ShieldCheck className="h-4 w-4 text-emerald-400" /> Commercial License & Metering
            </span>
            <span className="rounded bg-emerald-500/20 px-2 py-0.5 font-mono text-emerald-300">
              {lic.plan_name} ({licenseStatus?.valid ? 'VALID' : 'EXPIRED'})
            </span>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
              <p className="text-slate-400">Sensors</p>
              <p className="mt-1 font-mono text-lg font-bold text-white">
                {sensors.length} / {lic.max_sensors}
              </p>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
              <p className="text-slate-400">Throughput (Gbps)</p>
              <p className="mt-1 font-mono text-lg font-bold text-sky-400">
                {usage.current_gbps ?? 0} / {lic.max_gbps}
              </p>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
              <p className="text-slate-400">Total Flows</p>
              <p className="mt-1 font-mono text-lg font-bold text-white">{usage.total_flows_processed ?? 0}</p>
            </div>
          </div>
          <p className="text-slate-400">
            Enabled Modules: <span className="font-mono text-slate-200">{(lic.enabled_modules || []).join(', ')}</span>
          </p>
        </div>

        {/* One-Line Sensor Onboarding Wizard */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-sm font-semibold text-white">
              <Terminal className="h-4 w-4 text-sky-400" /> Edge Sensor Onboarding Wizard
            </span>
            <button
              onClick={generateInstaller}
              className="rounded-lg bg-indigo-600 px-3 py-1.5 font-semibold text-white hover:bg-indigo-500"
            >
              Generate One-Line Installer
            </button>
          </div>
          <p className="text-slate-400">
            Deploy a lightweight edge sensor on any customer Linux SPAN/TAP port with a one-time enrollment token:
          </p>
          {installCmd && (
            <div className="flex items-center justify-between gap-2 rounded-lg border border-slate-700 bg-slate-950 p-3 font-mono text-[11px] text-emerald-300">
              <span className="break-all">{installCmd}</span>
              <button onClick={copyCmd} className="shrink-0 rounded bg-slate-800 p-1.5 text-slate-200 hover:bg-slate-700">
                {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Active Sensor Fleet Table */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
          <Server className="h-4 w-4 text-cyan-400" /> Active Edge Sensor Fleet ({sensors.length})
        </h3>
        <table className="w-full text-left font-mono text-xs">
          <thead className="border-b border-slate-800 text-[11px] text-slate-400">
            <tr>
              <th className="py-2 pr-3">Sensor ID</th>
              <th className="py-2 pr-3">Hostname</th>
              <th className="py-2 pr-3">Site</th>
              <th className="py-2 pr-3">Interface</th>
              <th className="py-2 pr-3">Status</th>
              <th className="py-2 pr-3">CPU / RAM</th>
              <th className="py-2 text-right">Flows Sent</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {sensors.map((s) => (
              <tr key={s.sensor_id}>
                <td className="py-2 pr-3 text-sky-400">{s.sensor_id}</td>
                <td className="py-2 pr-3 text-white">{s.hostname}</td>
                <td className="py-2 pr-3 text-slate-300">{s.site_id}</td>
                <td className="py-2 pr-3 text-slate-300">{s.interface}</td>
                <td className="py-2 pr-3">
                  <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] uppercase text-emerald-300">
                    {s.status}
                  </span>
                </td>
                <td className="py-2 pr-3 text-slate-300">{s.cpu_percent}% / {s.memory_percent}%</td>
                <td className="py-2 text-right text-slate-200">{s.flows_sent}</td>
              </tr>
            ))}
            {!sensors.length && (
              <tr>
                <td colSpan={7} className="py-6 text-center font-sans text-slate-500">
                  No sensors registered for this tenant yet. Generate an installer token above.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {actionMsg && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-300">
          {actionMsg}
        </div>
      )}

      {/* Tenant-Isolated Live Alerts, Host Risk & MITRE */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-2">
          <h3 className="mb-3 text-sm font-semibold text-white">
            Tenant-Isolated Alerts ({tenantAlerts.length}) — {activeTenant}
          </h3>
          <div className="max-h-72 overflow-y-auto">
            <table className="w-full text-left font-mono text-xs">
              <thead className="border-b border-slate-800 text-[11px] text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Source → Dest</th>
                  <th className="py-2 pr-3">Class</th>
                  <th className="py-2 pr-3">MITRE</th>
                  <th className="py-2 pr-3">Risk</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {tenantAlerts.map((al) => (
                  <tr key={al.alert_id}>
                    <td className="py-2 pr-3 text-sky-400">
                      {al.src_ip} → {al.dst_ip}:{al.dst_port}
                    </td>
                    <td className="py-2 pr-3 font-sans text-amber-300">{al.threat_class}</td>
                    <td className="py-2 pr-3 text-indigo-300">{(al.mitre_techniques || []).join(', ') || '—'}</td>
                    <td className="py-2 pr-3">
                      <span className="rounded bg-red-500/20 px-1.5 py-0.5 text-red-300">{al.risk_score}</span>
                    </td>
                    <td className="py-2 text-right font-sans">
                      <div className="inline-flex gap-1.5">
                        <button
                          onClick={() => handleRequestPcap(al.alert_id, al.src_ip, al.sensor_id)}
                          className="rounded bg-slate-800 px-2 py-1 text-[11px] text-slate-200 hover:bg-slate-700"
                        >
                          Capture PCAP
                        </button>
                        <button
                          onClick={() => handleTenantQuarantine(al.src_ip, al.sensor_id)}
                          className="rounded bg-red-600/85 px-2 py-1 text-[11px] text-white hover:bg-red-500"
                        >
                          Quarantine
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {!tenantAlerts.length && (
                  <tr>
                    <td colSpan={5} className="py-6 text-center font-sans text-slate-500">
                      No alerts for {activeTenant} yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="space-y-5">
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <h3 className="mb-2 text-sm font-semibold text-white">Tenant Host Risk ({tenantAssets.length})</h3>
            <div className="space-y-2 text-xs">
              {tenantAssets.slice(0, 5).map((h) => (
                <div key={h.ip} className="flex items-center justify-between rounded bg-slate-950/70 px-3 py-1.5 font-mono">
                  <span className="text-slate-200">{h.ip}</span>
                  <span className="text-amber-300">{h.risk_score}</span>
                </div>
              ))}
              {!tenantAssets.length && <p className="text-slate-500">No host telemetry yet.</p>}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <h3 className="mb-2 text-sm font-semibold text-white">Tenant MITRE ATT&CK</h3>
            <div className="space-y-2 text-xs">
              {tenantMitre.slice(0, 5).map((m) => (
                <div key={m.technique} className="flex items-center justify-between rounded bg-slate-950/70 px-3 py-1.5">
                  <span className="font-mono text-indigo-300">{m.technique}</span>
                  <span className="text-slate-300">{m.count}</span>
                </div>
              ))}
              {!tenantMitre.length && <p className="text-slate-500">No MITRE detections yet.</p>}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
