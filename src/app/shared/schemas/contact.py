from typing import Annotated

from pydantic import AfterValidator, EmailStr, StringConstraints


def _check_phone_digits(value: str) -> str:
    """Valida un teléfono sin asumir un único formato: entre 6 y 15 dígitos (máximo de E.164)."""
    digits = sum(character.isdigit() for character in value)
    if not 6 <= digits <= 15:
        raise ValueError("El teléfono debe contener entre 6 y 15 dígitos")
    return value


# Dígitos con `+` inicial opcional y separadores comunes (espacio, guion, punto, paréntesis).
PhoneNumber = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=30, pattern=r"^\+?\(?[0-9][0-9\s().-]*$"),
    AfterValidator(_check_phone_digits),
]

EmailAddress = EmailStr
