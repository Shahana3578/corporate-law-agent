FROM python:3.13-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY data data
COPY evaluation evaluation
USER nobody
ENV HOME=/tmp ANONYMIZED_TELEMETRY=False
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
