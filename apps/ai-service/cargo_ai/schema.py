from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Text = Annotated[str, Field(min_length=1, max_length=200)]
Mode = Literal["baseline", "llm", "mock"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Fields(Strict):
    documentNumber: Text | None
    shipperName: Text | None
    consigneeName: Text | None
    originPort: Text | None
    destinationPort: Text | None
    containerNumbers: Annotated[list[Text], Field(max_length=32)]
    grossWeight: Text | None
    weightUnit: Text | None
    documentDate: Text | None
    estimatedDeliveryAt: Text | None


class Line(Strict):
    page: int = Field(ge=1, le=5)
    text: str = Field(min_length=1, max_length=500)
    method: Literal["embedded", "ocr"]
    ocrConfidence: float | None = Field(default=None, ge=0, le=100)


class Result(Strict):
    fields: Fields
    evidence: dict[str, list[Line]]
    warnings: list[str]
    pages: int
    mode: Mode
    model: str
    preview: str  # First page, re-encoded as JPEG
