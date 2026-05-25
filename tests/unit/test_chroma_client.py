"""Unit tests for utils/memory/chroma_client.py without real ChromaDB."""

import sys
import types
from unittest.mock import MagicMock, patch

import utils.memory.chroma_client as chroma_client


def _reset_chroma_singletons() -> None:
    chroma_client._client = None
    chroma_client._collection = None


class TestGetEpisodicCollection:
    def setup_method(self):
        _reset_chroma_singletons()

    def teardown_method(self):
        _reset_chroma_singletons()

    def test_returns_existing_collection_without_importing_chromadb(self):
        existing = object()
        chroma_client._collection = existing
        with patch.dict(sys.modules, {"chromadb": None}):
            assert chroma_client.get_episodic_collection() is existing

    def test_initializes_persistent_client_and_collection(self, tmp_path):
        collection = object()
        fake_client = MagicMock()
        fake_client.get_or_create_collection.return_value = collection
        fake_chromadb = types.SimpleNamespace(PersistentClient=MagicMock(return_value=fake_client))

        with patch.dict(sys.modules, {"chromadb": fake_chromadb}), \
             patch("utils.memory.chroma_client.get_memory_dir", return_value=tmp_path):
            result = chroma_client.get_episodic_collection()

        assert result is collection
        fake_chromadb.PersistentClient.assert_called_once_with(path=str(tmp_path / "chroma"))
        fake_client.get_or_create_collection.assert_called_once_with(
            name="episodic",
            metadata={"hnsw:space": "cosine"},
        )

    def test_second_call_reuses_cached_collection(self, tmp_path):
        collection = object()
        fake_client = MagicMock()
        fake_client.get_or_create_collection.return_value = collection
        fake_chromadb = types.SimpleNamespace(PersistentClient=MagicMock(return_value=fake_client))

        with patch.dict(sys.modules, {"chromadb": fake_chromadb}), \
             patch("utils.memory.chroma_client.get_memory_dir", return_value=tmp_path):
            first = chroma_client.get_episodic_collection()
            second = chroma_client.get_episodic_collection()

        assert first is second is collection
        fake_chromadb.PersistentClient.assert_called_once()
