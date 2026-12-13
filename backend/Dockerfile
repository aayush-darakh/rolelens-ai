FROM python:3.13.17-slim-trixie AS dependencies

WORKDIR /build
RUN python -m venv /opt/venv
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    /opt/venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt

FROM python:3.13.17-slim-trixie AS runtime

ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/app/.cache/models \
    HF_HUB_DISABLE_TELEMETRY=1 \
    HF_HUB_DISABLE_XET=1 \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1

WORKDIR /app
RUN groupadd --gid 10001 rolelens \
    && useradd --uid 10001 --gid rolelens --create-home rolelens \
    && install -d -o rolelens -g rolelens /app/.cache/models \
    && install -o rolelens -g rolelens /dev/null /app/.cache/models/.volume-initialized

COPY --from=dependencies /opt/venv /opt/venv
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini .
COPY evals ./evals

ENV MALLOC_ARENA_MAX=2
USER rolelens
EXPOSE 8000
CMD ["python", "-m", "app.docker_start"]
