# syntax=docker/dockerfile:1
FROM python:3.12-slim

# No .pyc files in the image, and logs go straight to stdout (Render shows them live).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first: this layer is only rebuilt when requirements.txt changes,
# so editing main.py reuses the cached install and rebuilds in seconds.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Unprivileged user: if the app is ever compromised, the attacker isn't root.
RUN useradd --create-home --uid 10001 app

# Code last. Files stay root-owned and read-only to the app user.
COPY main.py auth.py ./

USER app

# Render injects PORT; 8000 is the local default. Shell form so $PORT expands;
# exec so uvicorn is PID 1 and receives SIGTERM directly on shutdown.
ENV PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port \"$PORT\""]
