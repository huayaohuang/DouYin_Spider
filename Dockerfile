FROM python:3.10-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    curl \
    gnupg \
    build-essential \
    git \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y nodejs \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY package.json package-lock.json* ./
RUN npm install

COPY . .

ENV PYTHONUNBUFFERED=1
ENV NODE_ENV=production

# 示例: docker run --env-file .env douyin-spider crawl search -a query=美食 -a require_num=5
ENTRYPOINT ["python", "run_scrapy.py"]
CMD ["list"]
