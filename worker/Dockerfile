FROM python:3.12-slim
RUN apt-get update && apt-get install -y \
  chromium chromium-driver \
  && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN crawl4ai-setup || true
COPY . .
CMD ["python", "main.py"]
