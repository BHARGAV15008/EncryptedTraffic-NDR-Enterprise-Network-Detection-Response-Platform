# EncryptedTraffic NDR — Enterprise Network Detection & Response Platform

An enterprise-grade, multi-tenant **Network Detection & Response (NDR)** platform for **encrypted network traffic analysis**, built around a preserved **Hybrid CNN-BiLSTM-Attention** deep learning architecture, **2-Stage Tiered Inference**, **JA3/JA3S/JA4 TLS Fingerprinting**, **Post-Quantum Cryptography (PQC) & HNDL Auditing**, **Shadow AI / LLM Exfiltration Detection**, **Stateful East-West Correlation & MITRE ATT&CK Mapping**, **Deterministic Why/How/Root-Cause Incident Narratives**, **Autonomous SOAR + Smart PCAP Slicing**, **CEF/LEEF/Syslog SIEM Exporters**, and a **Dark-Mode React SOC Web Console** with a **Wireshark-style 2-pane Hex/Protocol Dissector**.

---

## Table of Contents

- [How It Works (End-to-End Architecture)](#how-it-works-end-to-end-architecture)
- [Platform Screenshots & Walkthrough](#platform-screenshots--walkthrough)
- [Core Subsystems](#core-subsystems)
- [Technology Stack & Tools](TECHSTACK.md)
- [Quick Start](#quick-start)
- [Deployment Modes (SaaS, On-Prem, Kubernetes)](#deployment-modes-saas-on-prem-kubernetes)
- [Verification & Traffic Simulation](#verification--traffic-simulation)
- [Configuration & Key Paths](#configuration--key-paths)

---

## How It Works (End-to-End Architecture)

EncryptedTraffic NDR processes live network traffic from edge sensors or local NICs through a multi-stage pipeline without requiring payload decryption:

```mermaid
flowchart LR
    A["Edge Sensor / NIC<br/>AF_PACKET, dumpcap, NetFlow/IPFIX"] --> B["Streaming Ingestion<br/>Kafka / Redis Streams + Ring Buffer"]
    B --> C["Metadata & Crypto Enrichment<br/>JA3/JA3S/JA4, PQC/HNDL, Shadow AI, Passive Identity"]
    C --> D["Stage 1: Wire-Speed Triage<br/>IOC Blocklist + Statistical Filtering"]
    D -->|Benign Elephant Flows| E["Fast-Path Allow + Baseline"]
    D -->|Suspicious / Encrypted Flows| F["Stage 2: Deep Inference<br/>HybridCnnBiLstmAttention + TLS Entropy + Temporal Features"]
    F --> G["Stateful Correlation Engine<br/>Redis EWMA Risk, C2 Beaconing, Lateral Movement, Exfiltration"]
    G --> H["Explainability & MITRE ATT&CK<br/>SHAP, Attention, Why / How / Root Cause Reports"]
    H --> I["SOAR & SIEM Delivery<br/>Smart PCAP Slicing, Quarantine, CEF/LEEF/Syslog, WebSocket SOC UI"]
```

### Step-by-Step Packet-to-Response Lifecycle

1. **Live Capture & Feature Extraction (`sensor/`, `dataLoaders/streaming/`):**
   - Captures live raw Ethernet/IPv4/IPv6/TCP/UDP frames using Linux `AF_PACKET` raw sockets, `/usr/bin/dumpcap` PCAP pipe fallback (for non-root `wireshark`-group capture), `NetFlow v5/v9 / IPFIX` UDP collectors, or zero-privilege `/proc/net` kernel socket polling.
   - Extracts bidirectional flow records, **JA3 / JA3S / JA4** TLS fingerprints, X.509 metadata, and `tls_entropy` + `temporal_invariant` features while retaining raw frames in a bounded `RawPacketRingBuffer` for forensic PCAP slicing.
2. **2-Stage Tiered Inference (`pipelines/enterpriseInferenceRouter.py`, `models/export/runtimeOptimizer.py`):**
   - **Stage 1 (Wire-Speed Triage):** Checks IPs, domains/SNI, and JA4 hashes against local/MISP/STIX IOC feeds and applies fast statistical pre-scoring to bypass heavy inference on obvious benign elephant flows.
   - **Stage 2 (Deep Encrypted Analysis):** Routes suspicious or encrypted flows through the existing `InferencePipeline` (`HybridCnnBiLstmAttention` + `tls_entropy_analyzer.py` + `temporal_invariant_features.py`), with optional TorchScript/ONNX runtime optimization, extracting `threat_score`, `threat_class`, **SHAP attributions**, and **Multi-Head Attention** weights.
3. **Next-Gen Encrypted Auditing (`features/encryptedAudit/`, `correlation/shadowAiDetector.py`):**
   - **PQC & HNDL Auditor:** Passively inventories TLS versions and key-exchange groups (flagging classical RSA/ECDHE vs. quantum-safe `X25519MLKEM768` / ML-KEM) to score Harvest-Now-Decrypt-Later exposure.
   - **Shadow AI Detector:** Identifies unauthorized external GenAI/LLM API usage by profiling encrypted outbound prompt payloads followed by bursty Server-Sent Event (SSE) token-streaming intervals.
4. **Stateful Entity Correlation & Why/How/Root-Cause Narratives (`correlation/`, `evaluation/explainability/`):**
   - Aggregates flow predictions per IP, host, and subnet in Redis (`EntityRiskEngine` / `EntityScorerService`) using EWMA risk scoring.
   - Detects multi-flow attack patterns: **C2 Beaconing** (low IAT jitter), **East-West Lateral Movement** (internal admin port probing), **Internal Port/Service Scanning**, and **Data Exfiltration** (outbound byte asymmetry + high TLS entropy).
   - Generates deterministic, 100% on-prem **Investigation & Risk Reports** (`IncidentNarrativeGenerator` + `build_suspicious_reasons_breakdown`) detailing **why** each signal is suspicious, **how** it was detected, **what caused it** (including false-positive guidance such as mDNS `224.0.0.251:5353`), and **MITRE ATT&CK** mappings.
5. **Autonomous SOAR, Smart PCAP Slicing & SIEM (`response/`, `integrations/`):**
   - Evaluates correlated alerts against configurable thresholds (`auto_block`, `analyst_approval`, `dry_run`).
   - Automatically slices matching packets from `RawPacketRingBuffer` into `forensics/pcaps/` on `HIGH`/`CRITICAL` alerts, executes/stages `nftables`/`iptables` or firewall/EDR webhooks (Palo Alto, FortiGate, pfSense, CrowdStrike), and exports **CEF / LEEF / RFC 5424 Syslog** to Splunk, Wazuh, QRadar, and Elastic SIEM.

---

## Platform Screenshots & Walkthrough

### 1. Live Traffic & SOC Command Center
Real-time KPIs (`Total Flows`, `Monitored Hosts`, `Critical / High`, `Active Alerts`, `Quarantined`), interactive **East-West Network Topology & Threat Map**, **Live Threat Feed** via WebSocket (`/ws/alerts`), **Host Risk Leaderboard** with suspicious reason summaries, and **MITRE ATT&CK** coverage.

![Live Traffic & SOC Command Center](docs/screenshots/01-live-soc-topology-feed.jpg)

---

### 2. Host Investigation & Risk Report Drawer (Why, How & Root Cause)
Clicking any host in the Topology Map, Risk Leaderboard, or Threat Feed opens the **Host Investigation & Risk Report** drawer with the **AI Incident Narrative**, **All Suspicious Reasons (Why / How / What Caused It)**, **Attack Timeline**, **SHAP Feature Drivers**, one-click **Quarantine IP**, and **Export Report**.

![Host Investigation & Risk Report Drawer](docs/screenshots/02-host-investigation-narrative.jpg)

---

### 3. Wireshark & Argus Inspector — Live Raw NIC IPv6 Dissector
Live packet capture from `wlp3s0` (`Wireshark Packets`) with a classic **2-pane Wireshark dissector**: expandable single-line protocol tree (`Frame 1`, `Ethernet II`, `Internet Protocol Version 6`, `TCP/UDP`, `TLS & NDR Intelligence`) on the left, and synchronized **Hex + ASCII byte dump** on the right highlighting the exact bytes of the selected layer.

![Wireshark Live Raw NIC IPv6 Dissector](docs/screenshots/03-wireshark-raw-ipv6-dissector.png)

---

### 4. Wireshark & Argus Inspector — Sub-Field Byte Highlighting (IPv4)
Clicking any sub-field inside an expanded layer (such as `Source Address: 10.180.196.42`) synchronously highlights its exact byte range (`0a b4 c4 2a`) across both the Hex and ASCII columns.

![Argus & Wireshark Sub-Field Byte Highlighting](docs/screenshots/04-argus-ipv4-hex-highlight.png)

---

### 5. Post-Quantum Cryptography (PQC / HNDL) & Shadow AI Monitor
Passively audits internal hosts for **NIST / CNSA 2.0** and **ML-KEM** readiness, flags **Harvest-Now-Decrypt-Later (HNDL)** exposure, monitors **Shadow AI & LLM Exfiltration** streams with domain policy controls (`Approve` / `Block`), and provides a **Passive Identity & Analyst Feedback Loop** (`Mark Benign` / `Confirm Threat`).

![PQC & Shadow AI Monitor](docs/screenshots/05-pqc-shadow-ai-monitor.jpg)

---

### 6. Multi-Tenant SaaS Control Plane, Ed25519 Licensing & Edge Sensor Fleet
Full `tenant_id` isolation across API routes, Redis keys, and streams, featuring **Commercial License & Metering** (active sensors, Gbps quota, enabled modules), **Edge Sensor Onboarding Wizard** (one-line `curl | bash` installer with enrollment tokens), **Active Edge Sensor Fleet** health, and tenant-isolated alerts.

![Multi-Tenant SaaS Control Plane & Edge Sensor Fleet](docs/screenshots/06-saas-multitenant-fleet.png)

---

## Core Subsystems

| Subsystem | Location | Purpose |
| :--- | :--- | :--- |
| **Streaming & Packet Capture** | `encryptedTrafficIDS/dataLoaders/streaming/` | `AF_PACKET`, `dumpcap` raw PCAP pipe, NetFlow/IPFIX, Kafka/Redis Streams, `RawPacketRingBuffer` |
| **TLS & PQC Auditing** | `encryptedTrafficIDS/features/featureEngineering/ja_fingerprinter.py`, `encryptedTrafficIDS/features/encryptedAudit/cryptoPostureAuditor.py` | JA3/JA3S/JA4 fingerprinting, QUIC/ECH profiling, PQC/HNDL compliance scoring |
| **Tiered Inference & Model Runtime** | `encryptedTrafficIDS/pipelines/enterpriseInferenceRouter.py`, `encryptedTrafficIDS/models/export/runtimeOptimizer.py` | Stage 1 IOC/statistical triage + Stage 2 `HybridCnnBiLstmAttention` wrapper |
| **Correlation & Detectors** | `encryptedTrafficIDS/correlation/` | `EntityRiskEngine`, `EntityScorerService`, C2 Beaconing, Lateral Movement, Exfiltration, `ShadowAiDetector`, `AssetIdentityEngine`, `NoiseSuppressor` |
| **Explainability & Narratives** | `encryptedTrafficIDS/evaluation/explainability/narrativeGenerator.py` | Deterministic SOC incident narratives and Why / How / Root-Cause breakdowns |
| **SOAR & Threat Intel** | `encryptedTrafficIDS/response/` | `SOAREngine`, `SmartPCAPSlicer`, `ThreatIntelService` (MISP/STIX/IOC blocklist) |
| **SIEM & Ticketing** | `encryptedTrafficIDS/integrations/` | CEF, LEEF, RFC 5424 Syslog exporters (`siemExporters.py`), Jira/ServiceNow (`itsmTicketing.py`) |
| **Multi-Tenancy & Licensing** | `encryptedTrafficIDS/tenancy/tenantManager.py`, `encryptedTrafficIDS/licensing/licenseManager.py` | `tenant_id` isolation, JWT RBAC (`SuperAdmin`, `TenantAdmin`, `SOCAnalyst`, `Auditor`), Ed25519/HMAC licenses |
| **Edge Sensor Agent** | `encryptedTrafficIDS/sensor/` | Standalone Linux SPAN/TAP agent (`agent.py`, `Dockerfile`, `install.sh`) with local disk spooling |
| **SOC API & Web Console** | `encryptedTrafficIDS/api/soc_routes.py`, `encryptedTrafficIDS/api/enterprise_routes.py`, `frontend/` | FastAPI REST + WebSocket `/ws/alerts`, React + Tailwind SOC UI |

---

## Quick Start

### 1. Run Locally (Backend + Built SOC Web Console)

Build the React SOC dashboard (if not already built):

```bash
cd frontend
npm install
npm run build
cd ..
```

Start the FastAPI NDR API & SOC UI:

```bash
uvicorn api.threat_detection_api:app --app-dir encryptedTrafficIDS --host 0.0.0.0 --port 8000
```

- **SOC Analyst Web Console:** `http://localhost:8000/`
- **Swagger / OpenAPI Docs:** `http://localhost:8000/docs`
- **Prometheus Metrics:** `http://localhost:8000/metrics/prometheus`

> **Note on Raw Capture & ML Runtime:**
> - For raw NIC packet capture without running `uvicorn` as `root`, ensure your user is in the `wireshark` group with `/usr/bin/dumpcap` capabilities (`cap_net_raw,cap_net_admin=eip`).
> - To enable full Stage 2 `HybridCnnBiLstmAttention` `.pth` deep-learning inference (instead of the lightweight fallback path), run inside a Python environment with `torch` and `pandas` installed and place your trained `.pth` checkpoint in `encryptedTrafficIDS/modelRegistry/bestModels/`.

---

## Deployment Modes (SaaS, On-Prem, Kubernetes)

### Single-Command Docker Compose Deployment

```bash
chmod +x deploy.sh
./deploy.sh
```

Or via `Makefile`:

```bash
make up       # Start Redis, Kafka, Sensor, Inference Workers, API, SOC Frontend, Prometheus, Grafana
make health   # Verify API and SOC endpoints
make replay   # Simulate C2 Beaconing, Lateral Movement, DNS Tunneling, and Data Exfiltration
```

### SaaS Multi-Tenant vs. Air-Gapped On-Premises

- **SaaS Cloud Mode:** `encryptedTrafficIDS/deployment/saas/docker-compose.yml`
- **On-Premises / Air-Gapped Appliance Mode:** `encryptedTrafficIDS/deployment/onprem/docker-compose.yml` (`./deploy.sh --mode onprem`)
- **Kubernetes + HPA:**

```bash
kubectl apply -f encryptedTrafficIDS/deployment/kubernetes/p22-ids-deployment.yaml
kubectl apply -f encryptedTrafficIDS/deployment/kubernetes/hpa.yaml
```

---

## Verification & Traffic Simulation

Run the enterprise test suite and multi-subnet / multi-tenant traffic simulators:

```bash
# Enterprise NDR unit & integration tests
python3 encryptedTrafficIDS/scripts/test_ndr_enterprise.py

# Simulate multi-subnet enterprise attack scenarios (normal TLS, C2 beaconing, lateral movement, Shadow AI, weak ciphers)
python3 encryptedTrafficIDS/scripts/simulate_enterprise_network.py

# Simulate multi-tenant SaaS fleet telemetry across multiple customer organizations
python3 encryptedTrafficIDS/scripts/simulate_enterprise_fleet.py
```

---

## Repository Structure

```text
.
├── README.md                  # Platform overview, architecture & screenshots
├── Makefile                   # Build, deploy, health, replay & test targets
├── deploy.sh                  # Single-command SaaS / On-Prem deployment script
├── docs/
│   ├── screenshots/           # SOC Console, Wireshark Dissector, PQC & SaaS screenshots
│   ├── guides/                # Quick-start & implementation guides
│   └── reports/               # Verification & system status reports
├── encryptedTrafficIDS/       # Core NDR backend, ML/DL models, sensor & deployment
│   ├── api/                   # FastAPI server, SOC & multi-tenant enterprise routes
│   ├── configs/               # YAML configs & IOC blocklists
│   ├── correlation/           # Entity risk scoring, detectors, Shadow AI, identity, noise suppression
│   ├── dataLoaders/           # AF_PACKET, dumpcap, NetFlow/IPFIX & Kafka/Redis Streams
│   ├── deployment/            # Docker Compose (SaaS/On-Prem) & Kubernetes HPA manifests
│   ├── evaluation/            # SHAP/Attention explainability & Why/How/Root-Cause narratives
│   ├── features/              # TLS entropy, temporal invariants, JA3/JA4, PQC/HNDL auditor
│   ├── integrations/          # CEF/LEEF/Syslog SIEM & Jira/ServiceNow ITSM connectors
│   ├── licensing/             # Ed25519/HMAC commercial license & metering engine
│   ├── models/                # Preserved HybridCnnBiLstmAttention & ONNX/TorchScript wrapper
│   ├── pipelines/             # Preserved InferencePipeline, Tiered Router & LiveNDREngine
│   ├── response/              # SOAR playbook engine, Smart PCAP Slicing & Threat Intel
│   ├── scripts/               # Enterprise tests & multi-tenant/network traffic simulators
│   ├── sensor/                # Deployable Edge Network Sensor Agent (Docker + install.sh)
│   └── tenancy/               # Multi-tenant isolation & JWT RBAC
├── frontend/                  # Dark-mode React + Tailwind SOC Web Console
├── desktop/                   # Tauri desktop wrapper
└── scripts/legacy/            # Archived standalone verification/training scripts
```

---

## Configuration & Key Paths

- **Main NDR Config:** `encryptedTrafficIDS/configs/ndrConfigs/ndrConfig.yaml`
- **IOC Blocklist:** `encryptedTrafficIDS/configs/ndrConfigs/ioc_blocklist.json`
- **Preserved Model Architecture:** `encryptedTrafficIDS/models/architectures/hybridCnnBiLstmAttention.py`
- **Preserved Inference Pipeline:** `encryptedTrafficIDS/pipelines/inferencePipeline/inferencePipeline.py`
- **Forensic PCAP Slices:** `encryptedTrafficIDS/forensics/pcaps/`
