FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /data

ENV DB_PATH=/data/flashcards.db
ENV SECRET_KEY=change-me-in-production

EXPOSE 5000

CMD ["python", "-c", "from app import app, init_db; init_db(); app.run(host=\"0.0.0.0\", port=5000)"]
