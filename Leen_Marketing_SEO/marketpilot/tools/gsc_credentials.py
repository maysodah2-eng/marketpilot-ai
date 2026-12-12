"""Company-scoped, read-only Google Search Console credential sessions.

Credential references are configuration identifiers, never credential values.
Supported references are the explicit shared ``adc`` identity and an external
service-account key file path. Reusing the same reference across profiles is an
explicit choice to share that identity.
"""

import os
from pathlib import Path
import stat

from google.auth.transport.requests import AuthorizedSession
from marketpilot.profiles.gsc import resolve_gsc_readiness


GSC_READONLY_SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
SERVICE_ACCOUNT_FILE_PREFIX = "service-account-file:"


class CredentialProviderError(Exception):
    """Safe credential-provider failure with no reference or secret details."""


def _credential_ref(profile):
    readiness = resolve_gsc_readiness(profile)
    if readiness["status"] != "configured":
        raise CredentialProviderError("Search Console setup is incomplete for this company.")
    try:
        settings = profile.search_console
        property_evidence = settings.get("site_property")
        if (settings.get("enabled") is not True or property_evidence is None
                or property_evidence.status != "verified"
                or not isinstance(property_evidence.value, str) or not property_evidence.value.strip()):
            raise CredentialProviderError("Search Console is not enabled with a verified property for this company.")
        reference = settings.get("credentials_ref")
    except CredentialProviderError:
        raise
    except (AttributeError, TypeError):
        reference = None
    if not isinstance(reference, str) or not reference.strip():
        raise CredentialProviderError("No Search Console credential reference is configured.")
    if reference != reference.strip():
        raise CredentialProviderError("The Search Console credential reference is invalid.")
    return reference


def _external_service_account_path(reference):
    raw_path = reference[len(SERVICE_ACCOUNT_FILE_PREFIX):]
    candidate = Path(raw_path)
    if not candidate.is_absolute() or candidate.is_symlink():
        raise CredentialProviderError("The configured Search Console credential reference is invalid.")
    try:
        resolved = candidate.resolve(strict=True)
        if (not resolved.is_file() or resolved.is_relative_to(PROJECT_ROOT.resolve())
                or (os.name == "posix" and stat.S_IMODE(resolved.stat().st_mode) & 0o077)):
            raise CredentialProviderError("The configured Search Console credential reference is invalid.")
    except CredentialProviderError:
        raise
    except Exception:
        raise CredentialProviderError("The configured Search Console credential reference is unavailable.") from None
    return resolved


def _default_adc_factory(scopes):
    import google.auth
    return google.auth.default(scopes=scopes)


def _default_service_account_factory(path, scopes):
    from google.oauth2.service_account import Credentials
    return Credentials.from_service_account_file(str(path), scopes=scopes)


def authorized_session_for_profile(profile, *, adc_factory=None,
                                   service_account_factory=None, session_factory=None):
    """Resolve this profile's explicit credential ref into an authorized session.

    The credential object stays inside this function and is passed directly to
    the HTTP session. Only the session is returned to the Search Console tool;
    credentials and tokens are never returned to the SEO Agent or API layer.
    """
    reference = _credential_ref(profile)
    scopes = [GSC_READONLY_SCOPE]
    try:
        if reference == "adc":
            # ADC may consult environment configuration, but only after the
            # company profile explicitly opts into the shared ``adc`` reference.
            credentials, _ = (adc_factory or _default_adc_factory)(scopes)
        elif reference.startswith(SERVICE_ACCOUNT_FILE_PREFIX):
            path = _external_service_account_path(reference)
            credentials = (service_account_factory or _default_service_account_factory)(path, scopes)
        else:
            raise CredentialProviderError("The Search Console credential reference type is unsupported.")
        return (session_factory or AuthorizedSession)(credentials)
    except CredentialProviderError:
        raise
    except Exception:
        # Suppress exception chains that could include credential file paths or
        # authentication response details.
        raise CredentialProviderError("Search Console credentials could not be resolved safely.") from None
