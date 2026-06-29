import secrets
import string

ALPHABET = string.ascii_lowercase + string.digits


def generate_event_code(length: int = 8) -> str:
    """Generate a URL-safe event code.

    The code is intentionally meaningless. The human-readable event name is
    stored separately and shown in the UI.
    """

    return "".join(secrets.choice(ALPHABET) for _ in range(length))
