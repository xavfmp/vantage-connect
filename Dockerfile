FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir .
VOLUME /data
EXPOSE 8000
CMD ["vantage-connect", "serve"]
