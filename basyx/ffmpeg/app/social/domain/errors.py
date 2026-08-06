from __future__ import annotations

from app.core.exceptions import MediaAPIError


class SocialError(MediaAPIError):
    code = "SOCIAL_ERROR"
    status_code = 400


class SocialProviderUnavailableError(SocialError):
    code = "SOCIAL_PROVIDER_UNAVAILABLE"
    status_code = 503


class SocialProviderNotImplementedError(SocialError):
    code = "SOCIAL_PROVIDER_NOT_IMPLEMENTED"
    status_code = 501


class SocialAccountNotFoundError(SocialError):
    code = "SOCIAL_ACCOUNT_NOT_FOUND"
    status_code = 404


class SocialAccountDisconnectedError(SocialError):
    code = "SOCIAL_ACCOUNT_DISCONNECTED"
    status_code = 409


class SocialReauthRequiredError(SocialError):
    code = "SOCIAL_REAUTH_REQUIRED"
    status_code = 401


class SocialPermissionDeniedError(SocialError):
    code = "SOCIAL_PERMISSION_DENIED"
    status_code = 403


class SocialCapabilityUnsupportedError(SocialError):
    code = "SOCIAL_CAPABILITY_UNSUPPORTED"
    status_code = 422


class SocialMediaInvalidError(SocialError):
    code = "SOCIAL_MEDIA_INVALID"
    status_code = 422


class SocialRateLimitedError(SocialError):
    code = "SOCIAL_RATE_LIMITED"
    status_code = 429


class SocialProviderQuotaError(SocialError):
    code = "SOCIAL_PROVIDER_QUOTA_EXCEEDED"
    status_code = 429


class SocialPostNotFoundError(SocialError):
    code = "SOCIAL_POST_NOT_FOUND"
    status_code = 404


class SocialJobNotFoundError(SocialError):
    code = "SOCIAL_JOB_NOT_FOUND"
    status_code = 404


class SocialPublishFailedError(SocialError):
    code = "SOCIAL_PUBLISH_FAILED"
    status_code = 422


class SocialJobFailedError(SocialError):
    code = "SOCIAL_JOB_FAILED"
    status_code = 422


class SocialIdempotencyConflictError(SocialError):
    code = "SOCIAL_IDEMPOTENCY_CONFLICT"
    status_code = 409


class SocialOAuthStateError(SocialError):
    code = "SOCIAL_OAUTH_STATE_INVALID"
    status_code = 400


class SocialTransitionError(SocialError):
    code = "SOCIAL_INVALID_STATE_TRANSITION"
    status_code = 409
