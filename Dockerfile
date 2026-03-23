FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
ENV DISPLAY=:1
ENV PYTHONUNBUFFERED=1

# System deps: Xvfb, VNC, noVNC, Python, xdotool (real OS-level mouse/keyboard)
RUN apt-get update && apt-get install -y \
    python3 python3-pip \
    xvfb x11vnc novnc websockify \
    xdotool \
    libnss3 libatk1.0-0 libatk-bridge2.0-0 \
    libcups2 libdrm2 libxkbcommon0 libxcomposite1 \
    libxdamage1 libxfixes3 libxrandr2 libgbm1 \
    libpango-1.0-0 libcairo2 libasound2 \
    wget curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Python deps first (layer cache)
COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt

# Install Playwright browser
RUN playwright install chromium && playwright install-deps chromium

# Copy app code
COPY . .

RUN chmod +x start.sh

EXPOSE 6080
EXPOSE 8080

CMD ["./start.sh"]
