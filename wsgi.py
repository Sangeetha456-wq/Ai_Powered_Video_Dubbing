import os
import sys

# Ensure project directory is in sys.path and set as current working directory
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)
os.chdir(PROJECT_DIR)

import logging
from app import create_app

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("BhashaDubWSGI")

app = create_app()

if __name__ == "__main__":
    from waitress import serve
    port = int(os.getenv("PORT", 5000))
    host = os.getenv("HOST", "0.0.0.0")
    logger.info(f"Starting Production WSGI Server (Waitress) on http://localhost:{port}")
    print(f"\n* Serving BhashaDub AI on Production WSGI Server (Waitress)")
    print(f"* Available locally at: http://localhost:{port}")
    print(f"* Press Ctrl+C to stop.\n")
    serve(app, host=host, port=port, threads=8)
