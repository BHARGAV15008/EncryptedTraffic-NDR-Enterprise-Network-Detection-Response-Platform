import React, { useEffect, useState } from 'react'
import { Building2, Lock, Save, Server, ShieldCheck } from 'lucide-react'
import { ndrClient } from '../api/ndrClient'

export default function SettingsAndAuthPanel({ onProfileUpdated }) {
  const [profile, setProfile] = useState({
    company_name: '',
    org_id: '',
    gateway_site: '',
    analyst_name: '',
    soc_email: '',
    interface: 'auto',
    capture_mode: 'af_packet',
    bpf_filter: 'ip and (tcp or udp)',
    ring_buffer_mb: 128,
    netflow_port: 2055,
    ipfix_port: 4739,
    auto_block_threshold: 88,
    analyst_approval_threshold: 65,
    dry_run: true,
    siem_cef_host: '127.0.0.1',
    siem_cef_port: 514,
  })
  const [ifaces, setIfaces] = useState([])
  const [loginUser, setLoginUser] = useState('')
  const [loginPass, setLoginPass] = useState('')
  const [statusMsg, setStatusMsg] = useState('')

  useEffect(() => {
    ndrClient.getSettings().then((res) => {
      if (res.profile) setProfile((prev) => ({ ...prev, ...res.profile }))
      if (res.available_interfaces) setIfaces(res.available_interfaces)
    }).catch(() => {})
  }, [])

  const handleSave = async (e) => {
    e.preventDefault()
    const res = await ndrClient.saveSettings(profile)
    setStatusMsg('Gateway configuration & company profile saved.')
    onProfileUpdated?.(res.profile)
  }

  const handleLogin = async (e) => {
    e.preventDefault()
    try {
      const res = await ndrClient.login({
        username: loginUser,
        password: loginPass,
        company_name: profile.company_name,
        gateway_site: profile.gateway_site,
      })
      setProfile(res.profile)
      setLoginPass('')
      setStatusMsg(`Signed in as ${res.user} (${res.profile.company_name}).`)
      onProfileUpdated?.(res.profile)
    } catch (err) {
      setStatusMsg(`Login failed: ${err.message}`)
    }
  }

  return (
    <div className="space-y-5">
      {statusMsg && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-300">
          {statusMsg}
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {/* Login & Analyst Session */}
        <form onSubmit={handleLogin} className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
          <div className="flex items-center gap-2">
            <Lock className="h-4 w-4 text-indigo-400" />
            <h2 className="text-sm font-semibold text-white">Analyst Login & Session</h2>
          </div>
          <p className="text-xs text-slate-400">
            Active Operator: <strong className="text-slate-200">{profile.analyst_name}</strong>
          </p>
          <div className="space-y-3 text-xs">
            <div>
              <label className="mb-1 block text-slate-400">Username / Analyst ID</label>
              <input
                type="text"
                value={loginUser}
                onChange={(e) => setLoginUser(e.target.value)}
                placeholder="e.g. alice.soc"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white"
              />
            </div>
            <div>
              <label className="mb-1 block text-slate-400">Password / API Key</label>
              <input
                type="password"
                value={loginPass}
                onChange={(e) => setLoginPass(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white"
              />
            </div>
            <button
              type="submit"
              className="w-full rounded-lg bg-indigo-600 px-4 py-2 font-semibold text-white hover:bg-indigo-500"
            >
              Sign In / Switch Analyst
            </button>
          </div>
        </form>

        {/* Company & Gateway Configuration */}
        <form onSubmit={handleSave} className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4 lg:col-span-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Building2 className="h-4 w-4 text-sky-400" />
              <h2 className="text-sm font-semibold text-white">Company Profile & Enterprise Gateway Network Config</h2>
            </div>
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
            >
              <Save className="h-3.5 w-3.5" /> Save Configuration
            </button>
          </div>

          <div className="grid grid-cols-1 gap-4 text-xs md:grid-cols-3">
            <div>
              <label className="mb-1 block text-slate-400">Company / Organization</label>
              <input
                type="text"
                value={profile.company_name}
                onChange={(e) => setProfile({ ...profile, company_name: e.target.value })}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white"
              />
            </div>
            <div>
              <label className="mb-1 block text-slate-400">Organization ID</label>
              <input
                type="text"
                value={profile.org_id}
                onChange={(e) => setProfile({ ...profile, org_id: e.target.value })}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-white"
              />
            </div>
            <div>
              <label className="mb-1 block text-slate-400">Gateway Site Name</label>
              <input
                type="text"
                value={profile.gateway_site}
                onChange={(e) => setProfile({ ...profile, gateway_site: e.target.value })}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white"
              />
            </div>

            <div>
              <label className="mb-1 block text-slate-400">Gateway Capture NIC</label>
              <select
                value={profile.interface}
                onChange={(e) => setProfile({ ...profile, interface: e.target.value })}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-white"
              >
                <option value="auto">auto (default route)</option>
                <option value="any">any (all NICs)</option>
                {ifaces.map((i) => (
                  <option key={i} value={i}>{i}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-slate-400">BPF Capture Filter</label>
              <input
                type="text"
                value={profile.bpf_filter}
                onChange={(e) => setProfile({ ...profile, bpf_filter: e.target.value })}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-white"
              />
            </div>
            <div>
              <label className="mb-1 block text-slate-400">Ring Buffer (MB)</label>
              <input
                type="number"
                value={profile.ring_buffer_mb}
                onChange={(e) => setProfile({ ...profile, ring_buffer_mb: Number(e.target.value) })}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-white"
              />
            </div>

            <div>
              <label className="mb-1 block text-slate-400">NetFlow / IPFIX Ports</label>
              <div className="flex gap-2">
                <input
                  type="number"
                  value={profile.netflow_port}
                  onChange={(e) => setProfile({ ...profile, netflow_port: Number(e.target.value) })}
                  className="w-1/2 rounded-lg border border-slate-700 bg-slate-950 px-2 py-2 font-mono text-white"
                />
                <input
                  type="number"
                  value={profile.ipfix_port}
                  onChange={(e) => setProfile({ ...profile, ipfix_port: Number(e.target.value) })}
                  className="w-1/2 rounded-lg border border-slate-700 bg-slate-950 px-2 py-2 font-mono text-white"
                />
              </div>
            </div>
            <div>
              <label className="mb-1 block text-slate-400">SOAR Auto-Block Threshold</label>
              <input
                type="number"
                value={profile.auto_block_threshold}
                onChange={(e) => setProfile({ ...profile, auto_block_threshold: Number(e.target.value) })}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-white"
              />
            </div>
            <div className="flex items-end pb-2">
              <label className="inline-flex cursor-pointer items-center gap-2 text-slate-200">
                <input
                  type="checkbox"
                  checked={Boolean(profile.dry_run)}
                  onChange={(e) => setProfile({ ...profile, dry_run: e.target.checked })}
                  className="h-4 w-4 rounded border-slate-700 bg-slate-950 text-indigo-600"
                />
                <span>SOAR Dry-Run Mode (Safe)</span>
              </label>
            </div>
          </div>
        </form>
      </div>
    </div>
  )
}
