import secrets
import string

ALPHABET = string.ascii_letters + string.digits
REQUIRED_GROUPS = (string.ascii_lowercase, string.ascii_uppercase, string.digits)


def generate_event_code(length: int = 12) -> str:
    """Generate a URL-safe event code.

    The code is intentionally meaningless. The human-readable event name is
    stored separately and shown in the UI.
    """

    if length < len(REQUIRED_GROUPS):
        raise ValueError("event code length must fit lowercase, uppercase, and digit characters")

    chars = [secrets.choice(group) for group in REQUIRED_GROUPS]
    chars.extend(secrets.choice(ALPHABET) for _ in range(length - len(chars)))
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)
