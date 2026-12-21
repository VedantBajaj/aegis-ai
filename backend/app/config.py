import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit


# Read process variables when the app starts. Compose or the native wrapper
# supplies them. Frozen settings keep a request and its retry on the same model.
@dataclass(frozen=True)
class Settings:
    base_url: str = field(default_factory=lambda: os.getenv("LM_STUDIO_BASE_URL", "http://127.0.0.1:1234/v1"))
    model: str = field(default_factory=lambda: os.getenv("LM_STUDIO_MODEL", "").strip())
    # Exclude the key from the printable settings object to protect debug logs.
    api_key: str = field(default_factory=lambda: os.getenv("LM_STUDIO_API_KEY", ""), repr=False)
    timeout: float = field(default_factory=lambda: float(os.getenv("MODEL_TIMEOUT_SECONDS", "60")))
    origins: tuple[str, ...] = field(default_factory=lambda: tuple(os.getenv("CORS_ORIGINS", "http://127.0.0.1:3000,http://localhost:3000").split(",")))

    # Fail early on unsafe URLs or impossible wait times. Credentials belong
    # in the request header, where they cannot become part of the model URL.
    def __post_init__(self):
        url = urlsplit(self.base_url)
        if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError("LM_STUDIO_BASE_URL must be an HTTP(S) URL without embedded credentials/query/fragment")
        if not 1 <= self.timeout <= 120:
            raise ValueError("MODEL_TIMEOUT_SECONDS must be between 1 and 120")
