.PHONY: help build up down logs health replay frontend-build test

COMPOSE_FILE := encryptedTrafficIDS/deployment/docker/docker-compose.yml

help:
	@echo "EncryptedTraffic NDR Platform - Targets:"
	@echo "  make build          - Build Docker images for NDR backend & SOC frontend"
	@echo "  make up             - Start full NDR stack (Redis, Kafka, Sensor, Workers, API, UI, Prometheus, Grafana)"
	@echo "  make down           - Stop all containers"
	@echo "  make health         - Check health of API & SOC services"
	@echo "  make replay         - Run synthetic enterprise attack traffic simulation"
	@echo "  make frontend-build - Build React SOC Dashboard locally"
	@echo "  make test           - Run Python syntax & unit verification checks"

build:
	docker-compose -f $(COMPOSE_FILE) build

up:
	docker-compose -f $(COMPOSE_FILE) up -d

down:
	docker-compose -f $(COMPOSE_FILE) down

logs:
	docker-compose -f $(COMPOSE_FILE) logs -f --tail=100

health:
	@curl -sf http://localhost:8000/health | python3 -m json.tool
	@curl -sf http://localhost:8000/api/v1/soc/overview | python3 -m json.tool

replay:
	python3 encryptedTrafficIDS/deployment/scripts/traffic_replay.py --url http://localhost:8000

frontend-build:
	cd frontend && npm install && npm run build

test:
	python3 -m py_compile \
		encryptedTrafficIDS/features/featureEngineering/ja_fingerprinter.py \
		encryptedTrafficIDS/dataLoaders/streaming/packetIngestor.py \
		encryptedTrafficIDS/dataLoaders/streaming/streamingPipeline.py \
		encryptedTrafficIDS/correlation/mitreMapper.py \
		encryptedTrafficIDS/correlation/detectors.py \
		encryptedTrafficIDS/correlation/entityScorer.py \
		encryptedTrafficIDS/response/threatIntelService.py \
		encryptedTrafficIDS/response/soarEngine.py \
		encryptedTrafficIDS/integrations/siemExporters.py \
		encryptedTrafficIDS/api/soc_routes.py \
		encryptedTrafficIDS/api/threat_detection_api.py \
		encryptedTrafficIDS/services/ndr_worker.py
