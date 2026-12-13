from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "RAMP API"
    version: str = "0.1.0"
    database_url: str = "sqlite:///./ramp.db"
    app_env: str = "dev"          # dev | demo | production
    auth_mode: str = "jwt"        # jwt | dev (dev = X-User header, tests only)
    jwt_secret: str = ""
    jwt_ttl_minutes: int = 60
    openrouter_api_key: str = ""
    openrouter_model: str = "openai/gpt-4o-mini"
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # Identity provider integration. "mock" = in-process stand-in, "http" = real HTTP adapter.
    idp_provider: str = "mock"
    # 127.0.0.1, not localhost: on Windows "localhost" tries IPv6 first and adds ~2s per call.
    idp_base_url: str = "http://127.0.0.1:8100"
    idp_api_token: str = "dev-idp-token"
    idp_timeout_seconds: float = 5.0
    # Shared secret for signed webhooks in both directions. Override outside local dev.
    idp_webhook_secret: str = "dev-webhook-secret"
    ramp_webhook_url: str = "http://127.0.0.1:8000/api/webhooks/idp"

    # Signed ticket intake from the support platform. Empty = intake disabled (fail closed).
    webhook_secret: str = ""


settings = Settings()
