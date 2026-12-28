"""
Contrat commun à tous les fournisseurs d'IA.

Un fournisseur ne fait que dialoguer avec son API. Les consignes, le contexte
et la sécurité SQL restent dans le cœur (assistant_service) : ajouter OpenAI,
Claude ou Groq consiste à écrire une classe et à l'inscrire au gestionnaire.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class AIError(Exception):
    """Erreur contrôlée : le message (en français) ne contient jamais de secret."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class AIProvider(ABC):
    key: str = ""
    label: str = ""

    @abstractmethod
    def is_available(self) -> bool:
        """Vrai si la bibliothèque du fournisseur est installée."""

    @abstractmethod
    def list_models(self, api_key: str) -> list[str]:
        """Modèles de génération de texte proposés à ce compte."""

    @abstractmethod
    def default_model(self, models: list[str]) -> str:
        """Choix par défaut parmi les modèles listés."""

    @abstractmethod
    def generate(self, api_key: str, model: str, system: str, prompt: str,
                 json_schema: dict[str, Any] | None = None) -> str:
        """Retourne le texte produit (JSON si `json_schema` est fourni)."""
