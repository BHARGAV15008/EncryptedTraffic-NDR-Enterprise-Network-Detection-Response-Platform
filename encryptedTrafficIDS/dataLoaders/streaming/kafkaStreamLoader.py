"""
Kafka / Redis Streams Micro-Batch Loader for EnterpriseInferenceRouter.

Ingests live flow metadata from distributed edge sensors (NetFlow/IPFIX/AF_PACKET)
and feeds micro-batches into EnterpriseInferenceRouter -> EntityRiskEngine.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Optional

from dataLoaders.streaming.streamingPipeline import (
    BaseStreamBackend,
    StreamRegistry,
    StreamingConsumer,
    StreamingProducer,
)
from pipelines.enterpriseInferenceRouter import EnterpriseInferenceRouter
from utils.configLoader import ConfigLoader

logger = logging.getLogger(__name__)


class KafkaStreamLoader:
    """Micro-batch streaming loader bridging Kafka/Redis Streams and EnterpriseInferenceRouter."""

    def __init__(
        self,
        backend_name: Optional[str] = None,
        router: Optional[EnterpriseInferenceRouter] = None,
        consumer_name: str = "ndr-router-worker-1",
    ) -> None:
        try:
            cfg = ConfigLoader().loadConfig("ndrConfig", "ndrConfigs").get("streaming", {}).get("broker", {})
        except Exception:
            cfg = {}
        self.backend_name = (backend_name or cfg.get("backend", "redis_streams")).lower()
        self.backend: BaseStreamBackend = self._init_backend(cfg)
        self.topic = (
            cfg.get("kafka", {}).get("topic_flows", "ndr.flows.raw")
            if self.backend_name == "kafka"
            else cfg.get("redis_streams", {}).get("stream_flows", "ndr:stream:flows")
        )
        self.group = (
            cfg.get("kafka", {}).get("consumer_group", "ndr-inference-workers")
            if self.backend_name == "kafka"
            else cfg.get("redis_streams", {}).get("consumer_group", "ndr-inference-workers")
        )
        self.producer = StreamingProducer(self.backend, topic=self.topic)
        self.consumer = StreamingConsumer(
            self.backend, topic=self.topic, group=self.group, consumer_name=consumer_name
        )
        self.router = router or EnterpriseInferenceRouter()

    def _init_backend(self, cfg: Dict[str, Any]) -> BaseStreamBackend:
        try:
            if self.backend_name == "kafka":
                k = cfg.get("kafka", {})
                return StreamRegistry.create(
                    "kafka",
                    bootstrap_servers=k.get("bootstrap_servers", "kafka:9092"),
                    compression_type=k.get("compression_type", "lz4"),
                )
            if self.backend_name == "redis_streams":
                r = cfg.get("redis_streams", {})
                return StreamRegistry.create("redis_streams", url=r.get("url", "redis://redis:6379/0"))
        except Exception as exc:
            logger.warning(f"Stream backend fallback to memory ({exc})")
        return StreamRegistry.create("memory")

    def publish_flow(self, flow: Dict[str, Any]) -> bool:
        return self.producer.send_flow(flow)

    def start(
        self,
        on_predictions: Optional[Callable[[List[Dict[str, Any]], List[Dict[str, Any]]], None]] = None,
        batch_size: int = 64,
        block_ms: int = 500,
    ) -> None:
        self.router.start()

        def _handle(batch: List[Dict[str, Any]]) -> None:
            preds = self.router.route_batch(batch)
            if on_predictions:
                on_predictions(batch, preds)

        self.consumer.start_loop(_handle, batch_size=batch_size, block_ms=block_ms)

    def stop(self) -> None:
        self.consumer.stop()
        self.router.stop()
        self.backend.close()
