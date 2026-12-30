# EncryptedTraffic NDR Platform - Production Docker Image
FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    gcc \
    g++ \
    libpcap-dev \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY encryptedTrafficIDS/requirements.txt /tmp/requirements.txt
RUN pip install --upgrade pip && \
    pip install -r /tmp/requirements.txt && \
    pip install confluent-kafka websockets

FROM python:3.11-slim AS production

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app"

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpcap0.8 \
    curl \
    tcpdump \
    nftables \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /opt/venv /opt/venv

RUN groupadd -r ndr && useradd -r -g ndr ndr
WORKDIR /app

COPY encryptedTrafficIDS/ /app/
RUN mkdir -p /app/logs /app/outputs/pcap_slices /app/models /app/cache && \
    chown -R ndr:ndr /app

USER ndr

HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

EXPOSE 8000 2055/udp 4739/udp

CMD ["uvicorn", "api.threat_detection_api:app", "--host", "0.0.0.0", "--port", "8000"]
