FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY web/ .
COPY examples/ /examples/
RUN npm run build

FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt requirements.lock ./
RUN pip install --no-cache-dir -r requirements.txt -c requirements.lock
COPY routeproof/ routeproof/
COPY examples/ examples/
COPY alembic.ini .
COPY alembic/ alembic/
COPY --from=ui /ui/dist web/dist/
USER 10001
EXPOSE 8000
CMD ["sh", "-c", "python -m alembic upgrade head && exec python -m uvicorn routeproof.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
