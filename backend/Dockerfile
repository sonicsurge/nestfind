FROM python:3.14-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies change less often than code, so they get their own layer.
COPY requirements.lock ./
RUN pip install --require-hashes -r requirements.lock

COPY . .

# Uploads and demo logins live here, owned by an account without a shell.
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin nestfind \
    && install -d -m 0700 -o nestfind -g nestfind /var/lib/nestfind
USER nestfind

EXPOSE 8000

# Same worker layout as deploy/systemd/nestfind-backend.service.template.
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", \
     "--workers", "2", "--threads", "2", "--timeout", "60", "--error-logfile", "-"]
