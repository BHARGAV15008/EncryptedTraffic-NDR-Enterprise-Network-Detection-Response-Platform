# Technology Stack & Tools — EncryptedTraffic NDR

A complete inventory of the programming languages, ML/DL frameworks, network capture tools, security protocols, streaming engines, frontend libraries, and deployment infrastructure used in **EncryptedTraffic NDR**.

---

## 1. Core Languages & Runtimes

| Technology | Role |
| :--- | :--- |
| **Python 3.10+ / 3.14** | Backend API, NDR engine, packet ingestion, correlation, SOAR, ML/DL pipelines |
| **JavaScript (ES2022+) / JSX** | React SOC Analyst Web Console (`frontend/`) |
| **Bash / Shell** | One-command deployment (`deploy.sh`), edge sensor installer (`sensor/install.sh`) |
| **YAML / JSON** | Subsystem, pipeline, and IOC blocklist configurations (`configs/`) |

---

## 2. Machine Learning, Deep Learning & Explainability

| Technology / Library | Purpose | Location |
| :--- | :--- | :--- |
| **PyTorch (`torch>=2.2.0`)** | Preserved `HybridCnnBiLstmAttention` deep learning model & checkpoints | `models/architectures/hybridCnnBiLstmAttention.py` |
| **TorchScript (`torch.jit`) & ONNX Runtime (`onnxruntime`)** | Low-latency runtime optimization wrapper around `.pth` checkpoints | `models/export/runtimeOptimizer.py` |
| **Scikit-Learn / NumPy / Pandas / SciPy** | Feature scaling, statistical triage, Hurst/entropy & temporal analysis | `preprocessing/`, `features/`, `pipelines/` |
| **SHAP & Multi-Head Attention** | Feature attribution and packet-index attention weights | `evaluation/explainability/` |
| **Deterministic On-Prem Narrative Engine** | Why / How / Root-Cause incident narratives with zero cloud LLM dependency | `evaluation/explainability/narrativeGenerator.py` |

---

## 3. Packet Capture, Encrypted Traffic & Security Protocols

| Tool / Standard | Purpose | Location |
| :--- | :--- | :--- |
| **Linux `AF_PACKET` (`SOCK_RAW`)** | High-throughput zero-copy raw Ethernet/IPv4/IPv6 capture | `dataLoaders/streaming/packetIngestor.py` |
| **`dumpcap` / `libpcap` / `tshark` (`wireshark` group)** | Non-root raw PCAP ring-buffer streaming fallback (`cap_net_raw,cap_net_admin`) | `dataLoaders/streaming/packetIngestor.py` |
| **NetFlow v5 / v9 & IPFIX (v10)** | UDP flow collector (`udp://0.0.0.0:2055`) | `dataLoaders/streaming/packetIngestor.py` |
| **Linux `/proc/net/tcp`, `/proc/net/udp`, `/proc/net/dev`** | Zero-privilege live socket fallback (`LiveKernelSocketCollector`) | `dataLoaders/streaming/packetIngestor.py` |
| **Scapy / DPKT / PyShark** | Offline PCAP / PCAPNG parsing & forensic packet slicing | `dataLoaders/`, `response/soarEngine.py` |
| **JA3 / JA3S / JA4 / JA4S / JA4H** | TLS client/server/HTTP fingerprinting without decryption | `features/featureEngineering/ja_fingerprinter.py` |
| **QUIC / HTTP3 & ECH Profiling** | Packet-size & IAT burst profiling for Encrypted Client Hello | `features/encryptedAudit/` |
| **PQC & HNDL Auditor (NIST / CNSA 2.0, ML-KEM / Kyber)** | Post-Quantum cryptographic readiness & Harvest-Now-Decrypt-Later audit | `features/encryptedAudit/cryptoPostureAuditor.py` |
| **Shadow AI / SSE Cadence Detector** | Unauthorized external LLM/GenAI streaming & exfiltration detection | `correlation/shadowAiDetector.py` |
| **MITRE ATT&CK Framework** | Automated Tactic & Technique mapping (T1071, T1041, T1021, T1046, T1567, T1573) | `correlation/mitreMapper.py` |

---

## 4. Streaming, State & Backend API

| Technology / Library | Purpose | Location |
| :--- | :--- | :--- |
| **FastAPI (`>=0.100.0`) & Uvicorn** | Async REST API, WebSocket `/ws/alerts`, static SOC UI serving | `api/threat_detection_api.py`, `api/soc_routes.py`, `api/enterprise_routes.py` |
| **Pydantic (`>=2.0.0`)** | Request/response schema validation | `api/` |
| **Apache Kafka & Redis Streams** | Horizontal, tenant-partitioned flow telemetry ingestion | `dataLoaders/streaming/streamingPipeline.py` |
| **Redis (`>=4.5.0`)** | Stateful EWMA Host/Subnet risk scoring & leaderboard persistence | `correlation/entityScorer.py`, `correlation/entityRiskEngine.py` |
| **SQLite** | Local resilient disk ring-buffer spooling for Edge Sensor outages | `sensor/agent.py` |

---

## 5. Multi-Tenancy, Security, SOAR & SIEM Integrations

| Technology / Standard | Purpose | Location |
| :--- | :--- | :--- |
| **Ed25519 / HMAC (`cryptography>=41.0.0`)** | Offline-capable signed commercial license keys & metering | `licensing/licenseManager.py` |
| **JWT (`PyJWT`) & RBAC** | Role-Based Access Control (`SuperAdmin`, `TenantAdmin`, `SOCAnalyst`, `Auditor`) | `tenancy/tenantManager.py` |
| **mTLS / HTTPS** | Encrypted Edge Sensor-to-Console telemetry transport | `sensor/agent.py` |
| **`nftables` / `iptables` & Firewall Webhooks** | Automated/approved host containment (Palo Alto, FortiGate, pfSense, CrowdStrike) | `response/soarEngine.py` |
| **MISP / STIX / TAXII 2.1** | Threat Intelligence IOC enrichment & local blocklists | `response/threatIntelService.py` |
| **CEF / LEEF / RFC 5424 Syslog** | SIEM export to Splunk, Wazuh, QRadar, and Elastic SIEM | `integrations/siemExporters.py` |
| **Slack / Microsoft Teams / PagerDuty / Jira / ServiceNow** | Alert notifications & ITSM incident ticketing | `response/soarEngine.py`, `integrations/itsmTicketing.py` |

---

## 6. Frontend SOC Console & Desktop

| Technology / Library | Version | Purpose |
| :--- | :--- | :--- |
| **React & ReactDOM** | `^18.3.1` | Component-driven dark-mode SOC Web Console (`frontend/`) |
| **Vite (`@vitejs/plugin-react`)** | `^6.0.1` | Fast ES module bundling & production build (`frontend/dist/`) |
| **Tailwind CSS & PostCSS / Autoprefixer** | `^3.4.15` | Dark-mode SOC styling, Wireshark 2-pane dissector, topology & drawers |
| **Lucide React** | `^0.460.0` | Crisp security & telemetry iconography |
| **WebSockets (`ws://` / `wss://`)** | Native | Real-time live threat feed & packet streaming |
| **Tauri** | `desktop/src-tauri` | Optional cross-platform desktop application wrapper |

---

## 7. DevOps, Observability & Deployment

| Tool / Platform | Purpose | Location |
| :--- | :--- | :--- |
| **Docker & Docker Compose** | Multi-container SaaS & Air-Gapped On-Premises bundles | `encryptedTrafficIDS/deployment/saas/`, `onprem/`, `docker/` |
| **Kubernetes + HPA** | Auto-scaling enterprise cluster deployment | `encryptedTrafficIDS/deployment/kubernetes/` |
| **Prometheus & Grafana** | Live NDR metrics (`/metrics/prometheus`) & operational dashboards | `encryptedTrafficIDS/api/soc_routes.py`, `deployment/` |
| **Make (`Makefile`)** | Unified `build`, `up`, `down`, `health`, `replay`, and `test` targets | `Makefile` |
| **Pytest & `py_compile`** | Unit, integration, and syntax verification | `encryptedTrafficIDS/scripts/test_ndr_enterprise.py` |
