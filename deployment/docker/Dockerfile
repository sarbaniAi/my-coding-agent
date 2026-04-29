# DevAgent — Enterprise Coding Agent
# Multi-stage build for minimal image size

# Stage 1: Build
FROM python:3.12-slim AS builder

WORKDIR /app
COPY pyproject.toml .
COPY devagent/ devagent/
COPY skills/ skills/
COPY plugins/ plugins/

RUN pip install --no-cache-dir build && \
    python -m build --wheel && \
    pip install --no-cache-dir dist/*.whl

# Stage 2: Runtime
FROM python:3.12-slim

# Security: non-root user
RUN groupadd -r devagent && useradd -r -g devagent -m devagent

# Install git and gh CLI (needed by tools)
RUN apt-get update && \
    apt-get install -y --no-install-recommends git curl && \
    curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg \
        | dd of=/usr/share/keyrings/githubcli-archive-keyring.gpg && \
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
        | tee /etc/apt/sources.list.d/github-cli.list > /dev/null && \
    apt-get update && apt-get install -y --no-install-recommends gh && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder
COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin/devagent /usr/local/bin/devagent
COPY --from=builder /app/skills /app/skills
COPY --from=builder /app/plugins /app/plugins

USER devagent
WORKDIR /workspace

# Health check for container orchestration
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import devagent; print('healthy')"

ENTRYPOINT ["devagent"]
