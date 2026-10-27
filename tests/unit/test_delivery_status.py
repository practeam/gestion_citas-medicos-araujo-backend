import pytest

from app.modules.conversations.services.message_service import next_delivery_status


@pytest.mark.parametrize(
    ("current", "target", "expected"),
    [
        ("queued", "sent", "sent"), ("queued", "delivered", "delivered"), ("queued", "read", "read"),
        ("queued", "failed", "failed"), ("sent", "delivered", "delivered"), ("sent", "read", "read"),
        ("sent", "failed", "failed"), ("delivered", "read", "read"),
        # Duplicados: no cambian.
        ("queued", "queued", "queued"), ("sent", "sent", "sent"), ("delivered", "delivered", "delivered"),
        # Eventos atrasados: no degradan.
        ("delivered", "sent", "delivered"), ("read", "delivered", "read"), ("read", "sent", "read"),
        ("sent", "queued", "sent"),
        # `failed` solo desde queued/sent; los estados finales no cambian.
        ("delivered", "failed", "delivered"), ("read", "failed", "read"),
        ("failed", "sent", "failed"), ("failed", "delivered", "failed"), ("failed", "failed", "failed"),
    ],
)  # fmt: skip
def test_delivery_transitions_are_idempotent_and_never_degrade(current, target, expected):
    assert next_delivery_status(current, target) == expected
