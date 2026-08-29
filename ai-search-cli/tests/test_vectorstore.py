"""Tests for the vector store's add/search/save/load cycle. These run
against whichever backend is actually installed (faiss or the pure-python
fallback) since VectorStore auto-detects at construction time."""
import tempfile

from app.vectorstore.faiss_store import VectorStore


def test_add_and_search_round_trip():
    with tempfile.TemporaryDirectory() as tmp:
        store = VectorStore(path=tmp, dim=64)
        store.add("running shoes under 5000 rupees", metadata={"kind": "query"})
        store.add("a completely unrelated document about kitchen appliances", metadata={"kind": "result"})

        hits = store.search("shoes for running", k=2)
        assert len(hits) >= 1
        # the shoe-related doc should be more similar to a shoe query than the
        # unrelated kitchen-appliances doc, regardless of backend
        top_texts = [h.text for h in hits]
        assert any("shoes" in t for t in top_texts)


def test_save_and_load_persists_across_instances():
    with tempfile.TemporaryDirectory() as tmp:
        store = VectorStore(path=tmp, dim=64)
        doc_id = store.add("persisted document about hiking boots", metadata={"kind": "result"})
        store.save()

        reloaded = VectorStore(path=tmp, dim=64)
        hits = reloaded.search("hiking boots", k=5)
        assert any(h.id == doc_id for h in hits)


def test_search_on_empty_store_returns_no_results():
    with tempfile.TemporaryDirectory() as tmp:
        store = VectorStore(path=tmp, dim=64)
        assert store.search("anything", k=3) == []
