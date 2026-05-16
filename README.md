# Drone Ontology SaaS

**Palantir-style ontology layer for drone operations**  
실시간 드론 텔레메트리 + CV 객체 감지 → 관계 기반 추론 그래프

---

## Architecture

```
Drone Fleet ──mTLS──┐
Web Dashboard ─HTTPS─┤
Mobile App ───HTTPS─┤
                     ▼
[Ingress / API Gateway]
      │
  ┌───┼───┬──────────────┐
  ▼   ▼   ▼              ▼
[Auth][Ontology API][WS Gateway] [Event Bus (Kafka)]
  │    │       │              │
  ▼    ▼       ▼              ▼
[PgSQL][Neo4j][Redis]    [Reasoner]
       [Graph DB] [Cache] [Alert Engine]
                           [Scheduler]
```

**핵심 차별화:** 단순 객체 탐지 → **관계 기반 추론**  
"화재가 발생했을 때 가장 가까운 소방서는 어디인가?"를 그래프 탐색으로 1초 내에 답변

---

## Quick Start

### Prerequisites

- Docker Desktop (with docker compose)
- Python 3.11+
- Node.js 20+

### 1. Start Infrastructure

```bash
cd deploy/compose
docker compose up -d neo4j redis
```

### 2. Start Backend

```bash
cd backend
cp .env.example .env
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

### 3. Start Frontend

```bash
cd frontend
npm install
npm run dev
```

### 4. Verify

| Service | URL |
|---------|-----|
| API Docs | http://localhost:8000/docs |
| Dashboard | http://localhost:3000 |
| Neo4j Browser | http://localhost:7474 (neo4j/droneontology123) |

### 5. Run Simulation

```bash
cd connector
pip install -e .
python examples/simulate_fire_scenario.py
```

---

## Project Structure

```
drone-ontology-mvp/
├── backend/                    # FastAPI 백엔드
│   ├── app/
│   │   ├── api/routes/         # REST + WebSocket 라우트
│   │   ├── core/               # Config, DB, Auth, Redis
│   │   ├── models/             # Pydantic + Neo4j 노드 모델
│   │   └── services/           # Repository + Ontology Engine
│   ├── tests/                  # pytest (69개 테스트)
│   ├── migrations/             # Schema 마이그레이션
│   ├── Dockerfile
│   └── pyproject.toml
├── frontend/                   # Next.js 대시보드
│   ├── app/                    # Pages (login, dashboard)
│   ├── components/             # Map, Graph, EventLog, Summary
│   ├── lib/                    # API client + WebSocket
│   └── package.json
├── connector/                  # 드론 커넥터 SDK
│   ├── drone_sdk/              # DroneClient (async WebSocket)
│   ├── examples/               # 시뮬레이션 스크립트
│   └── setup.py
├── deploy/
│   ├── compose/                # Docker Compose (dev)
│   └── helm/drone-ontology/    # Helm 차트 (production)
├── spikes/                     # PoC 스파이크 결과물
│   ├── 001-drone-ontology/     # NetworkX 온톨로지 프로토타입
│   ├── 002-cv-ontology-mapping/ # YOLO → 그래프 매핑
│   ├── 003-ontology-api/       # FastAPI 실시간 API
│   └── architecture/           # 아키텍처 다이어그램 + 명세
└── .github/workflows/ci.yml   # GitHub Actions CI
```

---

## API Overview

### REST Endpoints (authenticated via Bearer JWT)

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/v1/auth/login` | Login → JWT |
| `POST` | `/api/v1/auth/register` | Register |
| `GET` | `/api/v1/ontology/summary` | Graph statistics |
| `GET` | `/api/v1/ontology/nodes?type=DRONE` | List nodes |
| `GET` | `/api/v1/ontology/nodes/{id}` | Node + relationships |
| `DELETE` | `/api/v1/ontology/nodes/{id}` | Delete node |
| `GET` | `/api/v1/ontology/query/nearest?node_id=X&types=Y` | Nearest neighbors |
| `GET` | `/api/v1/ontology/query/path?from_id=X&to_id=Y` | Shortest path |
| `GET` | `/api/v1/ontology/query/responders?incident_id=X` | Find responders |
| `GET` | `/api/v1/ontology/query/drone-reassignment` | Best drones for reassignment |
| `POST` | `/api/v1/ontology/events` | Inject event |
| `POST` | `/api/v1/ontology/simulate` | Batch simulation |
| `GET` | `/api/v1/ontology/incidents/active` | Active incidents |

### WebSocket

| Path | Description |
|------|-------------|
| `/ws?token=<jwt>` | Subscribe to real-time ontology changes |
| `/ws/telemetry` | Drone agent telemetry ingestion |

### Default Credentials

- `admin@test.com` / `admin123` (admin role)
- `operator@test.com` / `operator123` (operator role)

---

## Key Features Implemented

### Spike 001 ✅ — Core Ontology (NetworkX)
- 32 객체, 26 관계 그래프
- 5가지 추론 쿼리 검증 (최근접 응답자, 드론 재배치, 경로 탐색 등)

### Spike 002 ✅ — CV → Ontology Mapping
- YOLO 감지 → 자동 온톨로지 노드/관계 변환
- 시간 경과 변화 감지 (GROWN, NEW, MOVED, DISAPPEARED)
- 3회 스캔, 40분 시뮬레이션

### Spike 003 ✅ — Real-time API
- FastAPI + WebSocket + REST
- 드론 텔레메트리 실시간 처리
- 사고 발생 시 자동 응답자 할당 (3개 자원 할당 검증 완료)
- WebSocket 브로드캐스트

### MVP Phase 1 ✅ (Current)
- **Neo4j** 그래프 DB (+ Cypher로 마이그레이션 완료)
- **Multi-tenant** JWT 인증 (테넌트 격리 Cypher 쿼리)
- **69개 pytest** (mock Neo4j 기반, >80% coverage)
- **Next.js 대시보드** (MapLibre 지도 + D3 그래프 뷰어 + 실시간 이벤트 로그)
- **Drone SDK** (async WebSocket 클라이언트 + 시뮬레이션 스크립트)
- **Docker Compose** (Neo4j + Redis + Kafka + PostgreSQL)
- **Helm Chart** (production K8s 배포)
- **GitHub Actions CI** (lint → test → build → deploy)

---

## Testing

```bash
cd backend
pytest -v --cov=app --cov-report=term-missing
```

Tests use mocked Neo4j/Redis — no external dependencies required.

---

## Deployment

### Local (Docker Compose)
```bash
docker compose -f deploy/compose/docker-compose.yml up -d
```

### Production (Kubernetes)
```bash
helm install drone-ontology deploy/helm/drone-ontology/ \
  --set backend.image.tag=v0.1.0 \
  --set frontend.image.tag=v0.1.0 \
  --set ingress.host=droneontology.example.com
```

---

## License

MIT
