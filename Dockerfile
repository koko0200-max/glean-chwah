# Dockerfile — 拾遗 v0.9.2 全栈容器（多阶段构建）

# ── Stage 1: Build frontend UI ──────────────────────────────────────────────
FROM node:20-alpine AS ui-builder
WORKDIR /ui
COPY desktop/ui/package.json desktop/ui/package-lock.json* ./
RUN npm ci --ignore-scripts 2>/dev/null || npm install --ignore-scripts
COPY desktop/ui/ .
RUN npm run build

# ── Stage 2: Python runtime ────────────────────────────────────────────────
FROM python:3.12-slim

LABEL org.opencontainers.image.title="GleanChwah"
LABEL org.opencontainers.image.description="Universal AI Agent Framework"
LABEL org.opencontainers.image.version="0.9.2"
LABEL org.opencontainers.image.licenses="MIT"

# ── System dependencies ─────────────────────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# ── App user ────────────────────────────────────────────────────────────────
RUN useradd -m -s /bin/bash gleanchwah
WORKDIR /app

# ── Install tini for proper signal handling ────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends tini && rm -rf /var/lib/apt/lists/*

# ── Python dependencies ─────────────────────────────────────────────────────
# Copy dependency metadata first for better layer caching
COPY pyproject.toml ./
COPY requirements.txt ./

# Install core + optional runtime groups used by CodeGraph/GWT
RUN pip install --no-cache-dir -U pip setuptools && \
    pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir \
        networkx rank-bm25 scikit-learn pandas numpy

# ── Source code ─────────────────────────────────────────────────────────────
COPY . .

# ── Install package in editable mode (no extra deps since already installed) ──
RUN pip install -e . --no-deps

# ── Copy built frontend from Stage 1 ────────────────────────────────────────
COPY --from=ui-builder /ui/dist gleanchwah/ui_dist/

# ── Collect static UI if available ──────────────────────────────────────────
RUN python -m gleanchwah.scripts.embed_ui 2>/dev/null || true

# ── Permissions ─────────────────────────────────────────────────────────────
RUN mkdir -p /home/gleanchwah/.gleanchwah && \
    chown -R gleanchwah:gleanchwah /app /home/gleanchwah
USER gleanchwah

# ── Runtime configuration ───────────────────────────────────────────────────
ENV GLEANCHWAH_API_HOST=0.0.0.0
ENV GLEANCHWAH_LOG_JSON=true

# ── Health check ────────────────────────────────────────────────────────────
HEALTHCHECK --interval=30s --timeout=3s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8765/api/health || exit 1

# ── Entrypoint ──────────────────────────────────────────────────────────────
EXPOSE 8765
ENTRYPOINT ["/sbin/tini", "--"]
CMD ["python", "-m", "desktop.server"]
