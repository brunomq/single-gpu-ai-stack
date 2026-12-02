FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir qwen-tts fastapi "uvicorn[standard]" soundfile
WORKDIR /app
COPY app.py /app/app.py
ENV HF_HOME=/models/hf
EXPOSE 8881
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8881"]
