CHILINGO_TOKEN ?= dev
IMAGE ?= chilingo:latest

.PHONY: dev-api dev-web build-web test migrate docker-build docker-run docker

# 開発: API (8094) と Vite (5173) を別々に起動する. Vite は /api を 8094 に中継する
dev-api:
	CHILINGO_TOKEN=$(CHILINGO_TOKEN) uv run uvicorn --factory chilingo.app:create_app --reload --port 8094

dev-web:
	cd frontend && npm install && npm run dev

build-web:
	cd frontend && npm ci && npm run build

test:
	uv run pytest -q

# v1 の Dropbox の単語帳を ./data/chilingo.db に取り込む
migrate:
	uv run python -m chilingo.migrate

docker-build:
	docker build -t $(IMAGE) .

docker-run:
	docker run -d --name chilingo --restart unless-stopped \
		-p 8094:8094 \
		-e CHILINGO_TOKEN=$(CHILINGO_TOKEN) \
		$(if $(XAI_API_KEY),-e XAI_API_KEY=$(XAI_API_KEY)) \
		-v chilingo-data:/data \
		$(IMAGE)

build: docker-build

docker: docker-build docker-run
