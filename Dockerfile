FROM ghcr.io/astral-sh/uv:python3.14-trixie-slim

# HOME=/tmp lets DuckDB store its extension cache when run with --user.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH" \
    OUTPUT_DIR=/data \
    HOME=/tmp

WORKDIR /app

# Install dependencies first so this layer is cached until the lockfile changes.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project

COPY duckdb_tpcds_generator.py ./

VOLUME /data

ENTRYPOINT ["python", "duckdb_tpcds_generator.py"]
