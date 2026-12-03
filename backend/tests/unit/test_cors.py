"""CORS origin validation + allowed-origins config (security preserved).

Not allow_origins=['*'] with credentials. Trusted dev origins (localhost +
LAN) supported via configurable ALLOWED_ORIGINS. Existing restrictions kept.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.llm_service import MockLLMService

LOCAL = "http://localhost:5173"
LOOP = "http://127.0.0.1:5173"
LAN = "http://192.168.1.16:5173"  # example LAN; configurable, not hardcoded-only


def _settings(**over):
    return Settings(llm_provider="mock", _env_file=None, **over)


# --- allowed_origins parsing ---------------------------------------------

def test_default_allowed_origins_localhost_and_loopback():
    s = _settings()
    assert s.allowed_origins_list == [LOCAL, LOOP]
    assert s.is_origin_allowed(LOCAL) and s.is_origin_allowed(LOOP)


def test_lan_origin_supported_via_configurable_setting():
    s = _settings(allowed_origins=f"{LOCAL},{LAN}")
    assert s.is_origin_allowed(LAN) is True
    assert LAN in s.allowed_origins_list


def test_disallowed_origin_rejected():
    s = _settings()
    assert s.is_origin_allowed("https://evil.example") is False
    assert s.is_origin_allowed(LAN) is False  # not configured
    assert s.is_origin_allowed("null") is False
    assert s.is_origin_allowed("http://localhost:5173.evil.com") is False
    # no wildcard-all
    assert "*" not in s.allowed_origins_list


def test_existing_cloudflare_restriction_preserved():
    s = _settings()
    assert s.is_origin_allowed("https://abc123.trycloudflare.com") is True
    assert s.is_origin_allowed("http://abc123.trycloudflare.com") is False  # https only
    assert s.is_origin_allowed("https://abc123.trycloudflare.com.evil.com") is False


# --- CORS middleware ------------------------------------------------------

def _client(**over):
    app = create_app(_settings(**over), llm_service=MockLLMService())
    return TestClient(app)


def test_cors_allows_trusted_origin_with_credentials_not_wildcard():
    c = _client()
    r = c.get("/status", headers={"Origin": LOCAL})
    assert r.status_code == 200
    assert r.headers.get("access-control-allow-origin") == LOCAL
    assert r.headers.get("access-control-allow-origin") != "*"
    assert r.headers.get("access-control-allow-credentials") == "true"


def test_cors_rejects_untrusted_origin_no_allow_header():
    c = _client()
    r = c.get("/status", headers={"Origin": "https://evil.example"})
    assert r.status_code == 200  # backend responds; browser would block reading
    assert "access-control-allow-origin" not in r.headers


def test_cors_lan_origin_when_configured():
    c = _client(allowed_origins=f"{LOCAL},{LAN}")
    r = c.get("/status", headers={"Origin": LAN})
    assert r.headers.get("access-control-allow-origin") == LAN


def test_cors_preflight_options():
    c = _client()
    r = c.options(
        "/sessions",
        headers={"Origin": LOCAL, "Access-Control-Request-Method": "POST"},
    )
    assert r.status_code in (200, 204)
    assert r.headers.get("access-control-allow-origin") == LOCAL
    assert r.headers.get("access-control-allow-origin") != "*"
