#!/bin/bash
set -e

echo ""
echo "=================================="
echo "  Playwright Pixel QA — Starting"
echo "=================================="

# 1. Virtual display
echo "🖥️  Starting virtual display (Xvfb)..."
Xvfb :1 -screen 0 1280x800x24 -ac &
sleep 1

# 2. VNC server
echo "🔗 Starting VNC server..."
x11vnc -display :1 -forever -nopw -shared -bg -o /tmp/x11vnc.log
sleep 1

# 3. noVNC on port 6080
echo "🌐 Starting noVNC (port 6080)..."
websockify --web=/usr/share/novnc/ 6080 localhost:5900 &
sleep 1

# 4. Chat UI on port 8080
echo "💬 Starting Chat UI (port 8080)..."
python3 ui/server.py &
sleep 1

echo ""
echo "=================================="
echo "✅ Ready!"
echo ""
echo "👁️  Watch browser live:"
echo "   http://localhost:6080/vnc_lite.html"
echo ""
echo "💬 Send tasks via Chat UI:"
echo "   http://localhost:8080"
echo "=================================="
echo ""

tail -f /dev/null
