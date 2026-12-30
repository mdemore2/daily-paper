FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
COPY requirements-service.txt ./
RUN pip install --no-cache-dir -r requirements-service.txt
COPY page_service.py live_pages.py static_view.py ./

USER 10001
EXPOSE 8765
CMD ["uvicorn", "page_service:app", "--host", "0.0.0.0", "--port", "8765"]
