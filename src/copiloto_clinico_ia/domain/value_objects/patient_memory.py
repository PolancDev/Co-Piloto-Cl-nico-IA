from pydantic import BaseModel, ConfigDict, field_validator


class PatientMemoryScope(BaseModel):
    """Ámbito y procedencia de un lote de memoria vectorial de paciente.

    Identifica el destino y la procedencia de los registros; no autentica ni
    autoriza por sí mismo. La autorización corresponde al caso de uso.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    tenant_id: str
    patient_id: str
    session_id: str
    soap_report_id: str
    soap_report_version: int

    @field_validator("tenant_id", "patient_id", "session_id", "soap_report_id")
    @classmethod
    def reject_blank_identifiers(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Los identificadores del ámbito no pueden estar vacíos.")
        return value

    @field_validator("soap_report_version", mode="before")
    @classmethod
    def reject_non_integer_version(cls, value: object) -> object:
        if isinstance(value, bool) or not isinstance(value, int):
            # Pydantic solo convierte ValueError en ValidationError.
            raise ValueError(  # noqa: TRY004
                "soap_report_version debe ser un entero mayor o igual que 1."
            )
        return value

    @field_validator("soap_report_version")
    @classmethod
    def validate_positive_version(cls, value: int) -> int:
        if value < 1:
            raise ValueError("soap_report_version debe ser un entero mayor o igual que 1.")
        return value
