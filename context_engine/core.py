import os, hashlib
from pathlib import Path
from typing import Dict, Iterable, List, Optional

import chromadb  # persistent local DB  :contentReference[oaicite:13]{index=13}
from chromadb.utils import embedding_functions
from sentence_transformers import SentenceTransformer  # local embeddings  :contentReference[oaicite:14]{index=14}
from langchain_text_splitters import (
    RecursiveCharacterTextSplitter,
    Language,
)  # code-aware splitters  :contentReference[oaicite:15]{index=15}


ROOT = Path(os.environ.get("REPO_DIR", ".")).resolve()
DB_DIR = ROOT / ".maestro" / "chroma"
DB_DIR.mkdir(parents=True, exist_ok=True)

_MODEL = os.environ.get(
    "MAESTRO_EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
)  # fast/quality  :contentReference[oaicite:16]{index=16}
_COLLECTION_NAME = os.environ.get("MAESTRO_COLLECTION", "monorepo")

_LANG = {
    ".py": Language.PYTHON,
    ".ts": Language.TS,
    ".tsx": Language.TS,
    ".js": Language.JS,
    ".jsx": Language.JS,
    ".go": Language.GO,
    ".java": Language.JAVA,
    ".cs": Language.CSHARP,
    ".rs": Language.RUST,
    ".rb": Language.RUBY,
    ".php": Language.PHP,
    ".scala": Language.SCALA,
    ".kt": Language.KOTLIN,
    ".swift": Language.SWIFT,
}


def _collection():
    client = chromadb.PersistentClient(str(DB_DIR))  # disk‑persisted  :contentReference[oaicite:17]{index=17}
    return client.get_or_create_collection(
        name=_COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
        embedding_function=embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=_MODEL
        ),
    )


def _splitter(path: Path):
    lang = _LANG.get(path.suffix.lower())
    if lang:
        return RecursiveCharacterTextSplitter.from_language(
            language=lang, chunk_size=800, chunk_overlap=120
        )
    return RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=120)


def _doc_id(path: Path, idx: int) -> str:
    return hashlib.sha1(f"{path}:{idx}".encode()).hexdigest()


def _read(path: Path) -> Optional[str]:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return None


def index_repo(
    root: Path = ROOT, include: Optional[List[str]] = None, exclude: Optional[List[str]] = None
) -> Dict:
    col = _collection()
    globs = include or [
        "**/*.py",
        "**/*.ts",
        "**/*.tsx",
        "**/*.js",
        "**/*.jsx",
        "**/*.go",
        "**/*.java",
        "**/*.cs",
        "**/*.rs",
    ]
    paths: List[Path] = []
    for g in globs:
        paths += [p for p in root.glob(g) if p.is_file()]
    if exclude:
        excl = set()
        for g in exclude:
            excl |= set(root.glob(g))
        paths = [p for p in paths if p not in excl]
    col.delete(where={})  # full rebuild
    return upsert_files(paths, root)


def upsert_files(paths: Iterable[Path], root: Path = ROOT) -> Dict:
    col = _collection()
    added = 0
    for p in paths:
        text = _read(p)
        if not text:
            continue
        splitter = _splitter(p)
        chunks = splitter.split_text(text)
        ids, docs, metas = [], [], []
        for i, chunk in enumerate(chunks):
            ids.append(_doc_id(p, i))
            docs.append(chunk)
            metas.append(
                {
                    "path": str(p.relative_to(root)),
                    "service": _infer_service(p, root),
                    "ext": p.suffix.lower(),
                }
            )
        if ids:
            col.add(ids=ids, documents=docs, metadatas=metas)
            added += len(ids)
    return {"added": added}


def update_index_for_files(changed: Iterable[Path], root: Path = ROOT) -> Dict:
    col = _collection()
    for p in changed:
        rel = str(p.relative_to(root))
        col.delete(where={"path": {"$eq": rel}})
    return upsert_files(list(changed), root)


def retrieve(query: str, top_k: int = 8, service_filter: Optional[str] = None) -> List[Dict]:
    col = _collection()
    where = {"service": {"$eq": service_filter}} if service_filter else None
    res = col.query(query_texts=[query], n_results=top_k, where=where)
    out = []
    for i in range(len(res["ids"][0])):
        out.append(
            {
                "id": res["ids"][0][i],
                "text": res["documents"][0][i],
                "meta": res["metadatas"][0][i],
            }
        )
    return out


def _infer_service(path: Path, root: Path) -> str:
    parts = path.relative_to(root).parts
    if len(parts) >= 2 and parts[0] in ("services", "apps", "packages"):
        return parts[1]
    return parts[0] if parts else "unknown"


