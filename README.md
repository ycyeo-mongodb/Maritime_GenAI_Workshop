# Maritime Knowledge Graph — MongoDB 10K Document Demo

A web demo showcasing MongoDB's `$graphLookup` for contract relationship analysis at scale. Generate 10,000 interconnected maritime documents, visualize the knowledge graph, and run impact analysis scenarios — all powered by MongoDB.

## What This Demonstrates

| Feature | MongoDB Capability | Result |
|---------|-------------------|--------|
| **10K document corpus** | Bulk insert + indexing | 2,500 voyages × 4 doc types |
| **Knowledge graph** | Document model with relationship arrays | 10,185 entities, 110K+ relationships |
| **Graph traversal** | `$graphLookup` aggregation | Multi-hop traversal in <800ms |
| **Impact analysis** | Graph + query pipeline | "Vessel flagged → 1,920 docs affected" in 574ms |
| **Port closure scenario** | Indexed queries | 652 affected docs, 48 vessels in 370ms |
| **Hybrid search** | `$vectorSearch` + Voyage AI | Semantic clause similarity (optional) |

## Architecture

```
┌──────────────────┐     ┌──────────────────┐     ┌──────────────────┐
│  Python Generator │────▶│  MongoDB Atlas    │────▶│  Web Dashboard   │
│  (10K documents)  │     │  $graphLookup     │     │  (vis-network)   │
│  (deterministic)  │     │  $vectorSearch    │     │  (FastAPI)       │
└──────────────────┘     └──────────────────┘     └──────────────────┘
```

**No LLM needed for generation** — entities and relationships are deterministic from templates. An LLM is only needed if you want to extract entities from new/custom documents.

## Quick Start

```bash
cd Maritime_GenAI_Workshop
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Copy .env.example and fill in your credentials
cp .env.example .env
# Edit .env with your MONGODB_URI, VOYAGE_API_KEY, and BEDROCK_API_URL

uvicorn app:app --reload --port 8000
```

Open http://localhost:8000, click **"Generate 10K Documents"**, then explore.

## Demo Scenarios

### 1. Vessel Flagged for Inspection
Select a vessel → system traverses the graph to find ALL related contracts (charter parties, bills of lading, insurance, letters of indemnity) across multiple voyages.
- **Example**: MV Pacific Voyager → **1,920 documents** affected

### 2. Port Closure
Select a port → find all shipments routing through it and the cascade of affected documents.
- **Example**: Singapore → **652 documents**, **48 vessels** affected

### 3. Company Clause Change
Select a company → if their indemnity terms change, which contracts need review?
- **Example**: Global Commodities Trading → **564 documents** directly affected

### 4. Insurance Coverage Trace
Select an insurer → trace multi-hop connections through the document graph.

## Data Model

### Documents Collection (10,000 docs)
```json
{
  "_id": "CP-2024-0042",
  "type": "charter_party",
  "vessel": "MV Pacific Voyager",
  "owner": "Pacific Maritime Holdings Ltd.",
  "charterer": "Global Commodities Trading Pte Ltd",
  "loading_port": "Singapore",
  "discharge_port": "Rotterdam",
  "related_documents": ["BL-2024-0042", "MI-2024-0042", "LOI-2024-0042"],
  "content": "Full document text..."
}
```

### Knowledge Graph Collection (10,185 entities)
```json
{
  "_id": "MV Pacific Voyager",
  "type": "Vessel",
  "source_documents": ["CP-2024-0042", "BL-2024-0042", ...],
  "relationships": [
    {"target": "Pacific Maritime Holdings Ltd.", "type": "OWNED_BY"},
    {"target": "Lloyd's Register", "type": "CLASSIFIED_BY"}
  ]
}
```

## Key MongoDB Feature: `$graphLookup`

```json
{
  "$graphLookup": {
    "from": "knowledge_graph",
    "startWith": "$relationships.target",
    "connectFromField": "relationships.target",
    "connectToField": "_id",
    "as": "connected",
    "maxDepth": 3,
    "depthField": "hops"
  }
}
```

## Do You Need Vector Embeddings?

| Approach | Needed? | What It Does |
|----------|---------|-------------|
| **Graph** (`$graphLookup`) | Core | Structural traversal — same party, same vessel, same clause references |
| **Vector** (`$vectorSearch`) | Optional | Semantic similarity — similar clauses even with different wording |
| **Hybrid** (both) | Recommended for production | Graph catches explicit links; vectors catch implicit similarity |

The demo includes optional Voyage AI embedding support for the hybrid path.

## Seed Data

- 50 vessels, 15 owners, 20 charterers, 25 consignees
- 10 insurers, 15 loading ports, 15 discharge ports, 12 cargo types
- 5 governing laws, 5 arbitration venues
- 2,500 voyages × 4 documents each = 10,000 documents
