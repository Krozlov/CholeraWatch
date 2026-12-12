"""
RAG (Retrieval-Augmented Generation) pipeline using Qwen via Ollama.

Implements:
    - Document loading and chunking (PDF, TXT, MD)
    - Embedding with sentence-transformers
    - ChromaDB vector store
    - Hybrid retrieval (dense + keyword fallback)
    - Qwen-powered answer generation with source citations
"""

import logging
from pathlib import Path

from config import (
    CHROMA_COLLECTION_NAME,
    CHROMA_PERSIST_DIR,
    OLLAMA_HOST,
    OLLAMA_MODEL,
    SOURCES_DIR,
)

logger = logging.getLogger(__name__)


# ── Document loading ─────────────────────────────────────────

def load_documents(source_dir: Path | None = None) -> list[dict]:
    """
    Load all text documents from the sources directory.

    Supports: .txt, .md, .pdf (via pypdf). README files are skipped.
    Returns list of dicts: {text, source, filename}.
    """
    source_dir = source_dir or SOURCES_DIR
    docs = []

    if not source_dir.exists():
        logger.warning("Sources directory not found: %s", source_dir)
        return docs

    for path in sorted(source_dir.iterdir()):
        if path.stem.lower() == "readme":
            continue  # folder notes, not a source to cite
        if path.suffix in (".txt", ".md"):
            text = path.read_text(encoding="utf-8", errors="replace")
            docs.append({"text": text, "source": str(path), "filename": path.name})

        elif path.suffix == ".pdf":
            text = _read_pdf(path)
            if text:
                docs.append({"text": text, "source": str(path), "filename": path.name})

    logger.info("Loaded %d documents from %s", len(docs), source_dir)
    return docs


def _read_pdf(path: Path) -> str:
    """Extract PDF text with pypdf (preferred) or PyPDF2; empty string if neither works."""
    try:
        from pypdf import PdfReader
    except ImportError:
        try:
            from PyPDF2 import PdfReader
        except ImportError:
            logger.warning("pypdf not installed — skipping %s (pip install pypdf)", path.name)
            return ""
    try:
        reader = PdfReader(str(path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as e:  # corrupt or encrypted PDF
        logger.warning("Failed to read PDF %s: %s", path.name, e)
        return ""


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 100) -> list[str]:
    """
    Split text into overlapping chunks by word count.

    Args:
        text: Full document text.
        chunk_size: Target words per chunk.
        overlap: Words of overlap between chunks.
    """
    words = text.split()
    chunks = []
    start = 0

    while start < len(words):
        end = start + chunk_size
        chunk = " ".join(words[start:end])
        if chunk.strip():
            chunks.append(chunk)
        start = end - overlap

    return chunks


# ── Embedding and vector store ───────────────────────────────

def get_embedding_model(model_name: str = "all-MiniLM-L6-v2"):
    """Load a sentence-transformer model for embeddings (~80MB, CPU-friendly)."""
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(model_name)
    logger.info("Loaded embedding model: %s", model_name)
    return model


def build_vector_store(
    documents: list[dict] | None = None,
    source_dir: Path | None = None,
    chunk_size: int = 500,
    chunk_overlap: int = 100,
) -> "chromadb.Collection":
    """
    Build (or rebuild) the ChromaDB vector store from source documents.

    Steps:
        1. Load documents from source_dir
        2. Chunk each document
        3. Embed chunks with sentence-transformers
        4. Store in ChromaDB with metadata
    """
    import chromadb

    if documents is None:
        documents = load_documents(source_dir)

    if not documents:
        logger.warning("No documents to index.")
        return None

    # Initialize ChromaDB
    client = chromadb.PersistentClient(path=str(CHROMA_PERSIST_DIR))
    # Delete existing collection to rebuild
    try:
        client.delete_collection(CHROMA_COLLECTION_NAME)
    except Exception:
        pass
    collection = client.create_collection(
        name=CHROMA_COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )

    # Embed and store
    embed_model = get_embedding_model()
    all_chunks, all_ids, all_metadatas, all_embeddings = [], [], [], []

    for doc in documents:
        chunks = chunk_text(doc["text"], chunk_size, chunk_overlap)
        for i, chunk in enumerate(chunks):
            chunk_id = f"{doc['filename']}::chunk_{i}"
            all_chunks.append(chunk)
            all_ids.append(chunk_id)
            all_metadatas.append({
                "source": doc["filename"],
                "chunk_index": i,
            })

    # Batch embed
    all_embeddings = embed_model.encode(all_chunks, show_progress_bar=True).tolist()

    # Upsert in batches (ChromaDB limit)
    batch_size = 500
    for start in range(0, len(all_chunks), batch_size):
        end = start + batch_size
        collection.add(
            ids=all_ids[start:end],
            documents=all_chunks[start:end],
            metadatas=all_metadatas[start:end],
            embeddings=all_embeddings[start:end],
        )

    logger.info("Indexed %d chunks from %d documents into ChromaDB", len(all_chunks), len(documents))
    return collection


def get_vector_store() -> "chromadb.Collection":
    """Get the existing ChromaDB collection (assumes already built)."""
    import chromadb
    client = chromadb.PersistentClient(path=str(CHROMA_PERSIST_DIR))
    return client.get_collection(CHROMA_COLLECTION_NAME)


# ── Retrieval ────────────────────────────────────────────────

_BM25_CACHE: dict = {}


def _keyword_index(collection):
    """BM25 index over every chunk in the collection, cached per collection size."""
    from cholerawatch.llm.keyword_search import BM25
    key = (collection.name, collection.count())
    if key not in _BM25_CACHE:
        data = collection.get(include=["documents", "metadatas"])
        _BM25_CACHE.clear()
        _BM25_CACHE[key] = (data["ids"], data["documents"], data["metadatas"], BM25(data["documents"]))
    return _BM25_CACHE[key]


# ── Alternative: weighted dense + TF-IDF (contributed on main) ──

def _dense_retrieve(query: str, collection, n_results: int) -> list[dict]:
    embed_model = get_embedding_model()
    query_embedding = embed_model.encode([query]).tolist()
    results = collection.query(
        query_embeddings=query_embedding,
        n_results=n_results,
        include=["documents", "metadatas", "distances"],
    )
    retrieved = []
    for i in range(len(results["documents"][0])):
        retrieved.append({
            "text": results["documents"][0][i],
            "source": results["metadatas"][0][i].get("source", "unknown"),
            "score": 1 - results["distances"][0][i],
            "method": "dense",
        })
    return retrieved


def _sparse_retrieve(query: str, documents: list[dict], n_results: int) -> list[dict]:
    """Keyword TF-IDF retrieval (hybrid sparse leg)."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    if not documents:
        return []

    corpus = [d["text"] for d in documents]
    vectorizer = TfidfVectorizer(stop_words="english", max_features=8000)
    matrix = vectorizer.fit_transform(corpus)
    q_vec = vectorizer.transform([query])
    scores = cosine_similarity(q_vec, matrix).flatten()
    top_idx = scores.argsort()[::-1][:n_results]

    out = []
    for idx in top_idx:
        if scores[idx] <= 0:
            continue
        out.append({
            "text": documents[idx]["text"],
            "source": documents[idx].get("filename", documents[idx].get("source", "unknown")),
            "score": float(scores[idx]),
            "method": "sparse",
        })
    return out


def hybrid_retrieve(
    query: str,
    collection=None,
    n_results: int = 5,
    dense_weight: float = 0.65,
) -> list[dict]:
    """
    Alternative hybrid retrieval: dense ChromaDB + sparse TF-IDF, merged by a
    weighted score (Proposal §11). Selected with RAG_RETRIEVAL=weighted; the
    default "hybrid" method (BM25 + embeddings, reciprocal rank fusion) is the
    one evaluated in the report.
    """
    if collection is None:
        collection = get_vector_store()

    dense_hits = _dense_retrieve(query, collection, n_results=n_results * 2)
    flat_docs = load_documents()
    sparse_hits = _sparse_retrieve(query, flat_docs, n_results=n_results * 2)

    merged: dict[tuple[str, str], dict] = {}
    for hit in dense_hits + sparse_hits:
        key = (hit["source"], hit["text"][:120])
        weight = dense_weight if hit.get("method") == "dense" else (1.0 - dense_weight)
        score = hit["score"] * weight
        if key not in merged or score > merged[key]["score"]:
            merged[key] = {**hit, "score": score}

    ranked = sorted(merged.values(), key=lambda x: x["score"], reverse=True)
    return ranked[:n_results]


def retrieve(
    query: str,
    collection=None,
    n_results: int = 5,
    method: str | None = None,
    candidates: int = 20,
    rerank: bool | None = None,
) -> list[dict]:
    """
    Retrieve the most relevant chunks for a query.

    rerank: re-order the top ``candidates`` with a cross-encoder before keeping
        ``n_results`` (cholerawatch/llm/rerank.py). Default from RAG_RERANK ("1" = on), else off.

    method:
        "hybrid" (default) — dense (embedding) and BM25 keyword rankings merged
                             by reciprocal rank fusion; finds exact terms in
                             long PDFs that embeddings alone miss.
        "dense"            — embedding similarity only (the original behaviour).
        "bm25"             — keyword ranking only.
    Default comes from the RAG_RETRIEVAL environment variable, else "hybrid".

    Returns list of dicts: {text, source, score, rank_source}; score is the
    cosine similarity for dense hits and 0 for keyword-only hits.
    """
    import os
    from cholerawatch.llm.keyword_search import reciprocal_rank_fusion

    method = (method or os.getenv("RAG_RETRIEVAL", "hybrid")).lower()
    if method not in {"hybrid", "dense", "bm25", "weighted"}:
        raise ValueError(f"Unknown retrieval method: {method}")
    if method == "weighted":
        return hybrid_retrieve(query, collection=collection, n_results=n_results)
    if collection is None:
        collection = get_vector_store()

    if rerank is None:
        rerank = os.getenv("RAG_RERANK", "0").strip().lower() in {"1", "true", "yes", "on"}
    ids, docs, metas, bm25 = _keyword_index(collection)
    pos = {cid: i for i, cid in enumerate(ids)}
    dense_rank, dense_sim = [], {}

    if method in {"hybrid", "dense"}:
        embed_model = get_embedding_model()
        query_embedding = embed_model.encode([query]).tolist()
        k = min(candidates if (method != "dense" or rerank) else n_results, len(ids))
        results = collection.query(query_embeddings=query_embedding, n_results=k,
                                   include=["distances"])
        for cid, dist in zip(results["ids"][0], results["distances"][0]):
            dense_rank.append(pos[cid])
            dense_sim[pos[cid]] = 1 - dist   # cosine distance -> similarity

    keep = candidates if rerank else n_results

    if method == "dense":
        order = dense_rank
    elif method == "bm25":
        order = bm25.top(query, keep)
    else:
        order = reciprocal_rank_fusion([dense_rank, bm25.top(query, candidates)])

    hits = [{
        "text": docs[i],
        "source": (metas[i] or {}).get("source", "unknown"),
        "score": float(dense_sim.get(i, 0.0)),
        "rank_source": "dense" if i in dense_sim else "keyword",
    } for i in order[:keep]]
    if rerank:
        from cholerawatch.llm.rerank import rerank as _rerank
        hits = _rerank(query, hits, n_results)
    return hits[:n_results]


# ── LLM generation via Ollama ────────────────────────────────

def query_ollama(
    prompt: str,
    model: str | None = None,
    system_prompt: str | None = None,
    temperature: float = 0.3,
) -> str:
    """
    Send a prompt to Qwen via Ollama and return the response text.
    """
    import requests

    model = model or OLLAMA_MODEL
    url = f"{OLLAMA_HOST}/api/chat"

    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": temperature},
    }

    try:
        resp = requests.post(url, json=payload, timeout=120)
        resp.raise_for_status()
    except requests.ConnectionError as exc:
        raise ConnectionError(
            f"Cannot reach Ollama at {OLLAMA_HOST}. "
            "Qwen runs on the NGW GPU host, not on this machine: "
            "run scripts/ngw-tunnel.sh (or ssh -L 11434:127.0.0.1:11434 ngw) "
            "in a separate terminal, then retry."
        ) from exc
    return resp.json()["message"]["content"]


# ── RAG pipeline ─────────────────────────────────────────────

RAG_SYSTEM_PROMPT = """You are CholeraWatch, an expert assistant for public health planners.
You answer questions about cholera, flooding, and disease risk in Bangladesh.

RULES:
1. Base your answer ONLY on the provided context passages.
2. Cite your sources using [Source: filename] after each claim.
3. If the context does not contain enough information, say so clearly.
4. Never invent statistics, case numbers, or dates not in the context.
5. If a passage from cholerawatch_live_outlook is given, use it for questions about now or the
   coming months: say what level this time of year usually is, give the latest weather, El Niño
   and river readings it lists, and say plainly that these are the usual seasonal levels because
   current case counts are not published. Do not say you cannot answer.
6. If a passage from cholerawatch_forecast_api is given, it is the research model's forecast for
   the weeks right after the case data end (August 2024), not for today. Use it for questions about
   the model, its forecast or its alarm, and quote its numbers, interval and caveats exactly.
7. Start with the answer. Do not open with phrases like "The context provided" or "Based on the context".
8. This is decision support only — not medical or official guidance."""


def ask(
    question: str,
    n_results: int = 5,
    collection=None,
    model: str | None = None,
    ground_forecasts: bool = True,
) -> dict:
    """
    Full RAG pipeline: retrieve relevant chunks → generate cited answer.

    Args:
        question: User's question.
        n_results: Number of chunks to retrieve.
        collection: ChromaDB collection (auto-loaded if None).
        model: Ollama model name (defaults to config).

    Returns:
        Dict with 'answer', 'sources', 'context_used'.
    """
    # Retrieve; forecast questions also get the model's own forecast as a passage
    from cholerawatch.llm.forecast_context import forecast_source
    from cholerawatch.llm.live_context import live_source
    sources = retrieve(question, collection=collection, n_results=n_results)
    fc = forecast_source(question) if ground_forecasts else None
    if fc is not None:
        sources = [fc] + sources
    # Questions about now / the coming months also get the live outlook, placed first
    lv = live_source(question) if ground_forecasts else None
    if lv is not None:
        sources = [lv] + sources

    # Build context
    context_parts = []
    for i, src in enumerate(sources, 1):
        context_parts.append(f"[{i}] (Source: {src['source']})\n{src['text']}")
    context = "\n\n---\n\n".join(context_parts)

    # Build prompt
    prompt = f"""Context passages:

{context}

---

Question: {question}

Answer the question using ONLY the context above. Cite sources as [Source: filename]."""

    # Generate
    answer = query_ollama(prompt, model=model, system_prompt=RAG_SYSTEM_PROMPT)

    return {
        "answer": answer,
        "sources": sources,
        "context_used": context,
        "question": question,
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logger.info("RAG module ready. Run build_vector_store() then ask('your question').")
