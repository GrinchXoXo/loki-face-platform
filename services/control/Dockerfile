# syntax=docker/dockerfile:1.7
# Build from the repo root:  docker build -f services/control/Dockerfile .
FROM python:3.15-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /src
COPY libs/face_common libs/face_common
COPY services/control services/control
RUN python -m venv /venv && /venv/bin/pip install ./libs/face_common ./services/control

FROM python:3.15-slim
LABEL org.opencontainers.image.source="https://github.com/GrinchXoXo/loki-face-platform"
RUN useradd --system --uid 10001 --no-create-home loki
COPY --from=build /venv /venv
COPY services/control /app
WORKDIR /app
ENV PATH=/venv/bin:$PATH PYTHONUNBUFFERED=1
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/v1/face/health').status==200 else 1)"
CMD ["uvicorn", "app.main:app_factory", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
