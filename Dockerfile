# Official image with Chromium and its system dependencies pre-installed
FROM mcr.microsoft.com/playwright/python:v1.49.0-noble
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
# pin playwright to the image version so the bundled browser matches
RUN pip install --no-cache-dir "playwright==1.49.0" .
ENTRYPOINT ["browser-scraper"]
