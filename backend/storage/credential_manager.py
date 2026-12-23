
"""
AI Data Assistant - Gestionnaire sécurisé des identifiants.

Rôle :
    - stocker les mots de passe dans le coffre sécurisé du système ;
    - récupérer les mots de passe à partir de l'identifiant d'une connexion ;
    - supprimer les identifiants lorsqu'une connexion est supprimée.

Le stockage est confié à keyring.
Sous Windows, keyring utilise le Gestionnaire d'informations
d'identification Windows lorsque ce backend est disponible.
"""

from __future__ import annotations

import keyring
from keyring.errors import KeyringError


class CredentialManagerError(Exception):
    """Erreur contrôlée liée à la gestion des identifiants."""


class CredentialManager:
    """Gère les mots de passe sans les stocker dans SQLite."""

    SERVICE_NAME = "AIDataAssistant"

    def save_password(self, connection_id: str, password: str) -> None:
        """Enregistre ou remplace le mot de passe d'une connexion."""

        if not isinstance(connection_id, str) or not connection_id.strip():
            raise CredentialManagerError("Identifiant de connexion invalide.")

        if not isinstance(password, str) or password == "":
            raise CredentialManagerError("Le mot de passe est invalide.")

        try:
            keyring.set_password(
                self.SERVICE_NAME,
                connection_id,
                password,
            )
        except KeyringError as exc:
            raise CredentialManagerError(
                "Impossible d'enregistrer le mot de passe dans le coffre sécurisé."
            ) from exc

    def get_password(self, connection_id: str) -> str | None:
        """Récupère le mot de passe d'une connexion."""

        if not isinstance(connection_id, str) or not connection_id.strip():
            raise CredentialManagerError("Identifiant de connexion invalide.")

        try:
            return keyring.get_password(
                self.SERVICE_NAME,
                connection_id,
            )
        except KeyringError as exc:
            raise CredentialManagerError(
                "Impossible de récupérer le mot de passe du coffre sécurisé."
            ) from exc

    def delete_password(self, connection_id: str) -> None:
        """Supprime le mot de passe d'une connexion."""

        if not isinstance(connection_id, str) or not connection_id.strip():
            raise CredentialManagerError("Identifiant de connexion invalide.")

        try:
            keyring.delete_password(
                self.SERVICE_NAME,
                connection_id,
            )
        except keyring.errors.PasswordDeleteError:
            # Le mot de passe n'existe déjà plus : rien à supprimer.
            return
        except KeyringError as exc:
            raise CredentialManagerError(
                "Impossible de supprimer le mot de passe du coffre sécurisé."
            ) from exc
