"""JSON conversation memory + LlamaIndex vector memory for long-term recall."""

import json
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

from config import MEMORY_FILE, VECTOR_DB_DIR, USE_LOCAL_EMBEDDINGS, EMBEDDING_MODEL

# Lazy imports for LlamaIndex (to avoid heavy load at startup)
_llama_loaded = False
_vector_index = None
_embedding_model = None

def _load_llama_components():
    global _llama_loaded, _vector_index, _embedding_model
    if _llama_loaded:
        return
    try:
        from llama_index.core import VectorStoreIndex, Document, StorageContext
        from llama_index.vector_stores.chroma import ChromaVectorStore
        from llama_index.embeddings.huggingface import HuggingFaceEmbedding
        from llama_index.embeddings.openai import OpenAIEmbedding
        import chromadb
        
        # Embedding model
        if USE_LOCAL_EMBEDDINGS:
            _embedding_model = HuggingFaceEmbedding(model_name=EMBEDDING_MODEL)
        else:
            _embedding_model = OpenAIEmbedding()  # requires OpenAI key
            
        # ChromaDB client
        chroma_client = chromadb.PersistentClient(path=str(VECTOR_DB_DIR))
        chroma_collection = chroma_client.get_or_create_collection("ikonya_memory")
        vector_store = ChromaVectorStore(chroma_collection=chroma_collection)
        storage_context = StorageContext.from_defaults(vector_store=vector_store)
        
        # Build index from existing JSON memory if needed
        docs = []
        mem = _load_json_memory()
        for entry in mem.get("conversation", []):
            text = f"User: {entry['user']}\nAssistant: {entry['ai']}\nTime: {entry['timestamp']}"
            docs.append(Document(text=text, metadata={"timestamp": entry['timestamp']}))
        if docs:
            _vector_index = VectorStoreIndex.from_documents(
                docs, storage_context=storage_context, embed_model=_embedding_model
            )
        else:
            _vector_index = VectorStoreIndex.from_documents(
                [], storage_context=storage_context, embed_model=_embedding_model
            )
        _llama_loaded = True
    except ImportError as e:
        print(f"LlamaIndex components not fully installed: {e}. Vector memory disabled.")
        _vector_index = None

def _load_json_memory():
    if MEMORY_FILE.exists():
        with open(MEMORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"conversation": [], "preferences": {}}

def _save_json_memory(data):
    with open(MEMORY_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def add_to_conversation_memory(user_msg: str, ai_msg: str):
    """Store conversation in JSON and optionally in vector DB."""
    mem = _load_json_memory()
    entry = {
        "user": user_msg,
        "ai": ai_msg,
        "timestamp": datetime.now().isoformat()
    }
    mem["conversation"].append(entry)
    # Keep last 200 entries in JSON
    if len(mem["conversation"]) > 200:
        mem["conversation"] = mem["conversation"][-200:]
    _save_json_memory(mem)
    
    # Also add to vector index if available
    if _llama_loaded and _vector_index:
        try:
            from llama_index.core import Document
            doc = Document(text=f"User: {user_msg}\nAssistant: {ai_msg}", metadata={"timestamp": entry["timestamp"]})
            _vector_index.insert(doc)
        except Exception as e:
            print(f"Vector insert error: {e}")

def recall_relevant_context(query: str, top_k: int = 3) -> str:
    """Search vector memory for similar past conversations."""
    _load_llama_components()
    if not _vector_index:
        return ""
    try:
        retriever = _vector_index.as_retriever(similarity_top_k=top_k)
        nodes = retriever.retrieve(query)
        if not nodes:
            return ""
        context = "Relevant past conversations:\n"
        for node in nodes:
            context += f"- {node.text[:300]}...\n"
        return context
    except Exception as e:
        print(f"Recall error: {e}")
        return ""

def get_recent_conversation(limit: int = 10) -> List[Dict]:
    """Get recent conversation from JSON."""
    mem = _load_json_memory()
    return mem["conversation"][-limit:]

def set_user_preference(key: str, value: Any):
    mem = _load_json_memory()
    mem["preferences"][key] = value
    _save_json_memory(mem)

def get_user_preference(key: str, default=None):
    mem = _load_json_memory()
    return mem["preferences"].get(key, default)

def get_memory_system():
    """Return a dict with methods for external use."""
    return {
        "add": add_to_conversation_memory,
        "recall": recall_relevant_context,
        "recent": get_recent_conversation,
        "set_pref": set_user_preference,
        "get_pref": get_user_preference
    }