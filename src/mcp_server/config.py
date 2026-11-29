"""Configuration settings for the MCP Server powered by Pydantic v2."""

from typing import Literal
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment or .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Server Core
    server_name: str = Field(default="Enterprise-MCP-Server", alias="MCP_SERVER_NAME")
    server_version: str = Field(default="0.2.0", alias="MCP_SERVER_VERSION")
    log_level: str = Field(default="INFO", alias="MCP_LOG_LEVEL")

    # Transport
    transport: Literal["stdio", "sse", "streamable-http"] = Field(
        default="stdio", alias="MCP_TRANSPORT"
    )
    host: str = Field(default="127.0.0.1", alias="MCP_HOST")
    port: int = Field(default=8000, alias="MCP_PORT")

    # Security & Rate Limiting (SSE / HTTP modes)
    api_key: str | None = Field(default=None, alias="MCP_API_KEY")
    rate_limit_requests: int = Field(default=60, alias="MCP_RATE_LIMIT_REQUESTS")
    rate_limit_window_seconds: int = Field(default=60, alias="MCP_RATE_LIMIT_WINDOW_SECONDS")

    # AWS Settings (Optional / Runtime detected)
    aws_region: str = Field(default="us-east-1", alias="AWS_REGION")
    aws_access_key_id: str | None = Field(default=None, alias="AWS_ACCESS_KEY_ID")
    aws_secret_access_key: str | None = Field(default=None, alias="AWS_SECRET_ACCESS_KEY")
    aws_session_token: str | None = Field(default=None, alias="AWS_SESSION_TOKEN")

    # Redis Settings & Caching
    redis_host: str = Field(default="127.0.0.1", alias="REDIS_HOST")
    redis_port: int = Field(default=6379, alias="REDIS_PORT")
    redis_password: str | None = Field(default=None, alias="REDIS_PASSWORD")
    cache_ttl_seconds: int = Field(default=300, alias="MCP_CACHE_TTL_SECONDS")

    # ChromaDB / Vector Settings
    chroma_persist_directory: str = Field(
        default="./chroma_db", alias="CHROMA_PERSIST_DIRECTORY"
    )


settings = Settings()
