FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .
COPY data/raw ./data/raw
ENTRYPOINT ["python", "-m", "etl_automacao"]
