"""Fournisseur Google Gemini (SDK officiel google-genai)."""

from __future__ import annotations

import logging
import re
from contextlib import contextmanager
from typing import Any, Iterator

from backend.ai.provider import AIError, AIProvider

try:
    from google import genai
    from google.genai import errors, types
except ImportError:
    genai = None

logger = logging.getLogger(__name__)

_TIMEOUT_MS = 60_000
_EXCLUDED = ("embedding", "image", "tts", "audio", "live", "robotics", "computer")


class GeminiProvider(AIProvider):
    key = "gemini"
    label = "Google Gemini"

    def __init__(self, base_url: str | None = None, timeout_ms: int = _TIMEOUT_MS) -> None:
        # base_url ne sert qu'aux vérifications avec un serveur local.
        self._base_url = base_url
        self._timeout_ms = timeout_ms

    def is_available(self) -> bool:
        return genai is not None

    @contextmanager
    def _client(self, api_key: str) -> Iterator[Any]:
        """Client éphémère ; toute erreur est traduite sans reprendre son texte."""
        if genai is None:
            raise AIError("sdk_missing",
                          "Le paquet google-genai n'est pas installé dans cet environnement.")
        client = None
        try:
            options = types.HttpOptions(
                timeout=self._timeout_ms, base_url=self._base_url,
                retry_options=types.HttpRetryOptions(attempts=1))
            client = genai.Client(api_key=api_key, vertexai=False, http_options=options)
            yield client
        except AIError:
            raise
        except Exception as exc:  # noqa: BLE001
            error = self._translate(exc)
            logger.warning("Appel Gemini en échec : code=%s type=%s",
                           error.code, type(exc).__name__)
            raise error from None
        finally:
            if client is not None:
                client.close()

    @staticmethod
    def _translate(exc: Exception) -> AIError:
        if isinstance(exc, errors.APIError):
            status = exc.code
            detail = f"{exc.status} {exc.message} {exc.details}".lower()
            if status in (401, 403) or "api_key_invalid" in detail or "api key not valid" in detail:
                return AIError("invalid_key", "Clé API Gemini refusée. Vérifiez-la ou remplacez-la.")
            if status == 429:
                return AIError("quota", "Quota Gemini dépassé. Patientez avant de réessayer.")
            if status == 404:
                return AIError("model_not_found",
                               "Ce modèle Gemini n'est pas disponible. Choisissez-en un autre.")
            if status == 504:
                return AIError("timeout", "Gemini n'a pas répondu à temps.")
            if status >= 500:
                return AIError("server", "Le service Gemini est momentanément indisponible.")
            return AIError("request_refused", f"Gemini a refusé la demande (code {status}).")
        name = type(exc).__name__.lower()
        if "timeout" in name:
            return AIError("timeout", "Gemini n'a pas répondu à temps.")
        if "connect" in name or "network" in name or "transport" in name:
            return AIError("network", "Impossible de joindre Gemini. Vérifiez la connexion Internet.")
        return AIError("unexpected", f"Erreur inattendue avec Gemini ({type(exc).__name__}).")

    def list_models(self, api_key: str) -> list[str]:
        with self._client(api_key) as client:
            names = []
            for model in client.models.list():
                name = (model.name or "").removeprefix("models/")
                if ("generateContent" in (model.supported_actions or [])
                        and name.startswith("gemini")
                        and not any(word in name for word in _EXCLUDED)):
                    names.append(name)
        return sorted(set(names))

    def default_model(self, models: list[str]) -> str:
        """Le « flash » stable le plus récent, sans nom de modèle codé en dur."""
        for suffix in ("flash", "flash-lite", "pro"):
            found = []
            for name in models:
                match = re.fullmatch(rf"gemini-(\d+(?:\.\d+)*)-{suffix}", name)
                if match:
                    found.append((tuple(map(int, match[1].split("."))), name))
            if found:
                return max(found)[1]
        return models[0] if models else ""

    def generate(self, api_key: str, model: str, system: str, prompt: str,
                 json_schema: dict[str, Any] | None = None) -> str:
        with self._client(api_key) as client:
            config = types.GenerateContentConfig(
                system_instruction=system,
                response_mime_type="application/json" if json_schema else None,
                response_json_schema=json_schema)
            response = client.models.generate_content(
                model=model, contents=prompt, config=config)
            text = response.text
        if not text:
            raise AIError("empty_response", "Gemini n'a retourné aucune réponse (vide ou bloquée).")
        return text
