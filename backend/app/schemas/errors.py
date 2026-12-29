"""Shared public error envelope; details contain only allowlisted safe values."""

from typing import Literal

from pydantic import BaseModel

from app.schemas.itinerary_mutations import ManualAcknowledgementDetails


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str
    details: dict[str, str | int]


class ErrorResponse(BaseModel):
    error: ErrorDetail


class ManualAcknowledgementErrorDetail(BaseModel):
    code: Literal["ACKNOWLEDGEMENT_REQUIRED"]
    message: str
    request_id: str
    details: ManualAcknowledgementDetails


class ManualAcknowledgementErrorResponse(BaseModel):
    error: ManualAcknowledgementErrorDetail
