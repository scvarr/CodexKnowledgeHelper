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

CMD ["sh", "-lc", "python -m mcp_knowledgehelper.db_bootstrap && python -c \"from mcp_knowledgehelper.db.repositories import DBSettings; from mcp_knowledgehelper.db.schema import apply_schema_mvp, apply_branch_schema_extension, apply_schema_cleanup_v2; s=DBSettings.from_env(); print(apply_schema_mvp(s)); print(apply_branch_schema_extension(s)); print(apply_schema_cleanup_v2(s))\" && tail -f /dev/null"]
