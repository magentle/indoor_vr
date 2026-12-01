FROM node:22.14.0-bookworm-slim AS web
WORKDIR /build
COPY planner/package*.json ./
RUN npm ci
COPY planner/ ./
RUN npm run build

FROM python:3.14.0-slim-bookworm AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl xz-utils libxrender1 libxi6 libxkbcommon0 libsm6 libgl1 libegl1 libgomp1 default-mysql-client \
    && rm -rf /var/lib/apt/lists/*
# Fixed Linux x86_64 Blender; verify the vendor checksum before extracting.
ARG BLENDER_VERSION=4.5.3
RUN test "$(uname -m)" = x86_64 \
    && curl -fsSLo /tmp/blender.tar.xz https://download.blender.org/release/Blender4.5/blender-${BLENDER_VERSION}-linux-x64.tar.xz \
    && curl -fsSLo /tmp/blender.sha256 https://download.blender.org/release/Blender4.5/blender-${BLENDER_VERSION}.sha256 \
    && expected=$(grep "blender-${BLENDER_VERSION}-linux-x64.tar.xz$" /tmp/blender.sha256 | cut -d ' ' -f 1) \
    && test -n "$expected" && echo "$expected  /tmp/blender.tar.xz" | sha256sum -c - \
    && mkdir /opt/blender && tar -xJf /tmp/blender.tar.xz --strip-components=1 -C /opt/blender \
    && rm /tmp/blender.*
COPY requirements-runtime.lock ./
RUN pip install --no-cache-dir -r requirements-runtime.lock
COPY app/ app/
COPY blender/ blender/
COPY celery_app/ celery_app/
COPY scripts/ scripts/
COPY migrations/ migrations/
COPY data/ data/
COPY start.py ./
COPY --from=web /build/dist/ planner/dist/
# Existing model API and manifest guard also require original GLBs.
COPY planner/public/ planner/public/
RUN python start.py manifest check \
    && useradd --uid 10001 --create-home smartlayout \
    && mkdir -p uploads models cache backups \
    && chown smartlayout:smartlayout uploads models cache backups
USER smartlayout
EXPOSE 15005
CMD ["python", "start.py", "serve"]
