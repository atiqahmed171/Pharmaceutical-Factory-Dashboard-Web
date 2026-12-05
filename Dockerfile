# Project Cost Management Platform - single container (API + web UI)
# docker build -t cost-platform . && docker run -p 8000:8000 -v cost-data:/data -e ANTHROPIC_API_KEY=... cost-platform

FROM node:22-slim AS web
WORKDIR /web
COPY app/web/package.json app/web/package-lock.json* ./
RUN npm ci || npm install
COPY app/web/ ./
RUN npm run build

FROM python:3.13-slim
ARG INSTALL_LIBREOFFICE=true
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data WEB_DIST=/srv/app/web/dist
# LibreOffice converts legacy .doc / .xls uploads; set INSTALL_LIBREOFFICE=false for a much smaller image
RUN if [ "$INSTALL_LIBREOFFICE" = "true" ]; then \
      apt-get update && apt-get install -y --no-install-recommends libreoffice-writer-nogui libreoffice-calc-nogui \
      && rm -rf /var/lib/apt/lists/*; fi
WORKDIR /srv
COPY app/requirements.txt app/requirements.txt
RUN pip install --no-cache-dir -r app/requirements.txt
COPY scripts/ scripts/
COPY source-data/ source-data/
COPY app/server/ app/server/
COPY --from=web /web/dist app/web/dist
COPY app/docker-entrypoint.sh app/docker-entrypoint.sh
RUN chmod +x app/docker-entrypoint.sh && mkdir -p /data
WORKDIR /srv/app
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health')" || exit 1
ENTRYPOINT ["./docker-entrypoint.sh"]
