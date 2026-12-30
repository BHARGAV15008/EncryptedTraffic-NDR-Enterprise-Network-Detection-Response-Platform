"""
Distributed NDR Sensor & Inference Worker Entrypoint.

Modes:
- sensor: Runs StreamingIngestionService (AF_PACKET / NetFlow / IPFIX -> Kafka / Redis Streams)
- worker: Runs StreamingConsumer -> NDRRuntime (JA4 -> ThreatIntel -> EntityScorer -> SOAR -> SIEM)
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api.soc_routes import ndr_runtime
from dataLoaders.streaming.streamingPipeline import StreamRegistry, StreamingConsumer, StreamingIngestionService
from utils.configLoader import ConfigLoader

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("NDRWorker")


def run_sensor() -> None:
    svc = StreamingIngestionService()
    svc.start()
    logger.info("NDR Edge Sensor running. Waiting for packets/NetFlow...")
    stop = False

    def _sig(*_args):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _sig)
    signal.signal(signal.SIGINT, _sig)
    while not stop:
        time.sleep(1.0)
    svc.stop()


def run_worker() -> None:
    cfg = ConfigLoader().loadConfig("ndrConfig", "ndrConfigs")
    broker_cfg = cfg.get("streaming", {}).get("broker", {})
    backend_name = os.getenv("STREAM_BACKEND", broker_cfg.get("backend", "redis_streams"))

    if backend_name == "kafka":
        k_cfg = broker_cfg.get("kafka", {})
        backend = StreamRegistry.create("kafka", bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", k_cfg.get("bootstrap_servers", "kafka:9092")))
        topic = k_cfg.get("topic_flows", "ndr.flows.raw")
        group = k_cfg.get("consumer_group", "ndr-inference-workers")
    elif backend_name == "redis_streams":
        r_cfg = broker_cfg.get("redis_streams", {})
        backend = StreamRegistry.create("redis_streams", url=os.getenv("REDIS_URL", r_cfg.get("url", "redis://redis:6379/0")))
        topic = r_cfg.get("stream_flows", "ndr:stream:flows")
        group = r_cfg.get("consumer_group", "ndr-inference-workers")
    else:
        backend = StreamRegistry.create("memory")
        topic = "ndr:stream:flows"
        group = "ndr-inference-workers"

    ndr_runtime.start()
    consumer = StreamingConsumer(
        backend=backend,
        topic=topic,
        group=group,
        consumer_name=os.getenv("HOSTNAME", "ndr-worker-1"),
    )

    def _handle_batch(flows):
        for flow in flows:
            ndr_runtime.process_flow_sync(flow)

    consumer.start_loop(_handle_batch, batch_size=128, block_ms=500)
    logger.info(f"NDR Inference Worker consuming from {backend_name}:{topic} (group={group})")

    stop = False

    def _sig(*_args):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _sig)
    signal.signal(signal.SIGINT, _sig)
    while not stop:
        time.sleep(1.0)

    consumer.stop()
    ndr_runtime.stop()
    backend.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="NDR Sensor / Inference Worker")
    parser.add_argument("--mode", choices=["sensor", "worker"], default="worker")
    args = parser.parse_args()
    if args.mode == "sensor":
        run_sensor()
    else:
        run_worker()
