"""Lecture et réduction d'une image choisie par l'utilisateur."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QImage, QImageReader

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_SIDE = 2000
_FORMATS = {"png", "jpg", "jpeg", "bmp", "gif", "webp"}


class ImageError(Exception):
    pass


def encode_png(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise ImageError("L'image n'a pas pu être convertie.")
    return bytes(data)


def load_image(path: str | Path) -> tuple[str, str, bytes, QImage]:
    """Retourne (nom, type MIME, octets à stocker, image)."""
    path = Path(path)
    if not path.is_file():
        raise ImageError("Fichier image introuvable.")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ImageError("L'image dépasse 20 Mo.")
    reader = QImageReader(str(path))
    reader.setDecideFormatFromContent(True)
    reader.setAutoTransform(True)  # respecte l'orientation des photos
    kind = bytes(reader.format()).decode().lower()
    if kind not in _FORMATS:
        raise ImageError("Format non pris en charge (PNG, JPEG, BMP, GIF ou WebP).")
    image = reader.read()
    if image.isNull():
        raise ImageError("L'image est illisible.")
    if max(image.width(), image.height()) > MAX_SIDE:
        image = image.scaled(MAX_SIDE, MAX_SIDE, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    jpeg = kind in ("jpg", "jpeg") and not image.hasAlphaChannel()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    if not image.save(buffer, "JPEG" if jpeg else "PNG", 90 if jpeg else -1):
        raise ImageError("L'image n'a pas pu être convertie.")
    return path.name, "image/jpeg" if jpeg else "image/png", bytes(data), image
