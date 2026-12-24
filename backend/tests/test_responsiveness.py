import asyncio
from types import SimpleNamespace
import pytest
from app import agents, rag
from app.seed import seed_database


@pytest.fixture
def local(monkeypatch):
    seed_database()
    monkeypatch.setattr(agents, "check_ollama_models", lambda: {
        "ollama_online": True, "models": [agents.OLLAMA_FAST_MODEL, agents.OLLAMA_LLM_MODEL]})
    monkeypatch.setattr(rag, "check_ollama_models", lambda: {"ollama_online": False})
    monkeypatch.setattr(agents, "OLLAMA_FIRST_TOKEN_SECONDS", 0.05)
    monkeypatch.setattr(agents, "OLLAMA_TIMEOUT_SECONDS", 0.15)


@pytest.mark.parametrize("mode", ["first_token_timeout", "timeout", "stop", "length", "incomplete", "generation_error"])
def test_response_deadlines(local, monkeypatch, mode):
    closed = []
    class Stub:
        async def astream(self, prompt):
            try:
                if mode == "first_token_timeout":
                    yield SimpleNamespace(content="", response_metadata={})
                    await asyncio.sleep(4)
                yield SimpleNamespace(content="Sample draft", response_metadata={})
                if mode == "timeout":
                    await asyncio.sleep(4)
                if mode == "generation_error":
                    raise RuntimeError("stub failure")
                if mode != "incomplete":
                    yield SimpleNamespace(content="", response_metadata={"done_reason": mode})
            finally:
                closed.append(True)
    monkeypatch.setattr(agents, "_make_llm", lambda *args, **kwargs: Stub())
    packets = list(agents.stream_copilot_query("Suggest study habits", "STU-007"))
    result = packets[-1]
    assert closed and result["done_reason"] == mode
    assert result["truncated"] == (mode == "length")
    if mode in ("stop", "length"):
        assert result["llm_used"] and result["model"] == agents.OLLAMA_FAST_MODEL
    else:
        assert result["model"] == "deterministic-fallback" and not result["llm_used"]
        assert "Sample draft" not in result["answer"]
        assert result["events"][-1]["status"] == "warning"


def test_abort_closes_inflight_generation(local, monkeypatch):
    async def run():
        started = asyncio.Event()
        closed = asyncio.Event()
        class Stub:
            async def astream(self, prompt):
                try:
                    started.set()
                    await asyncio.sleep(10)
                    yield None
                finally:
                    closed.set()
        monkeypatch.setattr(agents, "_make_llm", lambda *args, **kwargs: Stub())
        async def consume():
            return [part async for part in agents.async_stream_copilot_query("Suggest study habits", "STU-007")]
        task = asyncio.create_task(consume())
        await asyncio.wait_for(started.wait(), 3)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert closed.is_set()
    asyncio.run(run())
