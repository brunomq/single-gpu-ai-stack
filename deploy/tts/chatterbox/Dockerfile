FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir chatterbox-tts fastapi "uvicorn[standard]"
WORKDIR /app
COPY app.py /app/app.py
ENV HF_HOME=/models/hf
EXPOSE 8882
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8882"]
