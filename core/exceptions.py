from django.db.models import ProtectedError
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.views import exception_handler


class DomainError(APIException):                                                                           
    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "domain_error"
    default_detail = "The request violates a business rule."

    def __init__(self, message=None, *, details=None, code=None):
        super().__init__(detail=message or self.default_detail, code=code or self.default_code)
        self.details = details or {}

class InsufficientStock(DomainError):
    status_code = status.HTTP_409_CONFLICT
    default_code = "insufficient_stock"
    default_detail = "Not enough stock to complete this operation."


class ExpiredBatch(DomainError):
    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "expired_batch"
    default_detail = "Expired batches cannot be sold."


class InvalidStateTransition(DomainError):
    status_code = status.HTTP_409_CONFLICT
    default_code = "invalid_state"
    default_detail = "This action is not allowed in the current state."


class IdempotencyConflict(DomainError):
    status_code = status.HTTP_409_CONFLICT
    default_code = "idempotency_key_reused"
    default_detail = "This Idempotency-Key was already used with a different request body."


def _first_message(data):
                                                                                
    if isinstance(data, list) and data:
        return _first_message(data[0])
    if isinstance(data, dict) and data:
        key, value = next(iter(data.items()))
        inner = _first_message(value)
        return inner if key in ("detail", "non_field_errors") else f"{key}: {inner}"
    return str(data)


def custom_exception_handler(exc, context):
                                                                        
    if isinstance(exc, ProtectedError):
        return _build(
            status.HTTP_409_CONFLICT,
            "protected",
            "This record is referenced by other records and cannot be deleted. Deactivate it instead.",
            {},
        )

    response = exception_handler(exc, context)
    if response is None:
        return None                                   

    if isinstance(exc, DomainError):
        response.data = {"error": {"code": exc.default_code, "message": str(exc.detail), "details": exc.details}}
        return response

    if isinstance(exc, ValidationError):
        code, details = "validation_error", response.data
        message = _first_message(response.data)
    else:
        codes = exc.get_codes() if hasattr(exc, "get_codes") else "error"
        code = codes if isinstance(codes, str) else "error"
        details = {}
        message = _first_message(response.data)

    response.data = {"error": {"code": code, "message": message, "details": details}}
    return response


def _build(status_code, code, message, details):
    from rest_framework.response import Response

    return Response({"error": {"code": code, "message": message, "details": details}}, status=status_code)
