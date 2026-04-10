FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends git curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY . /app

CMD ["sh", "-lc", "python -m mcp_lightrag.db_bootstrap && python -c \"from mcp_lightrag.db.repositories import DBSettings; from mcp_lightrag.db.schema import apply_schema_mvp, apply_branch_schema_extension; s=DBSettings.from_env(); print(apply_schema_mvp(s)); print(apply_branch_schema_extension(s))\" && tail -f /dev/null"]
