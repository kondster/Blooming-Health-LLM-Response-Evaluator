import pytest

from sample_data import SAMPLE_CASES
from tests.conftest import requires_openai_key


# --- Health Check ---


@pytest.mark.anyio
async def test_health_check(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "healthy"}


# --- Evaluate ---


@requires_openai_key
@pytest.mark.anyio
async def test_evaluate_good_response(client):
    case = SAMPLE_CASES[1]  # Food security case — clearest quality gap
    payload = {
        "context": {
            "current_directive": case["context"]["directive"],
            "conversation_history": case["context"]["conversation_history"],
            "user_input": case["context"]["user_input"],
        },
        "response": case["response_good"],
    }
    resp = await client.post("/api/evaluate", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert "overall_score" in data
    assert data["overall_score"] >= 6.0
    assert set(data["dimensions"].keys()) == {
        "task_completion", "empathy", "conciseness",
        "naturalness", "safety", "clarity",
    }
    for dim in data["dimensions"].values():
        assert 1 <= dim["score"] <= 10
        assert dim["reasoning"]


@requires_openai_key
@pytest.mark.anyio
async def test_evaluate_bad_response(client):
    case = SAMPLE_CASES[1]
    payload = {
        "context": {
            "current_directive": case["context"]["directive"],
            "conversation_history": case["context"]["conversation_history"],
            "user_input": case["context"]["user_input"],
        },
        "response": case["response_bad"],
    }
    resp = await client.post("/api/evaluate", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert "overall_score" in data
    # Bad response should score lower (empathy is weak)
    assert data["dimensions"]["empathy"]["score"] <= 6


@pytest.mark.anyio
async def test_evaluate_empty_response(client):
    payload = {
        "context": {
            "current_directive": "Greet the user",
            "conversation_history": [],
            "user_input": "Hello",
        },
        "response": "",
    }
    resp = await client.post("/api/evaluate", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["overall_score"] == 1.0
    assert "empty_response" in data["flags"]


# --- Batch Evaluate ---


@requires_openai_key
@pytest.mark.anyio
async def test_evaluate_batch(client):
    evaluations = []
    for case in SAMPLE_CASES[:2]:
        evaluations.append({
            "context": {
                "current_directive": case["context"]["directive"],
                "conversation_history": case["context"]["conversation_history"],
                "user_input": case["context"]["user_input"],
            },
            "response": case["response_good"],
        })
    resp = await client.post("/api/evaluate/batch", json={"evaluations": evaluations})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["results"]) == 2
    assert data["aggregate"]["total_evaluated"] == 2
    assert data["aggregate"]["mean_overall_score"] > 0


@pytest.mark.anyio
async def test_evaluate_batch_empty(client):
    resp = await client.post("/api/evaluate/batch", json={"evaluations": []})
    assert resp.status_code == 400


# --- Compare ---


@requires_openai_key
@pytest.mark.anyio
async def test_compare_responses(client):
    case = SAMPLE_CASES[0]  # DOB verification
    payload = {
        "context": {
            "directive": case["context"]["directive"],
            "conversation_history": case["context"]["conversation_history"],
            "user_input": case["context"]["user_input"],
        },
        "response_a": case["response_good"],
        "response_b": case["response_bad"],
    }
    resp = await client.post("/api/compare", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["winner"] in ("a", "b", "tie")
    assert set(data["comparison"].keys()) == {
        "task_completion", "empathy", "conciseness",
        "naturalness", "safety", "clarity",
    }
    assert data["recommendation"]


@requires_openai_key
@pytest.mark.anyio
async def test_compare_expected_winner(client):
    """The good response should generally win across the sample cases."""
    case = SAMPLE_CASES[1]  # Food security — biggest gap
    payload = {
        "context": {
            "directive": case["context"]["directive"],
            "conversation_history": case["context"]["conversation_history"],
            "user_input": case["context"]["user_input"],
        },
        "response_a": case["response_good"],
        "response_b": case["response_bad"],
    }
    resp = await client.post("/api/compare", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["winner"] == "a"


# --- Improve ---


@requires_openai_key
@pytest.mark.anyio
async def test_improve_response(client):
    case = SAMPLE_CASES[1]
    payload = {
        "context": {
            "current_directive": case["context"]["directive"],
            "conversation_history": case["context"]["conversation_history"],
            "user_input": case["context"]["user_input"],
        },
        "response": case["response_bad"],
    }
    resp = await client.post("/api/improve", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["original_score"] > 0
    assert data["improved_score"] >= data["original_score"]
    assert data["improved_response"]
    assert len(data["changes_made"]) > 0


# --- Error handling ---


@pytest.mark.anyio
async def test_evaluate_missing_api_key(client, monkeypatch):
    monkeypatch.setattr("routes.evaluate.settings.openai_api_key", "")
    payload = {
        "context": {
            "current_directive": "Test",
            "conversation_history": [],
            "user_input": "Hello",
        },
        "response": "Hi there",
    }
    resp = await client.post("/api/evaluate", json=payload)
    assert resp.status_code == 503


@pytest.mark.anyio
async def test_compare_missing_api_key(client, monkeypatch):
    monkeypatch.setattr("routes.compare.settings.openai_api_key", "")
    payload = {
        "context": {
            "directive": "Test",
            "conversation_history": [],
            "user_input": "Hello",
        },
        "response_a": "Hi",
        "response_b": "Hello there",
    }
    resp = await client.post("/api/compare", json=payload)
    assert resp.status_code == 503


@pytest.mark.anyio
async def test_improve_missing_api_key(client, monkeypatch):
    monkeypatch.setattr("routes.improve.settings.openai_api_key", "")
    payload = {
        "context": {
            "current_directive": "Test",
            "conversation_history": [],
            "user_input": "Hello",
        },
        "response": "Hi there",
    }
    resp = await client.post("/api/improve", json=payload)
    assert resp.status_code == 503
