"""Customer-facing errors for features that depend on server configuration or
a third-party provider (R19). The real reason (which setting is missing, what
the provider said) goes to the server log for operators; the caller gets a
plain explanation with no setting names, keys, request IDs or provider text."""
import logging

from fastapi import HTTPException

log = logging.getLogger("verisprint.public_errors")


def unavailable(feature: str, exc: BaseException, status_code: int = 503) -> HTTPException:
    """`feature` is a short noun phrase for the customer, e.g. "Billing"."""
    log.warning("%s unavailable (%s): %s", feature, type(exc).__name__, exc)
    return HTTPException(
        status_code=status_code,
        detail=f"{feature} isn't available right now. Ask your workspace admin or VeriSprint support to set it up.",
    )


def provider_failed(provider: str, exc: BaseException, status_code: int = 502) -> HTTPException:
    log.warning("%s request failed (%s): %s", provider, type(exc).__name__, exc)
    return HTTPException(
        status_code=status_code,
        detail=f"{provider} couldn't complete the request. Please try again in a few minutes.",
    )
