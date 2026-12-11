FROM node:22-alpine AS console
WORKDIR /console
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/app/src RCA_WORKSPACE_DIR=/var/lib/rca
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY src/ ./src/
COPY data/ ./data/
COPY .streamlit/config.toml ./.streamlit/config.toml
COPY streamlit_app.py ./
COPY --from=console /console/dist ./frontend/dist
RUN useradd --create-home --uid 10001 rca && mkdir -p /var/lib/rca && chown -R rca:rca /var/lib/rca /app
USER rca
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health', timeout=3)"
CMD ["streamlit", "run", "streamlit_app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
