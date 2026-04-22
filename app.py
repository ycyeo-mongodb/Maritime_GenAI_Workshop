import os
import time
import json
import uuid
import requests
from contextlib import asynccontextmanager
from typing import Optional, Annotated
from operator import add

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from pymongo import MongoClient

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.mongodb import MongoDBSaver
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
import typing_extensions

from generator import generate_all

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


app = FastAPI(title="Maritime Knowledge Graph — 10K Demo", lifespan=lifespan)

from fastapi.middleware.cors import CORSMiddleware
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://localhost(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")


class AnalyzeRequest(BaseModel):
    entity_name: str
    entity_type: Optional[str] = None
    depth: int = 3


class ScenarioRequest(BaseModel):
    scenario: str
    parameter: Optional[str] = None


class SearchRequest(BaseModel):
    query: str
    doc_type: Optional[str] = None
    limit: int = 20


class VectorSearchRequest(BaseModel):
    query_text: str
    limit: int = 10


class ParagraphImpactRequest(BaseModel):
    document_id: str
    paragraph_index: int
    paragraph_text: str


def _timed(fn, *args, **kwargs):
    t0 = time.time()
    result = fn(*args, **kwargs)
    elapsed = round((time.time() - t0) * 1000, 2)
    return result, elapsed


# ─── ROUTES ──────────────────────────────────────────────────────────────────────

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


@app.post("/api/generate")
async def generate_data():
    """Generate 10K documents and build the knowledge graph."""
    try:
        stats = generate_all(db, num_voyages=2500)
        return {"status": "success", **stats}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/stats")
async def get_stats():
    """Comprehensive stats about the dataset and graph."""
    t0 = time.time()

    doc_count = db[DOCS_COL].estimated_document_count()
    graph_count = db[GRAPH_COL].estimated_document_count()

    type_pipeline = [{"$group": {"_id": "$type", "count": {"$sum": 1}}}]
    doc_types = {r["_id"]: r["count"] for r in db[DOCS_COL].aggregate(type_pipeline)}
    entity_types = {r["_id"]: r["count"] for r in db[GRAPH_COL].aggregate(type_pipeline)}

    # Only count relationships for non-Document entities (fast — ~185 entities vs 10K+)
    rel_pipeline = [
        {"$match": {"type": {"$ne": "Document"}}},
        {"$project": {"rel_count": {"$size": {"$ifNull": ["$relationships", []]}}}},
        {"$group": {"_id": None, "total": {"$sum": "$rel_count"}, "avg": {"$avg": "$rel_count"}, "max": {"$max": "$rel_count"}}},
    ]
    rel_stats_cursor = list(db[GRAPH_COL].aggregate(rel_pipeline))
    rel_stats = rel_stats_cursor[0] if rel_stats_cursor else {"total": 0, "avg": 0, "max": 0}
    # Add estimated document-level relationships (each doc has ~11 rels)
    doc_rel_estimate = doc_count * 11
    total_rels = rel_stats.get("total", 0) + doc_rel_estimate

    top_connected = list(db[GRAPH_COL].aggregate([
        {"$match": {"type": {"$ne": "Document"}}},
        {"$project": {"type": 1, "connections": {"$size": {"$ifNull": ["$relationships", []]}}, "doc_count": {"$size": {"$ifNull": ["$source_documents", []]}}}},
        {"$sort": {"doc_count": -1}},
        {"$limit": 15},
    ]))

    unique_vessels = db[GRAPH_COL].count_documents({"type": "Vessel"})
    unique_parties = db[GRAPH_COL].count_documents({"type": "Party"})
    unique_ports = db[GRAPH_COL].count_documents({"type": "Port"})

    elapsed = round((time.time() - t0) * 1000, 2)

    return {
        "documents": doc_count,
        "graph_entities": graph_count,
        "document_types": doc_types,
        "entity_types": entity_types,
        "relationships": {
            "total": total_rels,
            "avg_per_entity": round(rel_stats.get("avg", 0), 1),
            "max_per_entity": rel_stats.get("max", 0),
        },
        "unique_counts": {"vessels": unique_vessels, "parties": unique_parties, "ports": unique_ports},
        "top_connected": top_connected,
        "query_time_ms": elapsed,
    }


@app.get("/api/documents")
async def list_documents(
    doc_type: Optional[str] = None,
    vessel: Optional[str] = None,
    party: Optional[str] = None,
    port: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
):
    """Paginated document list with filters."""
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


@app.get("/api/graph/overview")
async def graph_overview(sample_size: int = 300):
    """Return the key entity subgraph (non-Document entities) for visualization."""
    t0 = time.time()

    key_entities = list(db[GRAPH_COL].find(
        {"type": {"$in": ["Vessel", "Party", "Port", "Insurance", "Cargo", "Legal_Term", "Financial_Term", "Regulation"]}},
        {"type": 1, "source_documents": 1, "relationships": 1},
    ).limit(sample_size))

    nodes = []
    edges = []
    seen_nodes = set()
    seen_edges = set()

    for e in key_entities:
        seen_nodes.add(e["_id"])
        nodes.append({
            "id": e["_id"], "label": e["_id"], "type": e.get("type", "Unknown"),
            "doc_count": len(e.get("source_documents", [])),
        })

    for e in key_entities:
        for rel in (e.get("relationships") or []):
            if rel["target"] in seen_nodes:
                edge_key = f"{e['_id']}|{rel['target']}|{rel['type']}"
                if edge_key not in seen_edges:
                    seen_edges.add(edge_key)
                    edges.append({"from": e["_id"], "to": rel["target"], "label": rel["type"]})

    elapsed = round((time.time() - t0) * 1000, 2)
    return {"nodes": nodes, "edges": edges, "query_time_ms": elapsed}


@app.get("/api/graph/entity/{entity_name}")
async def graph_entity_lookup(entity_name: str, depth: int = 2):
    """Two-phase graph exploration: (1) find co-occurring entities via shared documents,
    then (2) $graphLookup from those entities for multi-hop traversal."""
    t0 = time.time()

    root_entity = db[GRAPH_COL].find_one({"_id": entity_name})
    if not root_entity:
        raise HTTPException(status_code=404, detail="Entity not found")

    # Phase 1: find all non-Document entities that share source_documents with the root
    shared_docs = root_entity.get("source_documents", [])[:200]
    co_occurring = list(db[GRAPH_COL].find(
        {"source_documents": {"$in": shared_docs}, "type": {"$ne": "Document"}, "_id": {"$ne": entity_name}},
        {"type": 1, "source_documents": 1, "relationships": 1},
    ).limit(80))

    # Phase 2: $graphLookup from the root entity for direct traversal
    graph_pipeline = [
        {"$match": {"_id": entity_name}},
        {"$graphLookup": {
            "from": GRAPH_COL,
            "startWith": "$relationships.target",
            "connectFromField": "relationships.target",
            "connectToField": "_id",
            "as": "connected",
            "maxDepth": depth,
            "depthField": "hops",
        }},
    ]
    graph_results = list(db[GRAPH_COL].aggregate(graph_pipeline))

    elapsed = round((time.time() - t0) * 1000, 2)

    nodes = []
    edges = []
    seen_nodes = set()
    seen_edges = set()

    # Root node
    seen_nodes.add(root_entity["_id"])
    nodes.append({
        "id": root_entity["_id"], "label": root_entity["_id"],
        "type": root_entity.get("type", "Unknown"),
        "doc_count": len(root_entity.get("source_documents", [])),
        "hops": 0, "is_root": True,
    })

    # Direct relationships from root
    for rel in root_entity.get("relationships", []):
        edge_key = f"{root_entity['_id']}|{rel['target']}|{rel['type']}"
        if edge_key not in seen_edges:
            seen_edges.add(edge_key)
            edges.append({"from": root_entity["_id"], "to": rel["target"], "label": rel["type"]})

    # $graphLookup results
    if graph_results:
        for c in graph_results[0].get("connected", []):
            if c["_id"] not in seen_nodes:
                seen_nodes.add(c["_id"])
                nodes.append({
                    "id": c["_id"], "label": c["_id"], "type": c.get("type", "Unknown"),
                    "doc_count": len(c.get("source_documents", [])), "hops": c.get("hops", 0),
                })

    # Co-occurring entities (shared documents = implicit relationship)
    for co in co_occurring:
        if co["_id"] not in seen_nodes:
            seen_nodes.add(co["_id"])
            shared_count = len(set(co.get("source_documents", [])) & set(shared_docs))
            nodes.append({
                "id": co["_id"], "label": co["_id"], "type": co.get("type", "Unknown"),
                "doc_count": len(co.get("source_documents", [])), "hops": 1,
            })
        edge_key = f"{entity_name}|{co['_id']}|APPEARS_WITH"
        if edge_key not in seen_edges:
            seen_edges.add(edge_key)
            edges.append({"from": entity_name, "to": co["_id"], "label": "APPEARS_WITH"})

        # Edges between co-occurring entities
        for rel in (co.get("relationships") or []):
            if rel["target"] in seen_nodes:
                edge_key = f"{co['_id']}|{rel['target']}|{rel['type']}"
                if edge_key not in seen_edges:
                    seen_edges.add(edge_key)
                    edges.append({"from": co["_id"], "to": rel["target"], "label": rel["type"]})

    return {
        "root": entity_name,
        "nodes": nodes,
        "edges": edges,
        "total_connected": len(nodes) - 1,
        "documents_scanned": len(shared_docs),
        "query_time_ms": elapsed,
        "pipeline_used": {
            "phase_1": {"description": "Find co-occurring entities via shared source_documents"},
            "phase_2": {
                "$graphLookup": {
                    "from": GRAPH_COL,
                    "startWith": "$relationships.target",
                    "connectFromField": "relationships.target",
                    "connectToField": "_id",
                    "maxDepth": depth,
                    "depthField": "hops",
                }
            },
        },
    }


@app.post("/api/scenario")
async def run_scenario(req: ScenarioRequest):
    """Pre-built demo scenarios that showcase graph power at scale."""
    t0 = time.time()

    if req.scenario == "vessel_impact":
        vessel = req.parameter or "MV Pacific Voyager"
        graph_result = list(db[GRAPH_COL].aggregate([
            {"$match": {"_id": vessel}},
            {"$graphLookup": {
                "from": GRAPH_COL, "startWith": "$relationships.target",
                "connectFromField": "relationships.target", "connectToField": "_id",
                "as": "connected", "maxDepth": 2, "depthField": "hops",
            }},
        ]))

        affected_docs = set()
        if graph_result:
            affected_docs.update(graph_result[0].get("source_documents", []))
            for c in graph_result[0].get("connected", []):
                if c.get("type") != "Document":
                    affected_docs.update(c.get("source_documents", []))

        doc_breakdown = {}
        if affected_docs:
            for r in db[DOCS_COL].aggregate([
                {"$match": {"_id": {"$in": list(affected_docs)}}},
                {"$group": {"_id": "$type", "count": {"$sum": 1}, "refs": {"$push": "$_id"}}},
            ]):
                doc_breakdown[r["_id"]] = {"count": r["count"], "sample_refs": r["refs"][:5]}

        elapsed = round((time.time() - t0) * 1000, 2)
        return {
            "scenario": "vessel_impact",
            "title": f"Impact Analysis: {vessel}",
            "description": f"If {vessel} is flagged for inspection, these documents need review:",
            "total_affected_documents": len(affected_docs),
            "breakdown_by_type": doc_breakdown,
            "query_time_ms": elapsed,
        }

    elif req.scenario == "port_closure":
        port = req.parameter or "Singapore"
        affected_docs = list(db[DOCS_COL].find(
            {"$or": [{"loading_port": port}, {"discharge_port": port}]},
            {"_id": 1, "type": 1, "vessel": 1, "voyage_id": 1},
        ))

        by_type = {}
        vessels_affected = set()
        for d in affected_docs:
            t = d.get("type", "unknown")
            by_type[t] = by_type.get(t, 0) + 1
            vessels_affected.add(d.get("vessel", ""))

        elapsed = round((time.time() - t0) * 1000, 2)
        return {
            "scenario": "port_closure",
            "title": f"Port Closure: {port}",
            "description": f"If {port} is closed, these documents are directly affected:",
            "total_affected_documents": len(affected_docs),
            "breakdown_by_type": by_type,
            "unique_vessels_affected": len(vessels_affected),
            "sample_vessels": list(vessels_affected)[:10],
            "query_time_ms": elapsed,
        }

    elif req.scenario == "company_clause_change":
        company = req.parameter or "Global Commodities Trading Pte Ltd"
        graph_result = list(db[GRAPH_COL].aggregate([
            {"$match": {"_id": company}},
            {"$graphLookup": {
                "from": GRAPH_COL, "startWith": "$relationships.target",
                "connectFromField": "relationships.target", "connectToField": "_id",
                "as": "connected", "maxDepth": 2, "depthField": "hops",
            }},
        ]))

        direct_docs = set()
        indirect_docs = set()
        connected_entities = []
        if graph_result:
            direct_docs.update(graph_result[0].get("source_documents", []))
            for c in graph_result[0].get("connected", []):
                if c.get("type") in ("Vessel", "Port", "Insurance", "Legal_Term"):
                    connected_entities.append({"name": c["_id"], "type": c["type"], "hops": c.get("hops", 0)})
                    indirect_docs.update(c.get("source_documents", []))

        indirect_docs -= direct_docs

        elapsed = round((time.time() - t0) * 1000, 2)
        return {
            "scenario": "company_clause_change",
            "title": f"Clause Change Impact: {company}",
            "description": f"Changing indemnity terms for {company} affects:",
            "direct_documents": len(direct_docs),
            "indirect_documents": len(indirect_docs),
            "total_affected": len(direct_docs) + len(indirect_docs),
            "connected_entities": connected_entities[:20],
            "query_time_ms": elapsed,
        }

    elif req.scenario == "insurance_trace":
        insurer = req.parameter or "Lloyd's Market London - Syndicate 2468"
        graph_result = list(db[GRAPH_COL].aggregate([
            {"$match": {"_id": insurer}},
            {"$graphLookup": {
                "from": GRAPH_COL, "startWith": "$relationships.target",
                "connectFromField": "relationships.target", "connectToField": "_id",
                "as": "connected", "maxDepth": 3, "depthField": "hops",
            }},
        ]))

        by_hop = {}
        if graph_result:
            for c in graph_result[0].get("connected", []):
                hop = c.get("hops", 0)
                by_hop.setdefault(hop, []).append({"name": c["_id"], "type": c.get("type")})

        elapsed = round((time.time() - t0) * 1000, 2)
        return {
            "scenario": "insurance_trace",
            "title": f"Insurance Coverage Trace: {insurer}",
            "description": f"Tracing all connections from {insurer} through the document graph:",
            "entities_by_hop": {str(k): len(v) for k, v in by_hop.items()},
            "hop_details": {str(k): v[:8] for k, v in by_hop.items()},
            "total_connected": sum(len(v) for v in by_hop.values()),
            "query_time_ms": elapsed,
        }

    raise HTTPException(status_code=400, detail="Unknown scenario")


@app.get("/api/graph/search")
async def graph_search(q: str, limit: int = 20):
    """Search entities in the graph by name."""
    t0 = time.time()
    results = list(db[GRAPH_COL].find(
        {"_id": {"$regex": q, "$options": "i"}},
        {"_id": 1, "type": 1, "source_documents": {"$slice": 3},
         "rel_count": {"$size": {"$ifNull": ["$relationships", []]}}},
    ).limit(limit))
    elapsed = round((time.time() - t0) * 1000, 2)
    return {"results": results, "query_time_ms": elapsed}


@app.get("/api/filters")
async def get_filter_options():
    """Return distinct values for filter dropdowns."""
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


import re

def _extract_references_from_text(text: str) -> dict:
    """Extract document references, entity names, and key terms from paragraph text.
    Returns {reference_numbers: [], entity_names: [], key_terms: []}."""
    ref_pattern = r'(CP|BL|MI|LOI|LC|BG)-\d{4}-\d{4}'
    ref_numbers = list(set(re.findall(ref_pattern, text, re.IGNORECASE)))
    full_refs = list(set(re.findall(r'(?:CP|BL|MI|LOI|LC|BG)-\d{4}-\d{4}', text)))

    entity_names = []
    graph_col = db[GRAPH_COL]
    non_doc_entities = list(graph_col.find(
        {"type": {"$ne": "Document"}},
        {"_id": 1, "type": 1},
    ))
    text_lower = text.lower()
    for ent in non_doc_entities:
        if ent["_id"].lower() in text_lower:
            entity_names.append({"name": ent["_id"], "type": ent["type"]})

    key_terms = []
    legal_terms = [
        "indemnity", "indemnify", "liability", "negligence", "force majeure",
        "arbitration", "governing law", "termination", "sanctions", "compliance",
        "demurrage", "freight", "laytime", "general average", "subrogation",
        "Hague-Visby", "York-Antwerp", "MARPOL", "ISM Code", "ISPS Code",
        "Institute Cargo Clauses", "Hull and Machinery", "P&I Club",
    ]
    for term in legal_terms:
        if term.lower() in text_lower:
            key_terms.append(term)

    return {
        "reference_numbers": full_refs,
        "entity_names": entity_names,
        "key_terms": key_terms,
    }


def _find_matching_paragraphs(target_doc: dict, refs: list, entity_names: list, key_terms: list) -> list:
    """Find paragraphs in a target document that match the given references/entities/terms."""
    content = target_doc.get("content", "")
    paragraphs = [p.strip() for p in content.split("\n\n") if p.strip()]

    matches = []
    for idx, para in enumerate(paragraphs):
        para_lower = para.lower()
        matched_refs = [r for r in refs if r.lower() in para_lower]
        matched_entities = [e["name"] for e in entity_names if e["name"].lower() in para_lower]
        matched_terms = [t for t in key_terms if t.lower() in para_lower]

        total_matches = len(matched_refs) + len(matched_entities) + len(matched_terms)
        if total_matches > 0:
            relevance = "high" if total_matches >= 3 or matched_refs else ("medium" if total_matches >= 2 else "low")
            matches.append({
                "paragraph_index": idx,
                "paragraph_text": para[:500],
                "matched_references": matched_refs,
                "matched_entities": matched_entities,
                "matched_terms": matched_terms,
                "match_count": total_matches,
                "relevance": relevance,
            })

    matches.sort(key=lambda x: x["match_count"], reverse=True)
    return matches


@app.post("/api/paragraph-impact")
async def paragraph_impact(req: ParagraphImpactRequest):
    """Core feature: select a paragraph in Document 1, find related paragraphs in other documents.
    Combines three strategies: (1) Graph/keyword matching, (2) $vectorSearch semantic similarity."""
    t0 = time.time()

    source_doc = db[DOCS_COL].find_one({"_id": req.document_id})
    if not source_doc:
        raise HTTPException(status_code=404, detail="Document not found")

    extracted = _extract_references_from_text(req.paragraph_text)
    refs = extracted["reference_numbers"]
    entity_names = extracted["entity_names"]
    key_terms = extracted["key_terms"]

    # ── STRATEGY 1: Graph + Keyword ──────────────────────────────────────────
    related_doc_ids = set(source_doc.get("related_documents", []))

    voyage_id = source_doc.get("voyage_id")
    if voyage_id:
        voyage_docs = db[DOCS_COL].find(
            {"voyage_id": voyage_id, "_id": {"$ne": req.document_id}},
            {"_id": 1},
        )
        related_doc_ids.update(d["_id"] for d in voyage_docs)

    entity_name_strs = [e["name"] for e in entity_names]
    if entity_name_strs:
        for ent_name in entity_name_strs[:5]:
            graph_ent = db[GRAPH_COL].find_one({"_id": ent_name})
            if graph_ent:
                for doc_id in graph_ent.get("source_documents", [])[:50]:
                    if doc_id != req.document_id:
                        related_doc_ids.add(doc_id)

    for ref in refs:
        if ref != req.document_id:
            related_doc_ids.add(ref)

    related_docs = list(db[DOCS_COL].find(
        {"_id": {"$in": list(related_doc_ids)}},
        {"_id": 1, "type": 1, "title": 1, "vessel": 1, "content": 1, "voyage_id": 1},
    ))

    flagged_documents = []
    graph_flagged_keys = set()

    for rdoc in related_docs:
        matching_paras = _find_matching_paragraphs(rdoc, refs, entity_names, key_terms)
        if matching_paras:
            same_voyage = rdoc.get("voyage_id") == voyage_id
            for mp in matching_paras:
                mp["match_source"] = "graph"
                graph_flagged_keys.add((rdoc["_id"], mp["paragraph_index"]))
            flagged_documents.append({
                "document_id": rdoc["_id"],
                "document_type": rdoc.get("type", ""),
                "document_title": rdoc.get("title", ""),
                "vessel": rdoc.get("vessel", ""),
                "same_voyage": same_voyage,
                "matching_paragraphs": matching_paras[:5],
                "total_matches": len(matching_paras),
                "max_relevance": matching_paras[0]["relevance"] if matching_paras else "low",
            })

    # ── STRATEGY 2: Vector Search (semantic similarity) ──────────────────────
    vector_results = _vector_search_paragraphs(req.paragraph_text, req.document_id, limit=15)
    vector_doc_map = {}
    vector_count = 0

    for vr in vector_results:
        key = (vr["document_id"], vr["paragraph_index"])
        if key in graph_flagged_keys:
            # Already found by graph — upgrade match_source to "both"
            for fdoc in flagged_documents:
                if fdoc["document_id"] == vr["document_id"]:
                    for mp in fdoc["matching_paragraphs"]:
                        if mp["paragraph_index"] == vr["paragraph_index"]:
                            mp["match_source"] = "both"
                            mp["vector_score"] = round(vr.get("score", 0), 4)
            continue

        vector_count += 1
        doc_id = vr["document_id"]
        if doc_id not in vector_doc_map:
            vector_doc_map[doc_id] = {
                "document_id": doc_id,
                "document_type": vr.get("document_type", ""),
                "document_title": "",
                "vessel": vr.get("vessel", ""),
                "same_voyage": vr.get("voyage_id") == voyage_id,
                "matching_paragraphs": [],
                "total_matches": 0,
                "max_relevance": "semantic",
            }
        vector_doc_map[doc_id]["matching_paragraphs"].append({
            "paragraph_index": vr["paragraph_index"],
            "paragraph_text": vr.get("text", "")[:500],
            "matched_references": [],
            "matched_entities": [],
            "matched_terms": [],
            "match_count": 0,
            "relevance": "semantic",
            "match_source": "vector",
            "vector_score": round(vr.get("score", 0), 4),
        })
        vector_doc_map[doc_id]["total_matches"] = len(vector_doc_map[doc_id]["matching_paragraphs"])

    flagged_documents.extend(vector_doc_map.values())

    flagged_documents.sort(key=lambda x: (
        0 if x["max_relevance"] == "high" else (1 if x["max_relevance"] == "medium" else (2 if x["max_relevance"] == "semantic" else 3)),
        not x["same_voyage"],
    ))

    elapsed = round((time.time() - t0) * 1000, 2)

    return {
        "source_document": req.document_id,
        "source_paragraph_index": req.paragraph_index,
        "extracted": extracted,
        "flagged_documents": flagged_documents[:20],
        "total_flagged": len(flagged_documents),
        "total_related_docs_scanned": len(related_docs),
        "vector_matches_found": vector_count,
        "query_time_ms": elapsed,
    }


@app.get("/api/documents/{doc_id}/paragraphs")
async def get_document_paragraphs(doc_id: str):
    """Return a document split into indexed paragraphs."""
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


VOYAGE_ENDPOINT = "https://ai.mongodb.com/v1/embeddings"
VOYAGE_MODEL = "voyage-4-large"
VOYAGE_DIMENSIONS = 1024


def _voyage_embed(texts: list[str], retries: int = 3) -> list[list[float]]:
    """Call Voyage AI via MongoDB Atlas Embedding API with retry on rate limits."""
    for attempt in range(retries):
        resp = requests.post(
            VOYAGE_ENDPOINT,
            headers={"Authorization": f"Bearer {VOYAGE_API_KEY}", "Content-Type": "application/json"},
            json={"input": texts, "model": VOYAGE_MODEL},
            timeout=60,
        )
        if resp.status_code == 429:
            wait = min(2 ** attempt * 2, 30)
            print(f"[VoyageAI] Rate limited, waiting {wait}s (attempt {attempt+1}/{retries})")
            time.sleep(wait)
            continue
        resp.raise_for_status()
        return [item["embedding"] for item in resp.json()["data"]]
    resp.raise_for_status()
    return []


def _voyage_embed_single(text: str) -> list[float]:
    """Embed a single text string. Used for real-time query embedding."""
    return _voyage_embed([text])[0]


@app.post("/api/vector/embed-paragraphs")
async def embed_paragraphs(doc_limit: int = Query(default=10000, description="Max documents to embed")):
    """Embed paragraphs from documents with Voyage AI and store in paragraph_vectors collection."""
    if not VOYAGE_API_KEY:
        raise HTTPException(status_code=400, detail="VOYAGE_API_KEY not configured")

    t0 = time.time()
    para_col = db[PARA_VEC_COL]
    para_col.drop()

    docs = list(db[DOCS_COL].find({}, {"_id": 1, "type": 1, "vessel": 1, "voyage_id": 1, "content": 1}).limit(doc_limit))

    all_paragraphs = []
    for doc in docs:
        content = doc.get("content", "")
        paragraphs = [p.strip() for p in content.split("\n\n") if p.strip()]
        for idx, para_text in enumerate(paragraphs):
            if len(para_text) < 60:
                continue
            all_paragraphs.append({
                "document_id": doc["_id"],
                "document_type": doc.get("type", ""),
                "vessel": doc.get("vessel", ""),
                "voyage_id": doc.get("voyage_id", ""),
                "paragraph_index": idx,
                "text": para_text[:1000],
            })

    batch_size = 64
    embedded_count = 0
    insert_buffer = []

    for i in range(0, len(all_paragraphs), batch_size):
        batch = all_paragraphs[i:i + batch_size]
        texts = [p["text"] for p in batch]

        try:
            embeddings = _voyage_embed(texts)
        except Exception as e:
            elapsed = round((time.time() - t0) * 1000, 2)
            if insert_buffer:
                para_col.insert_many(insert_buffer)
            return {
                "status": "partial",
                "embedded": embedded_count,
                "total_paragraphs": len(all_paragraphs),
                "error": str(e),
                "elapsed_ms": elapsed,
            }

        for j, emb in enumerate(embeddings):
            record = batch[j].copy()
            record["embedding"] = emb
            insert_buffer.append(record)
            embedded_count += 1

        if len(insert_buffer) >= 500:
            para_col.insert_many(insert_buffer)
            insert_buffer = []
            print(f"[Embed] {embedded_count}/{len(all_paragraphs)} paragraphs embedded ({round(time.time()-t0,1)}s)")

    if insert_buffer:
        para_col.insert_many(insert_buffer)

    para_col.create_index("document_id")
    para_col.create_index("voyage_id")

    t_insert = time.time()

    try:
        from pymongo.operations import SearchIndexModel
        para_col.create_search_index(SearchIndexModel(
            definition={
                "fields": [{
                    "type": "vector",
                    "numDimensions": VOYAGE_DIMENSIONS,
                    "path": "embedding",
                    "similarity": "cosine",
                }]
            },
            name="para_vector_index",
            type="vectorSearch",
        ))
    except Exception:
        pass

    elapsed = round((time.time() - t0) * 1000, 2)
    return {
        "status": "success",
        "total_paragraphs": len(all_paragraphs),
        "embedded": embedded_count,
        "elapsed_ms": elapsed,
    }


@app.get("/api/vector/status")
async def vector_status():
    """Check if paragraph embeddings exist and the vector index is ready."""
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


def _vector_search_paragraphs(query_text: str, exclude_doc_id: str, limit: int = 20) -> list:
    """Embed the query text and run $vectorSearch to find semantically similar paragraphs."""
    if not VOYAGE_API_KEY:
        return []

    try:
        query_embedding = _voyage_embed_single(query_text[:1000])
    except Exception:
        return []

    try:
        results = list(db[PARA_VEC_COL].aggregate([
            {"$vectorSearch": {
                "index": "para_vector_index",
                "path": "embedding",
                "queryVector": query_embedding,
                "numCandidates": limit * 15,
                "limit": limit * 3,
            }},
            {"$project": {
                "document_id": 1, "document_type": 1, "vessel": 1,
                "voyage_id": 1, "paragraph_index": 1, "text": 1,
                "score": {"$meta": "vectorSearchScore"},
            }},
        ]))
        filtered = [r for r in results if r.get("document_id") != exclude_doc_id and r.get("score", 0) > 0.75]
        return filtered[:limit]
    except Exception:
        return []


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
                    "index": "vector_index",
                    "path": "embedding",
                    "queryVector": ["<voyage_ai_embedding>"],
                    "numCandidates": 100,
                    "limit": 10,
                }},
            ],
        },
    }


# ─── LANGGRAPH AGENT ─────────────────────────────────────────────────────────────

class AgentState(typing_extensions.TypedDict):
    messages: Annotated[list, add]
    context: str
    analysis: str


def _call_bedrock_lambda(prompt: str, context: str) -> str:
    """Call the Bedrock Claude Sonnet 4 Lambda via API Gateway."""
    resp = requests.post(
        BEDROCK_API_URL,
        json={"prompt": prompt, "context": context, "max_tokens": 2048},
        timeout=55,
    )
    resp.raise_for_status()
    return resp.json().get("response", "")


def gather_context(state: AgentState) -> dict:
    """Node 1: Parse the user message to extract structured context for the LLM."""
    return {"messages": [AIMessage(content="[Agent] Gathering graph context...")]}


def analyze_impact(state: AgentState) -> dict:
    """Node 2: Call Bedrock Claude 4 to produce the contract impact analysis."""
    context = state["context"]
    prompt = (
        "Analyze the following maritime contract paragraph edit and its cross-document impact. "
        "The CONTEXT contains the source paragraph, extracted entities, and flagged related documents "
        "with their matching paragraphs.\n\n"
        "Provide a structured analysis with these sections:\n"
        "1. RISK ASSESSMENT — What legal/commercial risks arise from editing this paragraph?\n"
        "2. CLAUSE DEPENDENCIES — Which specific clauses in which documents are affected and why?\n"
        "3. RECOMMENDED ACTIONS — What steps should the legal team take before finalizing the edit?\n\n"
        "Be specific: cite document IDs, paragraph numbers, and entity names from the context."
    )

    try:
        llm_response = _call_bedrock_lambda(prompt, context)
    except Exception as e:
        llm_response = f"LLM call failed: {e}"

    return {
        "messages": [AIMessage(content=llm_response)],
        "analysis": llm_response,
    }


def build_agent_graph():
    """Build the LangGraph StateGraph for contract analysis."""
    builder = StateGraph(AgentState)
    builder.add_node("gather_context", gather_context)
    builder.add_node("analyze_impact", analyze_impact)
    builder.add_edge(START, "gather_context")
    builder.add_edge("gather_context", "analyze_impact")
    builder.add_edge("analyze_impact", END)
    return builder


_agent_builder = build_agent_graph()
_checkpointer = None


def _get_checkpointer():
    global _checkpointer
    if _checkpointer is None:
        cp_client = MongoClient(MONGODB_URI)
        _checkpointer = MongoDBSaver(cp_client, db_name=DB_NAME)
    return _checkpointer


class AgentAnalyzeRequest(BaseModel):
    document_id: str
    paragraph_index: int
    paragraph_text: str
    flagged_results: Optional[dict] = None


@app.post("/api/agent/analyze")
async def agent_analyze(req: AgentAnalyzeRequest):
    """Run the LangGraph agent to produce AI-powered contract impact analysis."""
    t0 = time.time()

    # Build context from the paragraph and flagged results
    context_parts = [
        f"SOURCE DOCUMENT: {req.document_id}",
        f"PARAGRAPH INDEX: {req.paragraph_index}",
        f"PARAGRAPH TEXT:\n{req.paragraph_text}",
    ]

    if req.flagged_results:
        fr = req.flagged_results
        extracted = fr.get("extracted", {})
        if extracted.get("entity_names"):
            names = [e["name"] if isinstance(e, dict) else e for e in extracted["entity_names"]]
            context_parts.append(f"EXTRACTED ENTITIES: {', '.join(names)}")
        if extracted.get("key_terms"):
            context_parts.append(f"KEY LEGAL TERMS: {', '.join(extracted['key_terms'])}")
        if extracted.get("reference_numbers"):
            context_parts.append(f"DOCUMENT REFERENCES: {', '.join(extracted['reference_numbers'])}")

        flagged_docs = fr.get("flagged_documents", [])
        if flagged_docs:
            context_parts.append(f"\nFLAGGED RELATED DOCUMENTS ({len(flagged_docs)} found):")
            for fd in flagged_docs[:10]:
                context_parts.append(
                    f"  - {fd['document_id']} ({fd.get('document_type','')}) "
                    f"relevance={fd.get('max_relevance','?')} "
                    f"vessel={fd.get('vessel','')} "
                    f"same_voyage={fd.get('same_voyage', False)}"
                )
                for mp in fd.get("matching_paragraphs", [])[:3]:
                    context_parts.append(
                        f"    Para {mp['paragraph_index']+1}: "
                        f"refs={mp.get('matched_references',[])} "
                        f"entities={mp.get('matched_entities',[])} "
                        f"terms={mp.get('matched_terms',[])}"
                    )
                    context_parts.append(f"    Text: {mp.get('paragraph_text','')[:200]}")

    context_str = "\n".join(context_parts)

    # Run the LangGraph agent with checkpointer
    checkpointer = _get_checkpointer()
    graph = _agent_builder.compile(checkpointer=checkpointer)

    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    initial_state = {
        "messages": [HumanMessage(content=f"Analyze the impact of editing this paragraph:\n{req.paragraph_text[:500]}")],
        "context": context_str,
        "analysis": "",
    }

    try:
        result = graph.invoke(initial_state, config)
        analysis_text = result.get("analysis", "")
    except Exception as e:
        analysis_text = f"Agent error: {e}"

    elapsed = round((time.time() - t0) * 1000, 2)

    # Parse sections from the analysis
    sections = _parse_analysis_sections(analysis_text)

    return {
        "thread_id": thread_id,
        "analysis": analysis_text,
        "sections": sections,
        "model": "global.anthropic.claude-sonnet-4-20250514-v1:0",
        "checkpointer": "MongoDBSaver",
        "checkpoint_db": DB_NAME,
        "query_time_ms": elapsed,
    }


def _parse_analysis_sections(text: str) -> dict:
    """Best-effort parse of the LLM output into structured sections."""
    sections = {"risk_assessment": "", "clause_dependencies": "", "recommended_actions": ""}
    current = None
    lines = text.split("\n")
    for line in lines:
        upper = line.strip().upper()
        if "RISK ASSESSMENT" in upper:
            current = "risk_assessment"
            continue
        elif "CLAUSE DEPENDENCIES" in upper or "CLAUSE DEPEND" in upper:
            current = "clause_dependencies"
            continue
        elif "RECOMMENDED ACTIONS" in upper or "RECOMMENDED ACTION" in upper:
            current = "recommended_actions"
            continue
        if current:
            sections[current] += line + "\n"
    for k in sections:
        sections[k] = sections[k].strip()
    return sections
