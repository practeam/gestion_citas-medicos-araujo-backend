from enum import Enum


class GuardianRelationship(str, Enum):
    """Parentesco o relación del apoderado con el paciente (spec 27)."""

    MOTHER = "mother"  # Madre
    FATHER = "father"  # Padre
    BROTHER = "brother"  # Hermano
    SISTER = "sister"  # Hermana
    GRANDFATHER = "grandfather"  # Abuelo
    GRANDMOTHER = "grandmother"  # Abuela
    UNCLE = "uncle"  # Tío
    AUNT = "aunt"  # Tía
    HUSBAND = "husband"  # Esposo
    WIFE = "wife"  # Esposa
    SON = "son"  # Hijo
    DAUGHTER = "daughter"  # Hija
    LEGAL_GUARDIAN = "legal_guardian"  # Tutor legal
    OTHER = "other"  # Otro: no implica ningún parentesco específico
