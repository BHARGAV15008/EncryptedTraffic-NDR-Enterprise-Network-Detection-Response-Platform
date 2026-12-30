FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH="/app"

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpcap0.8 \
    iptables \
    nftables \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir psutil pyyaml

WORKDIR /app
COPY encryptedTrafficIDS/sensor /app/sensor
COPY encryptedTrafficIDS/dataLoaders/streaming /app/dataLoaders/streaming
COPY encryptedTrafficIDS/features/featureEngineering/ja_fingerprinter.py /app/features/featureEngineering/ja_fingerprinter.py
COPY encryptedTrafficIDS/response /app/response
COPY encryptedTrafficIDS/services/baseService.py /app/services/baseService.py
COPY encryptedTrafficIDS/utils/configLoader.py /app/utils/configLoader.py

RUN mkdir -p /app/sensor_pcaps

ENTRYPOINT ["python", "sensor/agent.py"]
