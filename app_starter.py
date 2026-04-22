"""
Maritime Knowledge Graph Workshop — Starter Template (Developer Track)
=====================================================================
This is a skeleton FastAPI application. You will fill in the TODOs
as you progress through each workshop module.

Run with:  uvicorn app_starter:app --reload --port 8000
"""
import os
import time
import json
import uuid
import requests
from contextlib import asynccontextmanager
from typing import Optional, Annotated
from operator import add

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()

MONGODB_URI = os.environ.get("MONGODB_URI", "")
VOYAGE_API_KEY = os.environ.get("VOYAGE_API_KEY", "")
BEDROCK_API_URL = os.environ.get("BEDROCK_API_URL", "")
DB_NAME = "maritime_demo"
DOCS_COL = "documents"
GRAPH_COL = "knowledge_graph"
PARA_VEC_COL = "paragraph_vectors"

mongo_client: MongoClient = None
db = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global mongo_client, db
    mongo_client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=5000)
    db = mongo_client[DB_NAME]
    try:
        mongo_client.admin.command("ping")
        print(f"Connected to MongoDB — database: {DB_NAME}")
    except Exception as e:
        print(f"MongoDB connection failed: {e}")
    yield
    if mongo_client:
        mongo_client.close()


app = FastAPI(title="Maritime Knowledge Graph Workshop", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://localhost(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def serve_index():
    return FileResponse("templates/index.html")


@app.get("/api/status")
async def status():
    try:
        mongo_client.admin.command("ping")
        doc_count = db[DOCS_COL].estimated_document_count()
        graph_count = db[GRAPH_COL].estimated_document_count()
        return {
            "mongodb": True,
            "voyage_ai": bool(VOYAGE_API_KEY),
            "documents": doc_count,
            "graph_entities": graph_count,
            "database": DB_NAME,
        }
    except Exception as e:
        return {"mongodb": False, "voyage_ai": bool(VOYAGE_API_KEY), "error": str(e)}


# ─── MODULE 1: Data Generation (already provided) ───────────────────────────

from generator import generate_all

@app.post("/api/generate")
async def generate_data():
    try:
        stats = generate_all(db, num_voyages=2500)
        return {"status": "success", **stats}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── MODULE 2: Graph Queries ────────────────────────────────────────────────

@app.get("/api/stats")
async def get_stats():
    """TODO: Build aggregation pipeline for dataset statistics.

    Hints:
    - Use $group to count documents by type
    - Use $size with $ifNull for relationship counts
    - Return doc_types, entity_types, relationship stats, top_connected entities
    """
    raise HTTPException(status_code=501, detail="Not implemented yet — complete Module 2!")


@app.get("/api/graph/overview")
async def graph_overview(sample_size: int = 300):
    """TODO: Return entity subgraph for visualization.

    Hints:
    - Query the knowledge_graph collection for non-Document entity types
    - Build nodes[] and edges[] arrays from entity relationships
    - Limit to sample_size entities
    """
    raise HTTPException(status_code=501, detail="Not implemented yet — complete Module 2!")


@app.get("/api/graph/entity/{entity_name}")
async def graph_entity_lookup(entity_name: str, depth: int = 2):
    """TODO: Implement two-phase graph exploration.

    Phase 1: Find co-occurring entities via shared source_documents
    Phase 2: Use $graphLookup for multi-hop traversal

    Hints:
    - Look up the root entity first
    - Find entities sharing source_documents with the root
    - Run $graphLookup pipeline with connectFromField "relationships.target"
    """
    raise HTTPException(status_code=501, detail="Not implemented yet — complete Module 2!")


@app.get("/api/graph/search")
async def graph_search(q: str, limit: int = 20):
    """TODO: Search entities by name using regex.

    Hints:
    - Use $regex with $options: "i" for case-insensitive search on _id field
    """
    raise HTTPException(status_code=501, detail="Not implemented yet — complete Module 2!")


# ─── MODULE 3: Atlas Search & Vector Search ──────────────────────────────────

VOYAGE_ENDPOINT = "https://ai.mongodb.com/v1/embeddings"
VOYAGE_MODEL = "voyage-4-large"
VOYAGE_DIMENSIONS = 1024


def _voyage_embed(texts: list[str], retries: int = 3) -> list[list[float]]:
    """Call Voyage AI to generate embeddings — provided for you."""
    for attempt in range(retries):
        resp = requests.post(
            VOYAGE_ENDPOINT,
            headers={"Authorization": f"Bearer {VOYAGE_API_KEY}", "Content-Type": "application/json"},
            json={"input": texts, "model": VOYAGE_MODEL},
            timeout=60,
        )
        if resp.status_code == 429:
            wait = min(2 ** attempt * 2, 30)
            time.sleep(wait)
            continue
        resp.raise_for_status()
        return [item["embedding"] for item in resp.json()["data"]]
    resp.raise_for_status()
    return []


def _voyage_embed_single(text: str) -> list[float]:
    return _voyage_embed([text])[0]


@app.post("/api/vector/embed-paragraphs")
async def embed_paragraphs(doc_limit: int = Query(default=10000)):
    """TODO: Embed document paragraphs and store in paragraph_vectors collection.

    Steps:
    1. Read documents from DOCS_COL
    2. Split each document's content by "\\n\\n" into paragraphs
    3. Batch-embed paragraphs using _voyage_embed()
    4. Insert records with embedding, document_id, paragraph_index, text, etc.
    5. Create a vector search index named "para_vector_index"
    """
    raise HTTPException(status_code=501, detail="Not implemented yet — complete Module 3!")


def _vector_search_paragraphs(query_text: str, exclude_doc_id: str, limit: int = 20) -> list:
    """TODO: Implement $vectorSearch to find similar paragraphs.

    Hints:
    - Embed query_text using _voyage_embed_single()
    - Run $vectorSearch on PARA_VEC_COL with index "para_vector_index"
    - Filter out paragraphs from exclude_doc_id
    - Only return results with score > 0.75
    """
    return []


# ─── MODULE 4: Paragraph Impact Analysis ─────────────────────────────────────

@app.post("/api/paragraph-impact")
async def paragraph_impact():
    """TODO: Combine graph-based and vector-based matching.

    This is the core feature — given a paragraph from one document,
    find related paragraphs across the entire corpus using:
    1. Graph/keyword matching (entities, references, legal terms)
    2. Vector search (semantic similarity)

    See the workshop guide for detailed instructions.
    """
    raise HTTPException(status_code=501, detail="Not implemented yet — complete Module 4!")


# ─── MODULE 5: LangGraph AI Agent ───────────────────────────────────────────

@app.post("/api/agent/analyze")
async def agent_analyze():
    """TODO: Build a LangGraph agent for AI-powered contract analysis.

    Steps:
    1. Define AgentState TypedDict with messages, context, analysis
    2. Create gather_context node — extracts structured context
    3. Create analyze_impact node — calls Bedrock Claude via BEDROCK_API_URL
    4. Build StateGraph: START -> gather_context -> analyze_impact -> END
    5. Compile with MongoDBSaver checkpointer
    6. Invoke with the paragraph data and return the analysis
    """
    raise HTTPException(status_code=501, detail="Not implemented yet — complete Module 5!")


# ─── Utility routes (provided) ───────────────────────────────────────────────

@app.get("/api/documents")
async def list_documents(
    doc_type: Optional[str] = None,
    vessel: Optional[str] = None,
    party: Optional[str] = None,
    port: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
):
    query = {}
    if doc_type:
        query["type"] = doc_type
    if vessel:
        query["vessel"] = {"$regex": vessel, "$options": "i"}
    if party:
        query["$or"] = [
            {"owner": {"$regex": party, "$options": "i"}},
            {"charterer": {"$regex": party, "$options": "i"}},
            {"consignee": {"$regex": party, "$options": "i"}},
            {"carrier": {"$regex": party, "$options": "i"}},
            {"assured": {"$regex": party, "$options": "i"}},
            {"from_party": {"$regex": party, "$options": "i"}},
            {"to_party": {"$regex": party, "$options": "i"}},
        ]
    if port:
        query["$or"] = [
            {"loading_port": {"$regex": port, "$options": "i"}},
            {"discharge_port": {"$regex": port, "$options": "i"}},
        ]

    skip = (page - 1) * limit
    t0 = time.time()
    total = db[DOCS_COL].count_documents(query)
    docs = list(db[DOCS_COL].find(query, {"content": 0}).sort("_id", 1).skip(skip).limit(limit))
    elapsed = round((time.time() - t0) * 1000, 2)
    return {"documents": docs, "total": total, "page": page, "pages": (total + limit - 1) // limit, "query_time_ms": elapsed}


@app.get("/api/documents/{doc_id}")
async def get_document(doc_id: str):
    doc = db[DOCS_COL].find_one({"_id": doc_id})
    if not doc:
        raise HTTPException(status_code=404)
    return doc


@app.get("/api/documents/{doc_id}/paragraphs")
async def get_document_paragraphs(doc_id: str):
    doc = db[DOCS_COL].find_one({"_id": doc_id})
    if not doc:
        raise HTTPException(status_code=404)
    content = doc.get("content", "")
    paragraphs = [{"index": i, "text": p.strip()} for i, p in enumerate(content.split("\n\n")) if p.strip()]
    return {
        "_id": doc["_id"],
        "type": doc.get("type"),
        "title": doc.get("title"),
        "vessel": doc.get("vessel"),
        "related_documents": doc.get("related_documents", []),
        "paragraphs": paragraphs,
    }


@app.get("/api/filters")
async def get_filter_options():
    vessels = db[GRAPH_COL].find({"type": "Vessel"}, {"_id": 1}).sort("_id", 1)
    parties = db[GRAPH_COL].find({"type": "Party"}, {"_id": 1}).sort("_id", 1)
    ports = db[GRAPH_COL].find({"type": "Port"}, {"_id": 1}).sort("_id", 1)
    insurers = db[GRAPH_COL].find({"type": "Insurance"}, {"_id": 1}).sort("_id", 1)
    return {
        "vessels": [v["_id"] for v in vessels],
        "parties": [p["_id"] for p in parties],
        "ports": [p["_id"] for p in ports],
        "insurers": [i["_id"] for i in insurers],
    }


@app.get("/api/vector/status")
async def vector_status():
    para_count = db[PARA_VEC_COL].estimated_document_count()
    index_ready = False
    if para_count > 0:
        try:
            indexes = list(db[PARA_VEC_COL].list_search_indexes())
            for idx in indexes:
                if idx.get("name") == "para_vector_index" and idx.get("status") == "READY":
                    index_ready = True
                    break
        except Exception:
            pass
    return {"paragraph_count": para_count, "index_ready": index_ready}


@app.get("/api/pipeline")
async def show_pipeline():
    return {
        "graph_lookup": {
            "description": "MongoDB $graphLookup — multi-hop graph traversal",
            "pipeline": [
                {"$match": {"_id": "<entity_name>"}},
                {"$graphLookup": {
                    "from": "knowledge_graph",
                    "startWith": "$relationships.target",
                    "connectFromField": "relationships.target",
                    "connectToField": "_id",
                    "as": "connected",
                    "maxDepth": 3,
                    "depthField": "hops",
                }},
            ],
        },
        "vector_search": {
            "description": "Atlas Vector Search — semantic similarity",
            "pipeline": [
                {"$vectorSearch": {
                    "index": "para_vector_index",
                    "path": "embedding",
                    "queryVector": ["<voyage_ai_embedding>"],
                    "numCandidates": 100,
                    "limit": 10,
                }},
            ],
        },
    }
