from __future__ import annotations

import logging
import re
from collections import Counter
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from pypdf import PdfReader

from .config import (
    CHROMA_DIR,
    OLLAMA_BASE_URL,
    OLLAMA_EMBED_MODEL,
    POLICIES_DIR,
)
from .database import db_session

logger = logging.getLogger(__name__)


def _chunk_text(text: str, chunk_size: int = 700, overlap: int = 120) -> List[str]:
    clean = "\n".join(line.strip() for line in text.splitlines()).strip()
    if not clean:
        return []
    chunks: List[str] = []
    start = 0
    length = len(clean)
    while start < length:
        end = min(length, start + chunk_size)
        if end < length:
            split_at = clean.rfind("\n", start, end)
            if split_at == -1 or split_at <= start + chunk_size // 2:
                split_at = clean.rfind(" ", start, end)
            if split_at != -1 and split_at > start + chunk_size // 2:
                end = split_at
        piece = clean[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= length:
            break
        start = max(start + 1, end - overlap)
    return chunks


def _extract_text_from_file(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".txt":
        return path.read_text(encoding="utf-8", errors="ignore")
    if suffix == ".pdf":
        reader = PdfReader(str(path))
        pages = []
        for idx, page in enumerate(reader.pages, start=1):
            content = (page.extract_text() or "").strip()
            if content:
                pages.append(f"[Page {idx}]\n{content}")
        return "\n\n".join(pages)
    raise ValueError(f"Unsupported file type: {suffix}")


def check_ollama_models() -> Dict[str, Any]:
    """Check if Ollama is reachable and which required models are available."""
    try:
        with httpx.Client(timeout=4.0) as client:
            resp = client.get(f"{OLLAMA_BASE_URL}/api/tags")
            resp.raise_for_status()
            data = resp.json()
        models = [m.get("name", "") for m in data.get("models", [])]
        has_embed = any(
            m == OLLAMA_EMBED_MODEL or m.startswith(f"{OLLAMA_EMBED_MODEL}:")
            for m in models
        )
        return {
            "ollama_online": True,
            "models": models,
            "embedding_model_available": has_embed,
            "embedding_model": OLLAMA_EMBED_MODEL,
        }
    except Exception as exc:
        return {
            "ollama_online": False,
            "models": [],
            "embedding_model_available": False,
            "embedding_model": OLLAMA_EMBED_MODEL,
            "error": str(exc),
        }


class RAGService:
    def __init__(self) -> None:
        self._vectorstore = None
        self._embeddings = None
        self._initialized = False
        self._init_error: Optional[str] = None
        self._collection_name = "acados_policies"

    @property
    def is_ready(self) -> bool:
        return self._initialized and self._vectorstore is not None

    @property
    def status(self) -> Dict[str, Any]:
        return {
            "ready": self.is_ready,
            "collection": self._collection_name,
            "embedding_model": OLLAMA_EMBED_MODEL,
            "error": self._init_error,
            "retrieval_mode": "semantic" if self.is_ready else "keyword_fallback",
        }

    def initialize(self, index_existing: bool = True) -> Dict[str, Any]:
        """Verify embedding model availability before initializing ChromaDB."""
        health = check_ollama_models()
        if not health["ollama_online"]:
            self._init_error = "Ollama service is unavailable. Policy RAG is paused until Ollama starts."
            self._initialized = False
            logger.warning(self._init_error)
            return self.status

        if not health["embedding_model_available"]:
            self._init_error = (
                f"Embedding model '{OLLAMA_EMBED_MODEL}' is not installed in Ollama. "
                f"Run: ollama pull {OLLAMA_EMBED_MODEL}"
            )
            self._initialized = False
            logger.warning(self._init_error)
            return self.status

        try:
            from langchain_ollama import OllamaEmbeddings
            from langchain_chroma import Chroma

            self._embeddings = OllamaEmbeddings(
                model=OLLAMA_EMBED_MODEL,
                base_url=OLLAMA_BASE_URL,
            )
            self._vectorstore = Chroma(
                collection_name=self._collection_name,
                embedding_function=self._embeddings,
                persist_directory=str(CHROMA_DIR),
            )
            self._initialized = True
            self._init_error = None

            if index_existing:
                self.sync_unindexed_policies()
        except Exception as exc:
            self._initialized = False
            self._init_error = f"Failed to initialize ChromaDB RAG: {exc}"
            logger.exception(self._init_error)

        return self.status

    def sync_unindexed_policies(self) -> None:
        if not self.is_ready:
            return
        with db_session() as conn:
            rows = conn.execute(
                "SELECT id, filename, title, category, is_demo, chunk_count FROM policies"
            ).fetchall()

        for row in rows:
            if row["chunk_count"] and row["chunk_count"] > 0:
                continue
            path = POLICIES_DIR / row["filename"]
            if not path.exists():
                continue
            try:
                count = self._index_file(
                    policy_id=row["id"],
                    path=path,
                    title=row["title"],
                    category=row["category"],
                    is_demo=bool(row["is_demo"]),
                )
                with db_session() as conn:
                    conn.execute(
                        "UPDATE policies SET chunk_count = ? WHERE id = ?",
                        (count, row["id"]),
                    )
            except Exception as exc:
                logger.warning("Failed to index policy %s: %s", row["filename"], exc)

    def _index_file(
        self,
        policy_id: str,
        path: Path,
        title: str,
        category: str,
        is_demo: bool,
    ) -> int:
        if not self.is_ready:
            return 0
        text = _extract_text_from_file(path)
        chunks = _chunk_text(text)
        if not chunks:
            return 0

        from langchain_core.documents import Document

        docs = [
            Document(
                page_content=chunk,
                metadata={
                    "policy_id": policy_id,
                    "filename": path.name,
                    "title": title,
                    "category": category,
                    "is_demo": is_demo,
                    "chunk_index": idx + 1,
                    "source": f"{title} ({path.name}, chunk {idx + 1})",
                },
            )
            for idx, chunk in enumerate(chunks)
        ]
        ids = [f"{policy_id}::chunk-{idx + 1}" for idx in range(len(chunks))]
        # Remove any old chunks with this policy_id before adding
        try:
            self._vectorstore.delete(where={"policy_id": policy_id})
        except Exception:
            pass
        self._vectorstore.add_documents(docs, ids=ids)
        return len(docs)

    def ingest_uploaded_file(
        self,
        filename: str,
        content: bytes,
        title: Optional[str] = None,
        category: str = "Institutional Policy",
    ) -> Dict[str, Any]:
        safe_name = Path(filename).name.replace(" ", "_")
        policy_id = f"POL-{uuid.uuid4().hex[:8].upper()}"
        dest_name = f"{policy_id}_{safe_name}"
        dest_path = POLICIES_DIR / dest_name
        dest_path.write_bytes(content)

        doc_title = (title or Path(filename).stem.replace("_", " ").replace("-", " ").title()).strip()
        # Validate extractable text before saving
        text = _extract_text_from_file(dest_path)
        if not text.strip():
            dest_path.unlink(missing_ok=True)
            raise ValueError("Uploaded document contains no extractable text.")

        chunk_count = 0
        if not self.is_ready:
            self.initialize(index_existing=False)
        if self.is_ready:
            chunk_count = self._index_file(
                policy_id=policy_id,
                path=dest_path,
                title=doc_title,
                category=category,
                is_demo=False,
            )

        uploaded_at = datetime.now(timezone.utc).isoformat()
        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO policies (id, filename, title, category, is_demo, chunk_count, file_size, uploaded_at)
                VALUES (?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (policy_id, dest_name, doc_title, category, chunk_count, len(content), uploaded_at),
            )

        return {
            "id": policy_id,
            "filename": dest_name,
            "title": doc_title,
            "category": category,
            "is_demo": False,
            "chunk_count": chunk_count,
            "file_size": len(content),
            "uploaded_at": uploaded_at,
            "rag_ready": self.is_ready,
        }

    def delete_policy(self, policy_id: str) -> bool:
        with db_session() as conn:
            row = conn.execute("SELECT filename FROM policies WHERE id = ?", (policy_id,)).fetchone()
            if not row:
                return False
            filename = row["filename"]
            conn.execute("DELETE FROM policies WHERE id = ?", (policy_id,))

        path = POLICIES_DIR / filename
        if path.exists():
            path.unlink(missing_ok=True)

        if self.is_ready:
            try:
                self._vectorstore.delete(where={"policy_id": policy_id})
            except Exception as exc:
                logger.warning("Could not delete vectors for %s: %s", policy_id, exc)
        return True

    def _keyword_search(self, query: str, k: int = 4) -> Dict[str, Any]:
        """Offline retrieval over authorized policy documents, not semantic embeddings."""
        stopwords = {"a", "an", "the", "is", "are", "of", "to", "for", "and", "or", "in", "my", "me", "i", "what", "how", "does", "can", "about", "please", "according", "college", "tell"}
        terms = {word for word in re.findall(r"[a-z0-9]+", query.lower()) if word not in stopwords and len(word) > 1}
        ranked = []
        with db_session() as conn:
            rows = conn.execute("SELECT id, filename, title, category, is_demo FROM policies").fetchall()
        for row in rows:
            path = POLICIES_DIR / Path(row["filename"]).name
            if not path.is_file():
                continue
            try:
                chunks = _chunk_text(_extract_text_from_file(path))
            except Exception:
                logger.warning("Unable to extract policy %s", path.name)
                continue
            for idx, chunk in enumerate(chunks, 1):
                tokens = Counter(re.findall(r"[a-z0-9]+", chunk.lower()))
                title_terms = set(re.findall(r"[a-z0-9]+", row["title"].lower()))
                shared = terms.intersection(tokens)
                if not shared:
                    continue
                score = (sum(1 + min(tokens[t], 3) * 0.1 + (0.3 if t in title_terms else 0) for t in shared)) / max(1, len(terms) * 1.6)
                ranked.append((score, {"title": row["title"], "filename": path.name, "category": row["category"],
                    "is_demo": bool(row["is_demo"]), "chunk_index": idx, "source": f"{row['title']} ({path.name}, chunk {idx})",
                    "relevance": round(min(score,1),3), "content": chunk, "retrieval_mode": "keyword_fallback"}))
        docs = [doc for _,doc in sorted(ranked, key=lambda item: item[0], reverse=True)[:max(1,min(k,10))]]
        citations = [{key:doc[key] for key in ("title","filename","chunk_index","source","relevance","is_demo","retrieval_mode")} for doc in docs]
        return {"available": True, "retrieval_mode": "keyword_fallback", "error": None,
            "warning": "Semantic vector search unavailable; using local keyword retrieval.",
            "documents": docs, "citations": citations, "has_relevant_evidence": bool(docs)}

    def search(self, query: str, k: int = 4) -> Dict[str, Any]:
        if not self.is_ready:
            self.initialize(index_existing=True)

        if not self.is_ready:
            return self._keyword_search(query, k)

        try:
            results = self._vectorstore.similarity_search_with_score(query, k=k)
        except Exception as exc:
            logger.warning("Semantic search failed; using keyword retrieval: %s", exc)
            return self._keyword_search(query, k)

        docs: List[Dict[str, Any]] = []
        citations: List[Dict[str, Any]] = []
        for doc, distance in results:
            # Lower L2/cosine distance means higher relevance
            relevance = round(max(0.0, 1.0 / (1.0 + float(distance))), 3)
            meta = doc.metadata or {}
            docs.append({
                "title": meta.get("title", "Unknown Document"),
                "filename": meta.get("filename", ""),
                "category": meta.get("category", "Policy"),
                "is_demo": bool(meta.get("is_demo", False)),
                "chunk_index": meta.get("chunk_index", 0),
                "source": meta.get("source", meta.get("filename", "")),
                "relevance": relevance,
                "content": doc.page_content,
            })
            citations.append({
                "title": meta.get("title", "Unknown Document"),
                "filename": meta.get("filename", ""),
                "chunk_index": meta.get("chunk_index", 0),
                "source": meta.get("source", meta.get("filename", "")),
                "relevance": relevance,
                "is_demo": bool(meta.get("is_demo", False)),
            })

        return {
            "available": True,
            "retrieval_mode": "semantic",
            "error": None,
            "documents": docs,
            "citations": citations,
            "has_relevant_evidence": len(docs) > 0,
        }


rag_service = RAGService()
