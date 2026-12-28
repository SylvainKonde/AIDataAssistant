"""
Registre des fournisseurs, clé API et réglages.

La clé est confiée à CredentialManager (keyring). Le fichier de réglages ne
contient que des choix non sensibles (fournisseur, modèle, option d'envoi).
"""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path

from backend.ai.gemini_provider import GeminiProvider
from backend.ai.provider import AIError, AIProvider
from backend.storage.credential_manager import CredentialManager, CredentialManagerError

logger = logging.getLogger(__name__)

DEFAULT_SETTINGS_PATH = Path(__file__).resolve().parents[2] / "data" / "ai_settings.json"
# Préfixe distinct des identifiants de connexion (« conn-... »).
_CREDENTIAL_PREFIX = "ai-provider:"


class ProviderManager:
    def __init__(self, credentials: CredentialManager | None = None,
                 settings_path: Path | None = None,
                 providers: list[AIProvider] | None = None) -> None:
        self._credentials = credentials or CredentialManager()
        self._path = Path(settings_path or DEFAULT_SETTINGS_PATH)
        self._providers = {p.key: p for p in (providers or [GeminiProvider()])}
        self._lock = threading.Lock()
        self._settings = {"provider": next(iter(self._providers)),
                          "model": "", "sendResults": False}
        try:
            stored = json.loads(self._path.read_text(encoding="utf-8"))
            for name, default in self._settings.items():
                if isinstance(stored.get(name), type(default)):
                    self._settings[name] = stored[name]
        except (OSError, ValueError, AttributeError):
            pass
        if self._settings["provider"] not in self._providers:
            self._settings["provider"] = next(iter(self._providers))

    @property
    def provider(self) -> AIProvider:
        return self._providers[self._settings["provider"]]

    @property
    def model(self) -> str:
        return self._settings["model"]

    @property
    def send_results(self) -> bool:
        return self._settings["sendResults"]

    def set_option(self, name: str, value: object) -> None:
        with self._lock:
            self._settings[name] = value
            try:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                self._path.write_text(json.dumps(self._settings), encoding="utf-8")
            except OSError:
                logger.warning("Réglages IA non enregistrés.")

    # ---------------------------- Clé API -----------------------------
    def _credential_id(self) -> str:
        return _CREDENTIAL_PREFIX + self.provider.key

    def api_key(self) -> str:
        try:
            key = self._credentials.get_password(self._credential_id())
        except CredentialManagerError as exc:
            raise AIError("vault", str(exc)) from None
        if not key:
            raise AIError("not_configured", "Aucune clé API : configurez Gemini d'abord.")
        return key

    def has_api_key(self) -> bool:
        try:
            return bool(self.api_key())
        except AIError:
            return False

    def save_api_key(self, key: str) -> None:
        key = (key or "").strip()
        if len(key) < 10 or any(c.isspace() for c in key):
            raise AIError("invalid_key", "Cette clé API n'a pas un format valide.")
        try:
            self._credentials.save_password(self._credential_id(), key)
        except CredentialManagerError as exc:
            raise AIError("vault", str(exc)) from None

    def delete_api_key(self) -> None:
        try:
            self._credentials.delete_password(self._credential_id())
        except CredentialManagerError as exc:
            raise AIError("vault", str(exc)) from None

    # ----------------------------- Modèle -----------------------------
    def resolve_model(self, api_key: str) -> str:
        """Modèle configuré, sinon choisi parmi ceux du compte et mémorisé."""
        if not self.model:
            name = self.provider.default_model(self.provider.list_models(api_key))
            if not name:
                raise AIError("model_not_found", "Aucun modèle de génération disponible.")
            self.set_option("model", name)
        return self.model

    def test(self) -> list[str]:
        """Liste les modèles puis fait un appel minimal avec le modèle retenu."""
        key = self.api_key()
        models = self.provider.list_models(key)
        if not models:
            raise AIError("model_not_found", "Aucun modèle de génération disponible.")
        if self.model not in models:
            self.set_option("model", self.provider.default_model(models))
        self.provider.generate(key, self.model, "Réponds en un mot.", "Réponds : OK")
        return models
