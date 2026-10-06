FROM python:3.12-slim@sha256:05cda9777409a9c3ffddd94a4c476b79f0769a0b4857f0c7ed9226b6800b0d6f

WORKDIR /app
COPY requirements-dev.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 trading \
    && useradd --uid 10001 --gid trading --no-create-home trading \
    && mkdir /data && chown trading:trading /data
COPY src ./src
COPY src_paxos ./src_paxos
COPY shared ./shared
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER trading
ENTRYPOINT ["python", "-u"]
