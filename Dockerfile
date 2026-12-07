FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN chmod +x docker/entrypoint.sh
EXPOSE 5050
ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["waitress-serve", "--listen=0.0.0.0:5050", "run:app"]
