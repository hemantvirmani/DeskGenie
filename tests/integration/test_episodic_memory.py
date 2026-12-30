"""Integration test for episodic memory with the real ChromaDB. Its first run downloads the embedding model."""

from unittest.mock import MagicMock, patch

import pytest

import utils.memory.chroma_client as chroma_client
from utils.memory.episodic import index_episode, retrieve_similar_episodes


@pytest.fixture
def logger(tmp_path):
    """Use an empty memory folder, and collect what is logged."""
    logger = MagicMock()
    with patch.multiple(chroma_client, _client=None, _collection=None, get_memory_dir=lambda: tmp_path), \
         patch("utils.memory.episodic.get_global_logger", return_value=logger):
        yield logger


def test_finds_a_past_chat_by_meaning(logger):
    index_episode("a", "Colours", 0, "My favourite colour is teal", "Noted.")
    index_episode("b", "Bread", 0, "How long does sourdough take to rise?", "About 12 hours.")
    found = retrieve_similar_episodes("Which color do I like best?", top_k=1, threshold=0.3)
    assert [episode["metadata"]["chat_id"] for episode in found] == ["a"]
    logger.warning.assert_not_called()


def test_a_failure_is_logged(logger):
    with patch("utils.memory.chroma_client.get_episodic_collection", side_effect=RuntimeError("boom")):
        index_episode("a", "Colours", 0, "Question", "Answer")
        assert retrieve_similar_episodes("Question") == []
    assert ["boom" in call.args[0] for call in logger.warning.call_args_list] == [True, True]
