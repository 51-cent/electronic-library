FROM python:3.15.2-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/workspace/backend
WORKDIR /workspace

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

RUN groupadd --system --gid 10001 library \
    && useradd --no-create-home --uid 10001 --gid library library \
    && install -d -o library -g library /app/media

COPY backend/alembic.ini backend/entrypoint.py ./backend/
COPY backend/alembic ./backend/alembic
COPY backend/app ./backend/app

USER library
CMD ["python", "backend/entrypoint.py", "--no-reload"]
