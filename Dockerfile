FROM python:3.12-slim

WORKDIR /app

# Install uv for fast dependency resolution
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy project definition and source
COPY pyproject.toml README.md ./
COPY src ./src

# Install dependencies into system environment
RUN uv pip install --system --no-cache .

EXPOSE 8000

CMD ["python", "-m", "mcp_server.server", "--transport", "sse", "--host", "0.0.0.0", "--port", "8000"]
