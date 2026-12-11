FROM python:3.12-slim-bookworm
WORKDIR /srv
ENV PATH="/srv/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN pip install --no-cache-dir uv==0.13.13
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-cache
COPY app app
COPY migrations migrations
COPY alembic.ini .
USER 10001:10001
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
