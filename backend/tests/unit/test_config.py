"""Unit tests: settings validation rules (AC-10, NFR-07).

`Settings.validate()` runs at application startup via `build_state`; every
rule here must fail fast with a typed `ConfigurationError` that never
contains secret values.
"""

from __future__ import annotations

import pytest

from app.core.config import GROQ_PROVIDER, MOCK_PROVIDER, Settings
from app.core.exceptions import ConfigurationError
from tests.conftest import make_settings


class TestProviderRules:
    def test_valid_mock_settings_pass(self):
        make_settings().validate()  # must not raise

    def test_provider_is_normalized_to_lowercase(self):
        settings = make_settings(llm_provider="MOCK")
        settings.validate()
        assert settings.llm_provider == MOCK_PROVIDER

    @pytest.mark.parametrize("provider", ["openai", "", "   ", "groq-ish", "groc"])
    def test_unknown_provider_is_rejected(self, provider: str):
        with pytest.raises(ConfigurationError, match="LLM_PROVIDER"):
            make_settings(llm_provider=provider).validate()

    def test_groq_without_key_is_rejected(self):
        with pytest.raises(ConfigurationError, match="GROQ_API_KEY"):
            make_settings(llm_provider=GROQ_PROVIDER, groq_api_key="").validate()

    def test_groq_with_key_is_accepted(self):
        settings = make_settings(llm_provider=GROQ_PROVIDER, groq_api_key="gsk_test_key")
        settings.validate()
        assert settings.llm_provider == GROQ_PROVIDER

    def test_configuration_error_never_echoes_the_key(self):
        settings = make_settings(llm_provider=GROQ_PROVIDER, groq_api_key="")
        with pytest.raises(ConfigurationError) as exc:
            settings.validate()
        assert "gsk_" not in str(exc.value)


class TestNumericRules:
    @pytest.mark.parametrize(
        "overrides",
        [
            {"chunk_size": 0},
            {"chunk_size": -1},
            {"chunk_overlap": -1},
            {"chunk_overlap": 500},  # equals default chunk_size → not smaller
            {"top_k": 0},
            {"top_k": -3},
            {"max_rag_context_tokens": 0},
            {"max_file_size_mb": 0},
        ],
    )
    def test_invalid_numeric_configuration_is_rejected(self, overrides: dict):
        with pytest.raises(ConfigurationError):
            make_settings(**overrides).validate()

    def test_boundary_values_are_accepted(self):
        make_settings(chunk_size=1, chunk_overlap=0, top_k=1).validate()
        make_settings(chunk_overlap=499).validate()  # just below chunk_size


class TestDerivedValues:
    def test_max_file_size_is_mebibytes(self):
        settings = make_settings(max_file_size_mb=5)
        assert settings.max_file_size_bytes == 5 * 1024 * 1024

    def test_allowed_origins_list_parses_csv(self):
        settings = make_settings(allowed_origins="http://a.test, http://b.test ,")
        assert settings.allowed_origins_list == ["http://a.test", "http://b.test"]

    def test_default_allowed_origin_matches_dev_frontend(self):
        assert Settings(_env_file=None).allowed_origins_list == ["http://localhost:5173", "http://127.0.0.1:5173"]
