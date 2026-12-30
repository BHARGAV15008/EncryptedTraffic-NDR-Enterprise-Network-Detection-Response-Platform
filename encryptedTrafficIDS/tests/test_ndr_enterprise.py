"""
Comprehensive Unit & Integration Test Suite for EncryptedTraffic NDR Platform.
Runs with standard library unittest (and gracefully stubs heavy ML deps if absent).
"""

from __future__ import annotations

import os
import shutil
import socket
import struct
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _ensure_lightweight_package_stubs() -> None:
    """Allow importing pure-Python submodules even when pandas/torch are not installed."""
    try:
        import pandas  # noqa: F401
    except ImportError:
        for pkg_name, pkg_dir in [
            ("features", ROOT / "features"),
            ("features.featureEngineering", ROOT / "features" / "featureEngineering"),
            ("dataLoaders", ROOT / "dataLoaders"),
            ("dataLoaders.streaming", ROOT / "dataLoaders" / "streaming"),
        ]:
            if pkg_name not in sys.modules:
                mod = types.ModuleType(pkg_name)
                mod.__path__ = [str(pkg_dir)]
                sys.modules[pkg_name] = mod


_ensure_lightweight_package_stubs()

from features.featureEngineering.ja_fingerprinter import JAFingerprinter
from dataLoaders.streaming.packetIngestor import (
    BufferedPacket,
    FlowAggregator,
    NetFlowIPFIXCollector,
    RawPacketRingBuffer,
    parse_ethernet_ipv4,
)
from dataLoaders.streaming.streamingPipeline import (
    StreamRegistry,
    StreamingConsumer,
    StreamingProducer,
)
from correlation.detectors import (
    C2BeaconDetector,
    DNSTunnelingDetector,
    DataExfiltrationDetector,
    DetectorRegistry,
    LateralMovementDetector,
)
from correlation.entityRiskEngine import EntityRiskEngine
from correlation.mitreMapper import MITREAttackMapper
from response.threatIntelService import ThreatIntelService
from response.soarEngine import SOAREngine
from integrations.siemExporters import CEFExporter, LEEFExporter, SIEMIntegrationService, SyslogExporter
from integrations.itsmTicketing import ITSMService
from features.encryptedAudit.cryptoPostureAuditor import CryptoPostureAuditor
from correlation.shadowAiDetector import ShadowAiDetector
from correlation.assetIdentityEngine import AssetIdentityEngine
from correlation.noiseSuppressor import NoiseSuppressor
from evaluation.explainability.narrativeGenerator import IncidentNarrativeGenerator
from tenancy.tenantManager import TenantManager, Role
from licensing.licenseManager import LicenseManager
from utils.configLoader import ConfigLoader


class TestNDREnterpriseSuite(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.mkdtemp(prefix="ndr_test_")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_01_ndr_yaml_config_loads(self) -> None:
        cfg = ConfigLoader().loadConfig("ndrConfig", "ndrConfigs")
        self.assertIn("streaming", cfg)
        self.assertIn("correlation", cfg)
        self.assertIn("soar", cfg)
        self.assertIn("siem", cfg)
        self.assertEqual(cfg["soar"]["pcap_slicing"]["output_dir"], "forensics/pcaps")

    def test_02_ja3_ja3s_ja4_fingerprinting(self) -> None:
        jf = JAFingerprinter(ignore_grease=True)
        ja3, ja3_str = jf.compute_ja3(
            0x0303,
            [0x0A0A, 0x1301, 0x1302],
            [0x1A1A, 0x0000, 0x0010, 0x002B],
            [0x001D],
            [0],
        )
        self.assertEqual(len(ja3), 32)
        self.assertNotIn("2570", ja3_str)  # GREASE 0x0a0a filtered

        ja3s, _ = jf.compute_ja3s(0x0303, 0x1301, [0x002B, 0x0033])
        self.assertEqual(len(ja3s), 32)

        ja4, _ = jf.compute_ja4(
            protocol="TCP",
            tls_version=0x0303,
            sni="c2.example.com",
            ciphers=[0x1301, 0x1302],
            extensions=[0x0000, 0x0010, 0x002B],
            alpn_list=["h2"],
            supported_versions=[0x0304],
        )
        self.assertTrue(ja4.startswith("t13d0203h2_"))

    def test_03_netflow_v5_and_packet_ring_buffer(self) -> None:
        collector = NetFlowIPFIXCollector()
        hdr = struct.pack("!HHIIIIBBH", 5, 1, 1000, 1700000000, 0, 1, 0, 0, 0)
        rec = struct.pack(
            "!IIIHHIIIIHHBBBBHHBBH",
            int.from_bytes(socket.inet_aton("10.20.14.55"), "big"),
            int.from_bytes(socket.inet_aton("185.220.101.45"), "big"),
            0, 0, 0, 12, 4096, 0, 0, 51234, 443, 0, 0, 6, 0, 0, 0, 0, 0, 0,
        )
        flows = collector.parse_packet(hdr + rec, exporter_ip="10.0.0.1")
        self.assertEqual(len(flows), 1)
        self.assertEqual(flows[0]["src_ip"], "10.20.14.55")
        self.assertEqual(flows[0]["dst_port"], 443)

        # Test Ethernet/IPv4/TCP frame parsing + RingBuffer + FlowAggregator
        eth = b"\x00\x11\x22\x33\x44\x55\x66\x77\x88\x99\xaa\xbb\x08\x00"
        ip_hdr = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 40, 1, 0, 64, 6, 0, socket.inet_aton("10.1.1.2"), socket.inet_aton("10.1.1.3"))
        tcp_hdr = struct.pack("!HHIIBBHHH", 45000, 443, 1, 0, 0x50, 0x02, 65535, 0, 0)
        parsed = parse_ethernet_ipv4(eth + ip_hdr + tcp_hdr)
        self.assertIsNotNone(parsed)
        pkt, _ = parsed
        ring = RawPacketRingBuffer(max_packets=100)
        ring.append(pkt)
        sliced = ring.slice_window("10.1.1.2", pkt.timestamp, pre_seconds=5, post_seconds=5)
        self.assertEqual(len(sliced), 1)

        agg = FlowAggregator(flow_timeout=60)
        agg.process_packet(pkt)
        flushed = agg.flush_expired()
        self.assertEqual(len(flushed), 0)  # Not yet expired

    def test_04_streaming_producer_consumer_memory(self) -> None:
        backend = StreamRegistry.create("memory")
        prod = StreamingProducer(backend, topic="ndr:test")
        cons = StreamingConsumer(backend, topic="ndr:test", group="g1", consumer_name="c1")
        self.assertTrue(prod.send_flow({"flow_id": "f1", "src_ip": "10.0.0.1", "dst_ip": "10.0.0.2"}))
        batch = cons.poll_batch(batch_size=10, block_ms=50)
        self.assertEqual(len(batch), 1)
        self.assertEqual(batch[0]["flow_id"], "f1")

    def test_05_behavioral_detectors_and_mitre(self) -> None:
        now = time.time()
        # C2 Beaconing
        c2 = C2BeaconDetector({"min_connections": 6})
        hit = None
        for i in range(6):
            hit = c2.analyze({"src_ip": "10.0.0.5", "dst_ip": "185.220.101.45", "dst_port": 443, "timestamp": now + i * 2.0})
        self.assertIsNotNone(hit)
        self.assertEqual(hit.threat_label, "c2_beaconing")

        # Lateral Movement
        lat = LateralMovementDetector({"unique_dst_threshold": 4})
        lat_hit = None
        for idx, dst in enumerate(["10.0.0.10", "10.0.0.11", "10.0.0.12", "10.0.0.13"]):
            lat_hit = lat.analyze({"src_ip": "10.0.0.5", "dst_ip": dst, "dst_port": 445, "timestamp": now + idx})
        self.assertIsNotNone(lat_hit)
        self.assertEqual(lat_hit.threat_label, "lateral_movement")

        # DNS Tunneling
        dns = DNSTunnelingDetector()
        dns_hit = dns.analyze({
            "src_ip": "10.0.0.9",
            "dst_ip": "10.0.0.53",
            "dst_port": 53,
            "metadata": {"dns_query": "a9f8c3e1b7d204958a1c6e4f9b2d8a7c1e5f3a9d.evil.com", "dns_qtype": "TXT"},
        })
        self.assertIsNotNone(dns_hit)

        # Data Exfiltration
        exf = DataExfiltrationDetector({"min_outbound_bytes": 1000000, "upload_download_ratio": 3.0})
        exf_hit = exf.analyze({"src_ip": "10.0.0.5", "dst_ip": "45.155.205.99", "bytes_out": 5000000, "bytes_in": 10000, "timestamp": now})
        self.assertIsNotNone(exf_hit)

        # MITRE Mapping
        mapper = MITREAttackMapper()
        mapped = mapper.map_detection("c2_beaconing", 0.91, shap_features={"tls_entropy": 0.42}, attention_weights=[0.1, 0.8, 0.1])
        self.assertTrue(any(t["technique_id"] == "T1071.001" for t in mapped["techniques"]))
        self.assertEqual(mapped["explainability"]["attention_peak"]["packet_index"], 1)

    def test_06_entity_risk_engine_threat_intel_soar_siem(self) -> None:
        ti = ThreatIntelService({"local_blocklist_path": "configs/ndrConfigs/ioc_blocklist.json"})
        ti.start()
        enrich = ti.enrich_flow({
            "src_ip": "10.20.14.55",
            "dst_ip": "185.220.101.45",
            "tls_info": {"ja4": "t13d1516h2_8daaf6152771_e5627efa2ab1"},
        })
        self.assertTrue(enrich["ioc_hit"])
        self.assertGreaterEqual(len(enrich["matches"]), 2)

        engine = EntityRiskEngine({"ewma_alpha": 0.6, "detectors": {}})
        engine.start()
        now = time.time()
        for i in range(6):
            corr = engine.consume_prediction(
                flow={"flow_id": f"f-{i}", "src_ip": "10.20.14.55", "dst_ip": "185.220.101.45", "dst_port": 443, "protocol": "TCP", "timestamp": now + i * 2.0},
                threat_prediction={"threat_score": 0.92, "threat_class": "Malware", "confidence": 0.95, "shap_features": {"cipher_entropy": 0.81}},
            )
        self.assertGreater(corr["host_risk_score"], 75.0)
        narrative = engine.generate_incident_narrative("10.20.14.55")
        self.assertIn("10.20.14.55", narrative["narrative"])

        # SOAR + Smart PCAP Slicing
        pcap_dir = os.path.join(self.tmp_dir, "pcaps")
        soar = SOAREngine({
            "enabled": True,
            "auto_block_threshold": 85.0,
            "analyst_approval_threshold": 60.0,
            "dry_run": True,
            "pcap_slicing": {"enabled": True, "output_dir": pcap_dir},
        })
        soar.start()
        act = soar.evaluate_alert(
            {"alert_id": "alt-test-1", "src_ip": "10.20.14.55", "dst_ip": "185.220.101.45", "instant_risk": 92.0, "host_risk_level": "critical"},
            flow={"src_ip": "10.20.14.55", "dst_ip": "185.220.101.45", "src_port": 50000, "dst_port": 443},
        )
        self.assertIsNotNone(act)
        self.assertEqual(act.status, "executed")
        self.assertTrue(os.path.exists(act.pcap_path))
        with open(act.pcap_path, "rb") as fh:
            self.assertEqual(fh.read(4), b"\xd4\xc3\xb2\xa1")

        # Pending Approval flow
        pend = soar.evaluate_alert(
            {"alert_id": "alt-test-2", "src_ip": "10.20.14.77", "dst_ip": "1.2.3.4", "instant_risk": 70.0, "host_risk_level": "high"},
        )
        self.assertEqual(pend.status, "pending")
        approved = soar.approve_action(pend.action_id, analyst="lead", approve=True)
        self.assertEqual(approved.status, "approved")

        # SIEM Exporters
        cef_log = os.path.join(self.tmp_dir, "cef.log")
        siem = SIEMIntegrationService({
            "device_vendor": "EncryptedTrafficNDR",
            "device_product": "NDR-Platform",
            "device_version": "2.0.0",
            "exporters": {
                "cef": {"enabled": True, "transport": "file", "file_path": cef_log},
                "leef": {"enabled": True, "transport": "file", "file_path": os.path.join(self.tmp_dir, "leef.log")},
                "syslog": {"enabled": True, "transport": "file", "file_path": os.path.join(self.tmp_dir, "sys.log")},
            },
        })
        siem.start()
        res = siem.export_alert({"alert_id": "alt-1", "src_ip": "10.20.14.55", "dst_ip": "185.220.101.45", "dst_port": 443, "risk_score": 92.0, "severity": "critical", "threat_class": "Malware", "mitre_techniques": ["T1071.001"]})
        self.assertTrue(all(res.values()))
        self.assertIn("CEF:0|EncryptedTrafficNDR|", Path(cef_log).read_text(encoding="utf-8"))

    def test_07_market_gap_and_commercial_modules(self) -> None:
        # PQC & Crypto Posture Auditor
        auditor = CryptoPostureAuditor()
        res_vuln = auditor.audit_flow({
            "src_ip": "10.1.1.10",
            "protocol": "TCP",
            "dst_port": 443,
            "tls_info": {"tls_version": "TLSv1.0", "key_exchange": "RSA", "x509": {"subject": "cn=evil", "issuer": "cn=evil", "validity_days": 3}},
        })
        self.assertTrue(res_vuln["weak_tls"])
        self.assertIn("self_signed_certificate", res_vuln["cert_anomalies"])

        res_pqc = auditor.audit_flow({
            "src_ip": "10.1.1.20",
            "protocol": "UDP",
            "dst_port": 443,
            "tls_info": {"tls_version": "13", "key_exchange": "X25519MLKEM768", "quic": True, "ech": True},
        })
        self.assertTrue(res_pqc["pqc_compliant"])
        self.assertGreater(res_pqc["host_pqc_score"], res_vuln["host_pqc_score"])

        # Shadow AI Detector
        sai = ShadowAiDetector()
        hit = sai.analyze({
            "src_ip": "10.1.1.10",
            "dst_ip": "104.18.7.192",
            "dst_port": 443,
            "bytes_out": 32768,
            "tls_info": {"sni": "api.openai.com"},
            "packets": [{"size": 128, "direction": "server_to_client"} for _ in range(6)],
        })
        self.assertIsNotNone(hit)
        self.assertEqual(hit.detector_name, "shadow_ai_exfiltration")

        # Passive Identity + Noise Suppressor
        ident = AssetIdentityEngine()
        mapped = ident.ingest_event({"ip": "10.1.1.10", "username": "john.doe", "hostname": "ENG-01", "role": "Workstation"})
        self.assertEqual(mapped.username, "john.doe")

        ns = NoiseSuppressor()
        fb = ns.submit_feedback("10.1.1.10", "benign", analyst="lead")
        self.assertGreater(fb["threshold_offset"], 0)
        sup = ns.evaluate_suppression({"src_ip": "10.1.1.10", "dst_ip": "1.1.1.1"}, raw_risk_score=50.0)
        self.assertTrue(sup["suppressed"])

        # Multi-Tenant RBAC + Ed25519/HMAC License Manager
        tm = TenantManager()
        auth = tm.authenticate("alice.acme", "acme123")
        self.assertIsNotNone(auth)
        claims = tm.verify_jwt(auth["token"])
        self.assertEqual(claims["tenant_id"], "acme-corp")
        self.assertTrue(tm.has_permission(Role.TENANT_ADMIN.value, "sensors:manage"))
        self.assertFalse(tm.has_permission(Role.READ_ONLY_AUDITOR.value, "soar:execute"))

        lm = LicenseManager()
        ent = lm.issue_license("test-co", "Enterprise", max_sensors=5, max_gbps=10.0)
        self.assertTrue(lm.verify_license(ent))


if __name__ == "__main__":
    unittest.main(verbosity=2)
