FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
COPY requirements-procurement.txt requirements-compliance.txt ./
RUN pip install --no-cache-dir -r requirements-procurement.txt -r requirements-compliance.txt prometheus-client
COPY . .
RUN useradd --create-home --uid 10001 agent && chown -R agent /app
USER agent
CMD ["python", "-m", "simulator.traffic"]
