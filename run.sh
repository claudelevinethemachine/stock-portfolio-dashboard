#!/bin/bash
# ─────────────────────────────────────────────────────────
#  Portfolio Dashboard — Quick Start
#  Usage: bash run.sh
# ─────────────────────────────────────────────────────────

echo ""
echo "📈  Portfolio Dashboard"
echo "─────────────────────────────────────"

# Check Python
if ! command -v python3 &>/dev/null; then
  echo "❌  Python 3 is required. Install from https://python.org"
  exit 1
fi

# Check Node
if ! command -v node &>/dev/null; then
  echo "❌  Node.js is required. Install from https://nodejs.org"
  exit 1
fi

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Kill any stale processes from a previous run ─────────
echo ""
echo "🧹  Clearing ports 8000 and 5173..."
lsof -ti:8000 | xargs kill -9 2>/dev/null && echo "   Killed old backend on :8000" || true
lsof -ti:5173 | xargs kill -9 2>/dev/null && echo "   Killed old frontend on :5173" || true
sleep 1

# ── Backend ──────────────────────────────────────────────
echo ""
echo "🔧  Setting up backend..."
cd "$ROOT_DIR/backend"

# Install Python packages directly (no virtual environment needed)
# --user installs to your home folder, --break-system-packages is the fallback for newer Macs
echo "   Installing Python dependencies..."
if pip3 install -q --user -r "$ROOT_DIR/requirements.txt" 2>/dev/null; then
  echo "   Python packages installed."
elif pip3 install -q --break-system-packages -r "$ROOT_DIR/requirements.txt" 2>/dev/null; then
  echo "   Python packages installed."
else
  pip3 install -r "$ROOT_DIR/requirements.txt"
fi

# Add common user Python bin paths to PATH so uvicorn is found
export PATH="$HOME/.local/bin:$HOME/Library/Python/3.9/bin:$HOME/Library/Python/3.10/bin:$HOME/Library/Python/3.11/bin:$HOME/Library/Python/3.12/bin:$HOME/Library/Python/3.13/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

echo "   Starting backend on http://localhost:8000 ..."
python3 -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!
echo "   Backend PID: $BACKEND_PID"

# Wait for backend to be ready
sleep 3

# ── Frontend ─────────────────────────────────────────────
echo ""
echo "🎨  Setting up frontend..."
cd "$ROOT_DIR/frontend"

if [ ! -d "node_modules" ]; then
  echo "   Installing Node dependencies (first run, takes ~30s)..."
  npm install
fi

echo "   Starting frontend on http://localhost:5173 ..."
npm run dev &
FRONTEND_PID=$!

echo ""
echo "✅  Dashboard running!"
echo ""
echo "   ➜  Open this in your browser:  http://localhost:5173"
echo ""
echo "   ⏳  Prices are loading in the background (~5 seconds via FMP API)."
echo "       The dashboard will show a progress bar while loading."
echo "       It refreshes automatically when prices are ready."
echo ""
echo "   Press Ctrl+C to stop."
echo ""

# Cleanup on exit
trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; echo ''; echo 'Stopped.'" INT TERM

wait $BACKEND_PID $FRONTEND_PID
