"""
Next-Level Shadow AI & Unauthorized LLM Data Exfiltration Detector.

Detects unauthorized enterprise usage of external LLM/GenAI APIs and covert
HTTPS prompt/code/PII leakage by analyzing:
- Expanded GenAI provider SNI / DNS / endpoint signatures
- Encrypted SSE token-streaming cadence (large outbound prompt + bursty inbound chunks)
- Leak Classification: Source Code/Repo Upload | Bulk Document/PII | Interactive Prompt
- Dynamic per-provider policy (Approved Whitelist vs. Blocked) & per-provider telemetry
"""

from __future__ import annotations

import time
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set

from correlation.detectors import BaseBehavioralDetector, BehavioralDetection

GENAI_PROVIDERS: Dict[str, str] = {
    "api.openai.com": "OpenAI API",
    "chatgpt.com": "ChatGPT Web",
    "api.anthropic.com": "Anthropic Claude API",
    "claude.ai": "Claude Web",
    "generativelanguage.googleapis.com": "Google Gemini API",
    "aistudio.google.com": "Google AI Studio",
    "api.cohere.ai": "Cohere API",
    "api-inference.huggingface.co": "HuggingFace Inference",
    "api.mistral.ai": "Mistral AI",
    "api.groq.com": "Groq Cloud",
    "api.deepseek.com": "DeepSeek API",
    "api.perplexity.ai": "Perplexity AI",
    "bedrock-runtime": "AWS Bedrock",
    "openai.azure.com": "Azure OpenAI",
}


class ShadowAiDetector(BaseBehavioralDetector):
    """Next-level Shadow AI & LLM Data Leakage Detector with dynamic policy controls."""

    name = "shadow_ai_exfiltration"

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(config)
        self.approved_domains: Set[str] = set(self.config.get("approved_domains", []))
        self.blocked_domains: Set[str] = set(self.config.get("blocked_domains", []))
        self.min_prompt_bytes = int(self.config.get("min_prompt_bytes", 16384))
        self.events: List[Dict[str, Any]] = []
        self.provider_stats: Dict[str, Dict[str, Any]] = defaultdict(
            lambda: {"provider": "", "sessions": 0, "total_outbound_bytes": 0, "status": "unapproved"}
        )

    def set_domain_policy(self, domain: str, policy: str) -> Dict[str, Any]:
        dom = domain.strip().lower()
        if policy == "approve":
            self.approved_domains.add(dom)
            self.blocked_domains.discard(dom)
        elif policy == "block":
            self.blocked_domains.add(dom)
            self.approved_domains.discard(dom)
        else:
            self.approved_domains.discard(dom)
            self.blocked_domains.discard(dom)
        return {"domain": dom, "policy": policy, "approved_domains": sorted(self.approved_domains)}

    @staticmethod
    def _classify_leak_type(bytes_out: int, sse_chunks: int) -> str:
        if bytes_out >= 100_000:
            return "Source Code / Repo Upload"
        if bytes_out >= 16_384:
            return "Bulk Document / PII Prompt"
        if sse_chunks >= 5:
            return "Encrypted SSE Token Stream"
        return "Interactive GenAI Prompt"

    def analyze(self, flow: Dict[str, Any]) -> Optional[BehavioralDetection]:
        src_ip = flow.get("src_ip", "")
        dst_ip = flow.get("dst_ip", "")
        dst_port = int(flow.get("dst_port", 0) or 0)
        ts = float(flow.get("timestamp") or time.time())
        tls_info = flow.get("tls_info") or {}
        meta = flow.get("metadata") or {}

        sni = str(tls_info.get("sni") or meta.get("dns_query") or "").lower()
        bytes_out = int(flow.get("bytes_out", 0) or 0)
        pkts = flow.get("packets") or []

        if sni and any(app in sni for app in self.approved_domains):
            return None

        matched_key = next((d for d in GENAI_PROVIDERS if d in sni), None)
        provider_label = GENAI_PROVIDERS[matched_key] if matched_key else "Unknown Encrypted LLM (SSE Cadence)"

        c2s_bytes = sum(int(p.get("size", 0)) for p in pkts if p.get("direction") == "client_to_server")
        eff_out = max(bytes_out, c2s_bytes)
        s2c_pkts = [int(p.get("size", 0)) for p in pkts if p.get("direction") == "server_to_client"]
        sse_cadence = (
            dst_port == 443
            and eff_out >= self.min_prompt_bytes
            and len(s2c_pkts) >= 5
            and all(40 <= sz <= 512 for sz in s2c_pkts)
        )

        if matched_key or sse_cadence:
            leak_type = self._classify_leak_type(eff_out, len(s2c_pkts))
            is_blocked = bool(sni and any(b in sni for b in self.blocked_domains))
            conf = 0.96 if is_blocked else (0.94 if (matched_key and eff_out >= self.min_prompt_bytes) else (0.86 if matched_key else 0.78))
            sev = "critical" if (eff_out >= 100_000 or is_blocked) else ("high" if eff_out >= self.min_prompt_bytes else "medium")

            p_key = sni or "encrypted-sse-llm"
            st = self.provider_stats[p_key]
            st["provider"] = provider_label
            st["sessions"] += 1
            st["total_outbound_bytes"] += eff_out
            st["status"] = "blocked" if is_blocked else "unapproved"

            det = BehavioralDetection(
                detector_name=self.name,
                threat_label="Exfiltration",
                src_ip=src_ip,
                dst_ip=dst_ip,
                confidence=conf,
                severity=sev,
                evidence={
                    "provider_sni": p_key,
                    "provider_name": provider_label,
                    "leak_classification": leak_type,
                    "matched_genai_domain": matched_key or "sse_token_cadence",
                    "outbound_prompt_bytes": eff_out,
                    "inbound_sse_chunks": len(s2c_pkts),
                    "policy_status": st["status"],
                },
                timestamp=ts,
            )
            self.events.insert(0, det.to_dict())
            self.events = self.events[:200]
            return det
        return None

    def get_summary(self) -> Dict[str, Any]:
        return {
            "total_events": len(self.events),
            "approved_domains": sorted(self.approved_domains),
            "blocked_domains": sorted(self.blocked_domains),
            "providers": list(self.provider_stats.values()),
            "events": self.events,
        }
