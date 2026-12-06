import io
import json
import urllib.error
from unittest.mock import patch

import pytest

from app.ml.ki_toolbox_client import KiToolboxClient, KiToolboxError


@pytest.fixture
def client(monkeypatch):
    for key in ("KI_TOOLBOX_BASE_URL", "KI_TOOLBOX_MODEL", "KI_TOOLBOX_EMBEDDING_BASE_URL",
                "KI_TOOLBOX_THINKING_STYLE", "KI_TOOLBOX_JSON_MODE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("KI_TOOLBOX_API_KEY", "test-token-never-print")
    return KiToolboxClient()


def mock_response(content='{"ok": true}', finish="stop"):
    return io.BytesIO(json.dumps({"model": "kit.deepseek-v4-flash", "choices": [
        {"finish_reason": finish, "message": {"content": content}}
    ]}).encode())


@pytest.mark.parametrize("model", ["alias.medium-local", "alias.complex-local"])
def test_alias_payload_and_json_mode_without_qwen_fields(client, model):
    client.model = model
    with patch("urllib.request.urlopen", return_value=mock_response()) as request:
        result = client.chat([{"role": "user", "content": "JSON"}], json_mode=True, enable_thinking=False, max_tokens=5000)
    sent = request.call_args.args[0]
    payload = json.loads(sent.data)
    assert sent.full_url == "https://ki-toolbox.scc.kit.edu/api/chat/completions"
    assert payload["model"] == model
    assert payload["response_format"] == {"type": "json_object"}
    assert "chat_template_kwargs" not in payload and "thinking" not in payload
    assert json.loads(result) == {"ok": True}
    assert client.last_response_metadata["response_model"] == "kit.deepseek-v4-flash"


def test_explicit_legacy_qwen_still_gets_its_parameter(client):
    client.model = "kit.qwen3.5-397b-A17b"
    with patch("urllib.request.urlopen", return_value=mock_response()) as request:
        client.chat([], enable_thinking=False)
    assert json.loads(request.call_args.args[0].data)["chat_template_kwargs"] == {"enable_thinking": False}


def test_non_qwen_thinking_requires_explicit_gateway_configuration(client):
    client.thinking_style = "thinking"
    client.json_mode = "prompt"
    with patch("urllib.request.urlopen", return_value=mock_response()) as request:
        client.chat([], json_mode=True, enable_thinking=False)
    body = json.loads(request.call_args.args[0].data)
    assert body["thinking"] == {"type": "disabled"}
    assert "response_format" not in body


@pytest.mark.parametrize("code", [401, 403, 404, 422, 429, 503])
def test_http_error_keeps_status_but_never_echoes_server_body(client, code):
    private = b'test-token-never-print SECRET_REPORT'
    error = urllib.error.HTTPError("https://example.invalid", code, "error", {}, io.BytesIO(private))
    with patch("urllib.request.urlopen", side_effect=error):
        status = client.connection_status()
    assert status["status"] == "error"
    assert str(code) in status["details"]
    assert "SECRET_REPORT" not in str(status)
    assert "test-token-never-print" not in str(status)


@pytest.mark.parametrize("content,finish", [(None, "stop"), ('{"ok":', "length")])
def test_empty_or_truncated_answers_are_not_accepted(client, content, finish):
    with patch("urllib.request.urlopen", return_value=mock_response(content, finish)):
        with pytest.raises(KiToolboxError):
            client.chat([])


def test_embedding_uses_separate_endpoint_and_keeps_input_order(client):
    client.embedding_base_url = "https://ki-toolbox.scc.kit.edu/api/v1"
    response = {"data": [{"index": 1, "embedding": [2, 3]}, {"index": 0, "embedding": [0, 1]}]}
    with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(response).encode())) as request:
        assert client.embed(["a", "b"]) == [[0., 1.], [2., 3.]]
    assert request.call_args.args[0].full_url.endswith("/api/v1/embeddings")
    assert json.loads(request.call_args.args[0].data)["model"] == "kit.qwen3-embedding-8b"


def test_models_list_uses_get_and_returns_identifiers(client):
    with patch("urllib.request.urlopen", return_value=io.BytesIO(b'{"data":[{"id":"alias.medium-local","name":"Medium Model (Local)"}]}')) as request:
        models = client.list_models()
    assert request.call_args.args[0].get_method() == "GET"
    assert models[0]["id"] == "alias.medium-local"


def test_adapter_marks_new_model_as_unvalidated_transfer(client):
    from app.ml.report_v31_adapter import V31DemoAdapter
    from types import SimpleNamespace
    adapter = V31DemoAdapter(engine=SimpleNamespace(client=client), allow_candidate=True)
    artifact = {"artifact_status": "candidate_after_nested_cv", "feature_set": "all",
                "embedding": {"model": "kit.qwen3-embedding-8b"}}
    with patch.object(adapter, "_load_artifact", return_value=artifact):
        status = adapter.validate_configuration()
    assert status["upstream_compatibility"]["status"] == "unvalidated_model_change"


def test_legacy_inference_import_uses_the_new_client():
    from app.ml.inference_llm import KiToolboxClient as ImportedClient
    assert ImportedClient is KiToolboxClient
