FROM python:3.12-slim
WORKDIR /srv
COPY requirements-procurement.txt .
RUN pip install --no-cache-dir -r requirements-procurement.txt prometheus-client
COPY app ./app
COPY evals ./evals
ENV PYTHONUNBUFFERED=1
