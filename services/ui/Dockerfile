FROM python:3.14-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY . .
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --package ui --no-dev --no-editable

FROM python:3.14-slim
WORKDIR /app
ENV STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
COPY --from=build /app/.venv .venv
COPY services/ui/src/ui/main.py .
EXPOSE 8501
CMD ["/app/.venv/bin/streamlit", "run", "main.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
