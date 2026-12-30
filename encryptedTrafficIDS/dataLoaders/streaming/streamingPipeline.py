"""
Distributed Streaming Pipeline (Kafka / Redis Streams) for Enterprise NDR.

Allows lightweight edge sensors to stream extracted flow metadata horizontally
to central ML inference workers using Apache Kafka or Redis Streams, following
the Service & Registry pattern and configured via configs/ndrConfigs/ndrConfig.yaml.
"""

from __future__ import annotations

import abc
import json
import logging
import queue
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Type

from services.baseService import BaseService
from utils.configLoader import ConfigLoader
from dataLoaders.streaming.packetIngestor import (
    AFPacketCollector,
    FlowAggregator,
    NetFlowIPFIXCollector,
    RawPacketRingBuffer,
)

logger = logging.getLogger(__name__)


class BaseStreamBackend(abc.ABC):
    """Abstract message broker backend for distributed flow streaming."""

    @abc.abstractmethod
    def publish(self, stream_name: str, payload: Dict[str, Any], key: Optional[str] = None) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def consume(
        self,
        stream_name: str,
        group: str,
        consumer_name: str,
        batch_size: int = 128,
        block_ms: int = 500,
    ) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def close(self) -> None:
        pass


class InMemoryStreamBackend(BaseStreamBackend):
    """Thread-safe in-memory queue backend for local testing and fallback."""

    def __init__(self, maxsize: int = 50000) -> None:
        self._queues: Dict[str, queue.Queue] = {}
        self._maxsize = maxsize
        self._lock = threading.Lock()

    def _get_queue(self, name: str) -> queue.Queue:
        with self._lock:
            if name not in self._queues:
                self._queues[name] = queue.Queue(maxsize=self._maxsize)
            return self._queues[name]

    def publish(self, stream_name: str, payload: Dict[str, Any], key: Optional[str] = None) -> bool:
        q = self._get_queue(stream_name)
        try:
            q.put_nowait(payload)
            return True
        except queue.Full:
            return False

    def consume(
        self,
        stream_name: str,
        group: str,
        consumer_name: str,
        batch_size: int = 128,
        block_ms: int = 500,
    ) -> List[Dict[str, Any]]:
        q = self._get_queue(stream_name)
        items: List[Dict[str, Any]] = []
        timeout = max(0.01, block_ms / 1000.0)
        try:
            items.append(q.get(timeout=timeout))
            while len(items) < batch_size:
                items.append(q.get_nowait())
        except queue.Empty:
            pass
        return items


class RedisStreamBackend(BaseStreamBackend):
    """Redis Streams (XADD / XREADGROUP) backend for horizontal worker scaling."""

    def __init__(self, url: str = "redis://redis:6379/0", max_len: int = 100000) -> None:
        import redis

        self.client = redis.Redis.from_url(url, decode_responses=True)
        self.max_len = max_len
        self._ensured_groups: set = set()

    def _ensure_group(self, stream_name: str, group: str) -> None:
        key = (stream_name, group)
        if key in self._ensured_groups:
            return
        try:
            self.client.xgroup_create(stream_name, group, id="0", mkstream=True)
        except Exception as exc:
            if "BUSYGROUP" not in str(exc):
                raise
        self._ensured_groups.add(key)

    def publish(self, stream_name: str, payload: Dict[str, Any], key: Optional[str] = None) -> bool:
        self.client.xadd(
            stream_name,
            {"data": json.dumps(payload, default=str), "key": key or ""},
            maxlen=self.max_len,
            approximate=True,
        )
        return True

    def consume(
        self,
        stream_name: str,
        group: str,
        consumer_name: str,
        batch_size: int = 128,
        block_ms: int = 500,
    ) -> List[Dict[str, Any]]:
        self._ensure_group(stream_name, group)
        resp = self.client.xreadgroup(
            groupname=group,
            consumername=consumer_name,
            streams={stream_name: ">"},
            count=batch_size,
            block=block_ms,
        )
        results: List[Dict[str, Any]] = []
        if not resp:
            return results
        for _, messages in resp:
            ack_ids = []
            for msg_id, fields in messages:
                ack_ids.append(msg_id)
                raw = fields.get("data")
                if raw:
                    results.append(json.loads(raw))
            if ack_ids:
                self.client.xack(stream_name, group, *ack_ids)
        return results

    def close(self) -> None:
        try:
            self.client.close()
        except Exception:
            pass


class KafkaStreamBackend(BaseStreamBackend):
    """Apache Kafka producer/consumer backend (confluent_kafka or kafka-python)."""

    def __init__(
        self,
        bootstrap_servers: str = "kafka:9092",
        compression_type: str = "lz4",
        linger_ms: int = 10,
    ) -> None:
        self.bootstrap_servers = bootstrap_servers
        self.compression_type = compression_type
        self.linger_ms = linger_ms
        self._producer = None
        self._consumer = None
        self._driver = self._detect_driver()

    @staticmethod
    def _detect_driver() -> str:
        try:
            import confluent_kafka  # noqa: F401
            return "confluent"
        except ImportError:
            try:
                import kafka  # noqa: F401
                return "kafka_python"
            except ImportError as exc:
                raise ImportError("Neither confluent-kafka nor kafka-python is installed") from exc

    def _get_producer(self) -> Any:
        if self._producer is not None:
            return self._producer
        if self._driver == "confluent":
            from confluent_kafka import Producer
            self._producer = Producer({
                "bootstrap.servers": self.bootstrap_servers,
                "compression.type": self.compression_type,
                "linger.ms": self.linger_ms,
            })
        else:
            from kafka import KafkaProducer
            self._producer = KafkaProducer(
                bootstrap_servers=self.bootstrap_servers.split(","),
                value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
                linger_ms=self.linger_ms,
            )
        return self._producer

    def publish(self, stream_name: str, payload: Dict[str, Any], key: Optional[str] = None) -> bool:
        prod = self._get_producer()
        if self._driver == "confluent":
            prod.produce(
                topic=stream_name,
                key=key.encode("utf-8") if key else None,
                value=json.dumps(payload, default=str).encode("utf-8"),
            )
            prod.poll(0)
        else:
            prod.send(stream_name, value=payload, key=key.encode("utf-8") if key else None)
        return True

    def consume(
        self,
        stream_name: str,
        group: str,
        consumer_name: str,
        batch_size: int = 128,
        block_ms: int = 500,
    ) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        if self._driver == "confluent":
            from confluent_kafka import Consumer
            if self._consumer is None:
                self._consumer = Consumer({
                    "bootstrap.servers": self.bootstrap_servers,
                    "group.id": group,
                    "client.id": consumer_name,
                    "auto.offset.reset": "latest",
                })
                self._consumer.subscribe([stream_name])
            msgs = self._consumer.consume(num_messages=batch_size, timeout=block_ms / 1000.0)
            for m in msgs:
                if m is not None and not m.error():
                    results.append(json.loads(m.value().decode("utf-8")))
        else:
            from kafka import KafkaConsumer
            if self._consumer is None:
                self._consumer = KafkaConsumer(
                    stream_name,
                    bootstrap_servers=self.bootstrap_servers.split(","),
                    group_id=group,
                    client_id=consumer_name,
                    auto_offset_reset="latest",
                    value_deserializer=lambda m: json.loads(m.decode("utf-8")),
                )
            records = self._consumer.poll(timeout_ms=block_ms, max_records=batch_size)
            for _, msgs in records.items():
                for m in msgs:
                    results.append(m.value)
        return results

    def close(self) -> None:
        if self._producer and self._driver == "confluent":
            self._producer.flush(2.0)
        if self._consumer:
            self._consumer.close()


class StreamRegistry:
    """Registry for streaming broker backends."""

    _backends: Dict[str, Type[BaseStreamBackend]] = {
        "memory": InMemoryStreamBackend,
        "redis_streams": RedisStreamBackend,
        "kafka": KafkaStreamBackend,
    }

    @classmethod
    def register(cls, name: str, backend_cls: Type[BaseStreamBackend]) -> None:
        cls._backends[name.lower()] = backend_cls

    @classmethod
    def list_available(cls) -> List[str]:
        return sorted(cls._backends.keys())

    @classmethod
    def create(cls, name: str, **kwargs: Any) -> BaseStreamBackend:
        key = name.lower()
        if key not in cls._backends:
            raise ValueError(f"Unknown stream backend '{name}'. Available: {cls.list_available()}")
        return cls._backends[key](**kwargs)


class StreamingProducer:
    """Edge sensor producer publishing extracted flow metadata to the broker."""

    def __init__(self, backend: BaseStreamBackend, topic: str = "ndr:stream:flows") -> None:
        self.backend = backend
        self.topic = topic
        self.published_count = 0

    def send_flow(self, flow: Dict[str, Any]) -> bool:
        key = f"{flow.get('src_ip', '')}->{flow.get('dst_ip', '')}"
        ok = self.backend.publish(self.topic, flow, key=key)
        if ok:
            self.published_count += 1
        return ok


class StreamingConsumer:
    """Horizontal worker consumer reading flow batches and invoking an inference callback."""

    def __init__(
        self,
        backend: BaseStreamBackend,
        topic: str = "ndr:stream:flows",
        group: str = "ndr-inference-workers",
        consumer_name: str = "worker-1",
    ) -> None:
        self.backend = backend
        self.topic = topic
        self.group = group
        self.consumer_name = consumer_name
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self.consumed_count = 0

    def poll_batch(self, batch_size: int = 128, block_ms: int = 500) -> List[Dict[str, Any]]:
        batch = self.backend.consume(
            stream_name=self.topic,
            group=self.group,
            consumer_name=self.consumer_name,
            batch_size=batch_size,
            block_ms=block_ms,
        )
        self.consumed_count += len(batch)
        return batch

    def start_loop(
        self,
        handler: Callable[[List[Dict[str, Any]]], None],
        batch_size: int = 128,
        block_ms: int = 500,
    ) -> None:
        if self._running:
            return
        self._running = True

        def _loop() -> None:
            while self._running:
                try:
                    batch = self.poll_batch(batch_size=batch_size, block_ms=block_ms)
                    if batch:
                        handler(batch)
                except Exception as exc:
                    logger.error(f"Stream consumer error: {exc}")
                    time.sleep(0.5)

        self._thread = threading.Thread(target=_loop, daemon=True, name=f"StreamConsumer-{self.consumer_name}")
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)


class StreamingIngestionService(BaseService):
    """
    Unified High-Throughput Streaming Ingestion Service.
    Combines AF_PACKET / NetFlow / IPFIX capture with Kafka / Redis Streams publishing
    and retains raw packets in RawPacketRingBuffer for Smart PCAP Slicing.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        if config is None:
            try:
                config = ConfigLoader().loadConfig("ndrConfig", "ndrConfigs").get("streaming", {})
            except Exception:
                config = {}
        super().__init__("StreamingIngestionService", config)
        self.packet_ring = RawPacketRingBuffer(max_packets=100000)
        self.backend: Optional[BaseStreamBackend] = None
        self.producer: Optional[StreamingProducer] = None
        self.aggregator: Optional[FlowAggregator] = None
        self.af_collector: Optional[AFPacketCollector] = None
        self.netflow_collector: Optional[NetFlowIPFIXCollector] = None

    def _build_backend(self) -> BaseStreamBackend:
        broker_cfg = self.config.get("broker", {})
        backend_name = broker_cfg.get("backend", "memory")
        try:
            if backend_name == "kafka":
                k_cfg = broker_cfg.get("kafka", {})
                return StreamRegistry.create(
                    "kafka",
                    bootstrap_servers=k_cfg.get("bootstrap_servers", "kafka:9092"),
                    compression_type=k_cfg.get("compression_type", "lz4"),
                    linger_ms=k_cfg.get("linger_ms", 10),
                )
            if backend_name == "redis_streams":
                r_cfg = broker_cfg.get("redis_streams", {})
                return StreamRegistry.create(
                    "redis_streams",
                    url=r_cfg.get("url", "redis://redis:6379/0"),
                    max_len=r_cfg.get("max_len", 100000),
                )
        except Exception as exc:
            self.logger.warning(f"Falling back to in-memory stream backend ({exc})")
        return StreamRegistry.create("memory")

    def _onStart(self) -> None:
        self.backend = self._build_backend()
        broker_cfg = self.config.get("broker", {})
        backend_name = broker_cfg.get("backend", "memory")
        topic = (
            broker_cfg.get("kafka", {}).get("topic_flows", "ndr.flows.raw")
            if backend_name == "kafka"
            else broker_cfg.get("redis_streams", {}).get("stream_flows", "ndr:stream:flows")
        )
        self.producer = StreamingProducer(self.backend, topic=topic)

        ing_cfg = self.config.get("ingestor", {})
        self.aggregator = FlowAggregator(
            flow_timeout=float(ing_cfg.get("flow_timeout_seconds", 30)),
            idle_timeout=float(ing_cfg.get("idle_timeout_seconds", 10)),
            on_flow_ready=self.producer.send_flow,
        )

        mode = ing_cfg.get("mode", "af_packet")
        if mode == "af_packet":
            self.af_collector = AFPacketCollector(
                interface=ing_cfg.get("interface", "eth0"),
                ring_buffer_mb=int(ing_cfg.get("ring_buffer_mb", 128)),
                snaplen=int(ing_cfg.get("snaplen", 2048)),
                aggregator=self.aggregator,
                packet_ring=self.packet_ring,
            )
            self.af_collector.start()

        if mode in ("netflow", "ipfix", "af_packet"):
            self.netflow_collector = NetFlowIPFIXCollector(
                host=ing_cfg.get("netflow_listen_host", "0.0.0.0"),
                port=int(ing_cfg.get("netflow_listen_port", 2055)),
                on_flow_ready=self.producer.send_flow,
            )
            try:
                self.netflow_collector.start()
            except OSError as exc:
                self.logger.warning(f"NetFlow collector could not bind port: {exc}")

    def _onStop(self) -> None:
        if self.af_collector:
            self.af_collector.stop()
        if self.netflow_collector:
            self.netflow_collector.stop()
        if self.aggregator:
            self.aggregator.flush_expired()
        if self.backend:
            self.backend.close()

    def process(self, data: Dict[str, Any]) -> bool:
        if not self.producer:
            return False
        return self.producer.send_flow(data)

    def _getHealthDetails(self) -> Dict[str, Any]:
        return {
            "packets_buffered": len(self.packet_ring),
            "flows_published": self.producer.published_count if self.producer else 0,
            "netflow_records": self.netflow_collector.records_parsed if self.netflow_collector else 0,
        }
