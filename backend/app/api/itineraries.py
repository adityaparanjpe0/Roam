"""Authenticated itinerary review, acceptance and canonical retrieval."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response

from app.api.errors import APIError
from app.api.trips import UserDependency
from app.domain.manual_schedule import ManualScheduleError
from app.schemas.edited_itineraries import CanonicalSavedItineraryResponse
from app.schemas.errors import ErrorResponse, ManualAcknowledgementErrorResponse
from app.schemas.itineraries import (
    AcceptItineraryRequest,
    GenerateItineraryRequest,
    ItineraryPreviewResponse,
    SavedItineraryResponse,
)
from app.schemas.itinerary_mutations import (
    ManualItineraryMutationRequest,
    ManualItineraryMutationResponse,
)
from app.services import (
    itinerary_acceptance,
    itinerary_generation,
)
from app.services import (
    manual_itinerary_persistence as manual,
)
from app.services.generation_admission import (
    GenerationInProgress,
    GenerationKeyConflict,
    GenerationNoLongerActive,
)
from app.services.trips import (
    TripLockedActivity,
    TripNotFound,
    TripStorageUnavailable,
    TripVersionConflict,
)

router = APIRouter(
    prefix="/api/v1/trips/{trip_id}",
    tags=["itineraries"],
    responses={status: {"model": ErrorResponse} for status in (401, 404, 422, 503)},
)

_CONFLICT_MESSAGES = {
    "IDEMPOTENCY_CONFLICT": "Use a new idempotency key for a different request.",
    "GENERATION_IN_PROGRESS": "Generation is already in progress for this trip.",
    "VERSION_CONFLICT": "This trip changed. Reload and try again.",
    "PREVIEW_EXPIRED": "This preview expired. Generate a new itinerary.",
    "PREVIEW_NOT_READY": "This generation does not have a preview to accept.",
    "PREVIEW_NOT_ELIGIBLE": "This preview cannot be saved.",
    "ACKNOWLEDGEMENT_REQUIRED": "Review and acknowledge the warnings before saving.",
    "REPLACEMENT_REQUIRED": "Generate a new preview with replacement enabled.",
    "LOCKED_ACTIVITY": "This trip contains a locked activity and cannot be replaced.",
}


def _idempotency_key(
    request: Request,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> UUID:
    if len(request.headers.getlist("idempotency-key")) != 1:
        raise APIError(
            422,
            "VALIDATION_FAILED",
            "Check the request fields.",
            {"Idempotency-Key": "Use one UUID idempotency key."},
        )
    return key


IdempotencyKey = Annotated[UUID, Depends(_idempotency_key)]


def _conflict(code: str, details: dict[str, str | int] | None = None) -> APIError:
    return APIError(409, code, _CONFLICT_MESSAGES[code], details)


@contextmanager
def _service_errors() -> Iterator[None]:
    try:
        yield
    except TripNotFound:
        raise APIError(
            404, "RESOURCE_NOT_FOUND", "Trip or preview not found."
        ) from None
    except itinerary_acceptance.SavedItineraryNotFound:
        raise APIError(
            404, "ITINERARY_NOT_FOUND", "This trip has no saved itinerary."
        ) from None
    except TripStorageUnavailable as error:
        raise APIError(
            503,
            "DATABASE_UNAVAILABLE",
            "Itinerary storage is unavailable.",
            diagnostic=error.diagnostic
            if isinstance(error, itinerary_acceptance.AcceptanceUnavailable)
            else None,
        ) from None
    except TripVersionConflict as error:
        raise _conflict(
            "VERSION_CONFLICT", {"current_version": error.current_version}
        ) from None
    except TripLockedActivity:
        raise _conflict("LOCKED_ACTIVITY") from None
    except GenerationKeyConflict:
        raise _conflict("IDEMPOTENCY_CONFLICT") from None
    except GenerationInProgress:
        raise _conflict("GENERATION_IN_PROGRESS") from None
    except GenerationNoLongerActive:
        raise APIError(
            504, "GENERATION_EXPIRED", "Generation did not finish in time."
        ) from None
    except itinerary_acceptance.AcceptanceRejected as error:
        raise _conflict(error.code) from None
    except manual.ManualIdempotencyConflict:
        raise _conflict("IDEMPOTENCY_CONFLICT") from None
    except manual.ManualAcknowledgementRequired as error:
        raise APIError(
            409,
            "ACKNOWLEDGEMENT_REQUIRED",
            _CONFLICT_MESSAGES["ACKNOWLEDGEMENT_REQUIRED"],
            error.details,
        ) from None
    except manual.ManualItineraryInfeasible as error:
        raise APIError(
            422,
            "ITINERARY_INFEASIBLE",
            "The edit conflicts with itinerary constraints.",
            {"conflict": error.conflicts[0].code} if error.conflicts else None,
        ) from None
    except ManualScheduleError as error:
        raise _manual_schedule_error(error) from None
    except Exception:
        # Unexpected failures must not give Uvicorn a traceback containing
        # provider or database values. The standard handler logs a request ID.
        raise APIError(
            500, "INTERNAL_ERROR", "The itinerary operation failed."
        ) from None


def _manual_schedule_error(error: ManualScheduleError) -> APIError:
    code = error.code
    if code == "ACTIVITY_NOT_FOUND":
        return APIError(404, "RESOURCE_NOT_FOUND", "Activity not found.")
    if code == "LOCKED_ACTIVITY":
        return APIError(
            409, code, "Unlock the activity before changing or removing it."
        )
    message = {
        "INVALID_LOCAL_TIME": "Use an unambiguous local time in the trip time zone.",
        "INVALID_TIME_RANGE": "Check the activity duration and time range.",
        "OUTSIDE_DAILY_WINDOW": "Keep the activity within the daily scheduling window.",
        "OUTSIDE_TRIP_DATES": "Choose a date within the trip.",
        "TRIP_LIMIT_EXCEEDED": "This trip day cannot hold more activities.",
        "FINAL_REMOVAL_CONFIRMATION_REQUIRED": "Confirm removal of the final activity.",
        "NO_CHANGES": "The edit does not change the itinerary.",
    }.get(code)
    if message is not None:
        return APIError(422, code, message)
    return APIError(503, "DATABASE_UNAVAILABLE", "Itinerary storage is unavailable.")


def _generation_error(result: itinerary_generation.GenerationResult) -> APIError:
    code = result.error_code
    if code == "VERSION_CONFLICT":
        return _conflict(code)
    if code in ("GENERATION_TIMEOUT", "GENERATION_EXPIRED", "PROVIDER_TIMEOUT"):
        return APIError(504, code, "Generation did not finish in time.")
    if code in ("ALLOWANCE_EXHAUSTED", "BUSY", "PROVIDER_RATE_LIMITED"):
        return APIError(429, code, "Planning capacity is temporarily exhausted.")
    if code in ("PROVIDER_UNAVAILABLE", "CATALOG_UNAVAILABLE"):
        return APIError(503, code, "The planning source is unavailable.")
    if code in (
        "PROVIDER_INVALID_RESPONSE",
        "PROVIDER_TRUNCATED",
        "PROVIDER_RESPONSE_LIMIT",
        "PROVIDER_REFUSED",
    ):
        return APIError(502, code, "The planning provider returned no usable proposal.")
    if result.status == "rejected":
        return APIError(
            422,
            code or "GENERATION_REJECTED",
            "No feasible preview could be generated.",
        )
    if code == "PROVIDER_CONFIGURATION":
        return APIError(503, code, "The planning provider is unavailable.")
    if code == "INVALID_GENERATION_OUTPUT":
        return APIError(502, code, "Planning returned an invalid result.")
    return APIError(500, "INTERNAL_ERROR", "The itinerary operation failed.")


@router.post(
    "/generate",
    response_model=ItineraryPreviewResponse,
    responses={
        status: {"model": ErrorResponse} for status in (403, 409, 429, 500, 502, 504)
    },
)
def generate(
    request: Request,
    trip_id: UUID,
    data: GenerateItineraryRequest,
    user: UserDependency,
    key: IdempotencyKey,
    response: Response,
) -> ItineraryPreviewResponse:
    """Generate or replay a preview; an expired replay retains its original expiry."""
    with _service_errors():
        result = itinerary_generation.generate_itinerary(
            owner_id=user.id,
            trip_id=trip_id,
            key=key,
            request=data,
            select_profile=lambda: getattr(request.app.state, "reviewed_profile", None),
        )
    if result.preview is None:
        raise _generation_error(result)
    response.headers["Cache-Control"] = "no-store"
    return result.preview


@router.post(
    "/itinerary/accept",
    response_model=SavedItineraryResponse,
    responses={status: {"model": ErrorResponse} for status in (403, 409, 500)},
)
def accept(
    trip_id: UUID,
    data: AcceptItineraryRequest,
    user: UserDependency,
    key: IdempotencyKey,
    response: Response,
) -> SavedItineraryResponse:
    """Accept the server-stored preview or replay the original saved response."""
    with _service_errors():
        result = itinerary_acceptance.accept_itinerary(
            owner_id=user.id, trip_id=trip_id, key=key, request=data
        )
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get(
    "/itinerary",
    response_model=CanonicalSavedItineraryResponse,
    responses={500: {"model": ErrorResponse}},
)
def retrieve(
    trip_id: UUID, user: UserDependency, response: Response
) -> CanonicalSavedItineraryResponse:
    """Read the current saved itinerary, not the historical acceptance response."""
    with _service_errors():
        result = itinerary_acceptance.retrieve_saved_itinerary(user.id, trip_id)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.patch(
    "/itinerary",
    response_model=ManualItineraryMutationResponse,
    responses={
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse | ManualAcknowledgementErrorResponse},
        500: {"model": ErrorResponse},
    },
)
def mutate(
    trip_id: UUID,
    data: ManualItineraryMutationRequest,
    user: UserDependency,
    key: IdempotencyKey,
    response: Response,
) -> ManualItineraryMutationResponse:
    """Apply an owned edit or replay its receipt with the current saved itinerary.

    Requires a Roam session cookie, matching CSRF cookie and X-CSRF-Token header,
    and a trusted Origin or Referer. An acknowledgement retry uses a new key.
    """
    with _service_errors():
        result = manual.persist_manual_itinerary(
            owner_id=user.id, trip_id=trip_id, key=key, request=data
        )
    response.headers["Cache-Control"] = "no-store"
    return ManualItineraryMutationResponse(
        applied_version=result.applied_version,
        replayed=result.replayed,
        itinerary=result.itinerary,
    )
