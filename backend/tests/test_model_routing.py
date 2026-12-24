from app.config import OLLAMA_FAST_MODEL, OLLAMA_LLM_MODEL
from app.agents import select_llm_model


def test_model_routing():
    models = [OLLAMA_FAST_MODEL, OLLAMA_LLM_MODEL]
    assert select_llm_model("simple", models) == OLLAMA_FAST_MODEL
    assert select_llm_model("detailed_plan", models) == OLLAMA_LLM_MODEL
    assert select_llm_model("detailed_plan", [OLLAMA_FAST_MODEL]) == OLLAMA_FAST_MODEL
    assert select_llm_model("simple", []) is None


def test_offline_policy_and_streaming_graph(monkeypatch):
    from app import agents, rag
    from app.seed import seed_database
    seed_database()
    offline = {"ollama_online": False, "models": [], "embedding_model_available": False}
    monkeypatch.setattr(agents, "check_ollama_models", lambda: offline)
    monkeypatch.setattr(rag, "check_ollama_models", lambda: offline)
    result = rag.RAGService().search("attendance minimum examination eligibility")
    assert result["retrieval_mode"] == "keyword_fallback"
    assert result["documents"] and result["citations"]
    assert all(d["is_demo"] for d in result["documents"])
    output = list(agents.stream_copilot_query("Analyze attendance, marks, and policy and create an improvement plan", "STU-014"))
    done = output[-1]
    assert done["type"] == "done"
    assert set(done["routes"]) >= {"attendance", "performance", "knowledge", "intervention"}
    assert done["citations"]
    assert done["model"] == "verified-tools"
    assert not done["llm_used"]
def test_small_preview_configuration():
    from app import agents, config
    if config.LOW_RESOURCE_PREVIEW:
        assert config.DATA_DIR.name == "preview-small"
        assert config.OLLAMA_FAST_MODEL == config.OLLAMA_LLM_MODEL == "qwen3:0.6b"
        for tier in ("simple", "analytical", "detailed_plan"):
            assert select_llm_model(tier, ["llama3.2:3b", "qwen3:4b-instruct"]) is None
            assert select_llm_model(tier, ["qwen3:0.6b"]) == "qwen3:0.6b"
    else:
        assert config.DATA_DIR.name == "data"
    model = agents._make_llm("orchestrator", model="qwen3:0.6b")
    assert model.reasoning is False
    assert model.num_thread == config.OLLAMA_THREADS
