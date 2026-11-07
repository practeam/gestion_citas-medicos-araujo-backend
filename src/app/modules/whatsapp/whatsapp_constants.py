"""Reglas de multimedia y valores fijos de la integración con WhatsApp Cloud API.

Los tipos MIME y tamaños salen de la documentación oficial de Meta (Media): imágenes JPEG/PNG/WebP
estáticas hasta 5 MB, audios hasta 16 MB y documentos hasta 100 MB.
"""

from app.modules.conversations.conversation_constants import (
    MESSAGE_TYPE_AUDIO,
    MESSAGE_TYPE_DOCUMENT,
    MESSAGE_TYPE_IMAGE,
)

CHANNEL_WHATSAPP = "whatsapp"
GRAPH_API_BASE_URL = "https://graph.facebook.com"

MB = 1024 * 1024

# tipo de mensaje -> (tamaño máximo en bytes, {MIME permitido: extensiones permitidas})
MEDIA_RULES: dict[str, tuple[int, dict[str, tuple[str, ...]]]] = {
    MESSAGE_TYPE_IMAGE: (
        5 * MB,
        {"image/jpeg": (".jpg", ".jpeg"), "image/png": (".png",), "image/webp": (".webp",)},
    ),
    MESSAGE_TYPE_AUDIO: (
        16 * MB,
        {
            "audio/aac": (".aac",),
            "audio/amr": (".amr",),
            "audio/mpeg": (".mp3",),
            "audio/mp4": (".m4a",),
            "audio/ogg": (".ogg", ".opus"),
        },
    ),
    MESSAGE_TYPE_DOCUMENT: (
        100 * MB,
        {
            "text/plain": (".txt",),
            "application/pdf": (".pdf",),
            "application/msword": (".doc",),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (".docx",),
            "application/vnd.ms-excel": (".xls",),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": (".xlsx",),
            "application/vnd.ms-powerpoint": (".ppt",),
            "application/vnd.openxmlformats-officedocument.presentationml.presentation": (".pptx",),
        },
    ),
}
MAX_UPLOAD_BYTES = max(limit for limit, _ in MEDIA_RULES.values())

# Firmas (magic bytes) de los formatos más comunes: el MIME declarado por el cliente no basta.
_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "application/pdf": (b"%PDF-",),
    "audio/ogg": (b"OggS",),
}

# Errores de la Graph API con significado propio (https://developers.facebook.com/docs/whatsapp/cloud-api/support/error-codes)
ERROR_REENGAGEMENT_WINDOW = 131047  # mensaje libre fuera de la ventana de 24 h: debe usarse una plantilla


def base_mime(mime_type: str | None) -> str:
    """`audio/ogg; codecs=opus` → `audio/ogg`."""
    return (mime_type or "").split(";", 1)[0].strip().lower()


def kind_for_mime(mime_type: str | None) -> str | None:
    mime = base_mime(mime_type)
    return next((kind for kind, (_, mimes) in MEDIA_RULES.items() if mime in mimes), None)


def extension_for(kind: str, mime_type: str) -> str:
    return MEDIA_RULES[kind][1][base_mime(mime_type)][0]


def matches_signature(mime_type: str, content: bytes) -> bool:
    mime = base_mime(mime_type)
    if mime == "image/webp":
        return content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    signatures = _SIGNATURES.get(mime)
    return True if signatures is None else content.startswith(signatures)
