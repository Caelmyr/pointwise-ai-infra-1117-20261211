FROM python:3.11-slim
WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
COPY src ./src
RUN mkdir /archive
EXPOSE 8080
CMD ["python3", "-m", "crosslight", "--archive", "/archive/line.sqlite3", "serve", "--host", "0.0.0.0"]
