"""Reconstruye el contexto del agente a partir del historial de `message` (spec 29 §6.3).

El agente no tiene memoria propia: lo que ve es exactamente lo que ve el personal en la bandeja.
No importa Strands: produce estructuras simples que `conversation_agent` adapta al SDK.
"""

from dataclasses import dataclass

from app.modules.conversations.conversation_constants import (
    DELIVERY_FAILED,
    DIRECTION_INBOUND,
    MESSAGE_TYPE_TEMPLATE,
    MESSAGE_TYPE_TEXT,
    MESSAGE_TYPE_UNSUPPORTED,
    SENDER_STAFF,
)
from app.modules.conversations.models.message_model import Message

STAFF_PREFIX = "[Personal de la clínica] "
TEMPLATE_TEXT = "[Plantilla enviada]"
UNSUPPORTED_TEXT = "[El usuario envió un archivo que no puedes ver]"


@dataclass(frozen=True)
class ChatTurn:
    role: str  # "user" | "assistant"
    text: str


@dataclass(frozen=True)
class AgentInput:
    history: list[ChatTurn]  # turnos previos, alternando roles y empezando por `user`
    user_text: str  # el mensaje (o ráfaga de mensajes) al que hay que responder
    conversation_id: int = 0  # lo fija el servicio de ejecución; las herramientas lo usan, el modelo no


def _text_of(message: Message) -> str | None:
    if message.message_type == MESSAGE_TYPE_TEMPLATE:
        return TEMPLATE_TEXT
    if message.message_type == MESSAGE_TYPE_TEXT:
        content = message.content.strip()
    elif message.message_type == MESSAGE_TYPE_UNSUPPORTED or message.direction == DIRECTION_INBOUND:
        # Imagen, audio, documento y no soportados: el modelo no los ve, solo sabe que existieron.
        content = UNSUPPORTED_TEXT
    else:
        content = (message.content or "").strip() or "[Archivo enviado]"
    if not content:
        return None
    if message.direction != DIRECTION_INBOUND and message.sender_type == SENDER_STAFF:
        return STAFF_PREFIX + content
    return content


def build_input(messages: list[Message]) -> AgentInput | None:
    """Convierte mensajes cronológicos en historial + último mensaje del usuario.

    Devuelve `None` si el último mensaje no es entrante (ya está respondido) o no hay nada que responder.
    Los turnos consecutivos del mismo rol se unen (varios proveedores exigen roles alternados) y el
    historial siempre empieza con un turno del usuario.
    """
    turns: list[ChatTurn] = []
    for message in messages:
        if message.delivery_status == DELIVERY_FAILED:
            continue
        text = _text_of(message)
        if text is None:
            continue
        role = "user" if message.direction == DIRECTION_INBOUND else "assistant"
        if turns and turns[-1].role == role:
            turns[-1] = ChatTurn(role, f"{turns[-1].text}\n{text}")
        else:
            turns.append(ChatTurn(role, text))

    if not turns or turns[-1].role != "user":
        return None
    last = turns.pop()
    while turns and turns[0].role != "user":
        turns.pop(0)
    return AgentInput(history=turns, user_text=last.text)
