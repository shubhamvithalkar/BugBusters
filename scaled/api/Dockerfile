FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir fastapi==0.115.* "uvicorn[standard]==0.32.*" "psycopg[binary]==3.2.*" kafka-python==2.0.*
COPY app.py worker.py ./
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
