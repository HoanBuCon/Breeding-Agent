# Two images from one file (docker-compose.yml): target "core" runs the web portal and the worker,
# target "agent67" runs the assistant and, with the same code, the administration commands.

FROM node:24-bookworm-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# uv builds the virtual environment in the two "build" stages only; the images that run have none.
FROM python:3.12-slim-bookworm AS base
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PATH=/app/backend/.venv/bin:$PATH
RUN useradd --system --uid 10001 --create-home app
# The code finds config/, knowledge/ and frontend/dist three levels above the package, as in the
# repository.
WORKDIR /app/backend

FROM base AS tools
RUN pip install --no-cache-dir uv==0.13.13
COPY backend/pyproject.toml backend/uv.lock ./

# The project is installed in editable mode: the running image takes the environment and the
# sources at the same paths.
FROM tools AS build-core
RUN uv sync --locked --no-dev --no-install-project
COPY backend/src ./src
RUN uv sync --locked --no-dev

FROM tools AS build-agent67
RUN uv sync --locked --no-dev --no-install-project --extra rag
COPY backend/src ./src
RUN uv sync --locked --no-dev --extra rag

FROM base AS core
COPY --from=build-core /app/backend /app/backend
COPY config /app/config
COPY knowledge /app/knowledge
COPY --from=web /web/dist /app/frontend/dist
USER app
EXPOSE 8000
# One process: the turns that are open live in its memory (SERVICE_SPLIT section 5).
CMD ["uvicorn", "helpdesk.server:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-proxy-headers"]

FROM base AS agent67
COPY --from=build-agent67 /app/backend /app/backend
COPY config /app/config
COPY knowledge /app/knowledge
USER app
EXPOSE 8001
CMD ["uvicorn", "agent67.server:app", "--host", "0.0.0.0", "--port", "8001", "--no-access-log", "--no-proxy-headers"]
