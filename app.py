import os
import logging
from flask import Flask, jsonify, render_template, request
from config import Config
from database.db import init_db
from routes.main_routes import main_bp
from routes.api_routes import api_bp

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("BhashaDubApp")

def create_app(config_class=Config):
    """Application factory for BhashaDub AI."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Initialize directories and SQLite schema
    Config.init_directories()
    with app.app_context():
        try:
            init_db()
            logger.info("Database initialized successfully.")
        except Exception as e:
            logger.error(f"Database initialization failed: {e}")

    # Register blueprints
    app.register_blueprint(main_bp)
    app.register_blueprint(api_bp)

    # Error handlers
    @app.errorhandler(404)
    def not_found_error(error):
        if request.path.startswith("/api/"):
            return jsonify({"success": False, "error": "Endpoint or resource not found"}), 404
        return render_template("base.html", page_title="Page Not Found", content="<div class='container py-5 text-center'><h2>404 - Page Not Found</h2><p class='text-muted'>The requested page does not exist.</p><a href='/' class='btn btn-primary mt-3'>Back to Home</a></div>"), 404

    @app.errorhandler(413)
    def request_entity_too_large(error):
        if request.path.startswith("/api/"):
            return jsonify({"success": False, "error": "File size exceeds maximum permitted limit (250MB)."}), 413
        return render_template("base.html", page_title="File Too Large", content="<div class='container py-5 text-center'><h2>File Too Large</h2><p class='text-muted'>Maximum allowed upload size is 250MB.</p><a href='/dubbing' class='btn btn-primary mt-3'>Try Another File</a></div>"), 413

    @app.errorhandler(500)
    def internal_error(error):
        logger.error(f"Internal server error: {error}")
        if request.path.startswith("/api/"):
            return jsonify({"success": False, "error": "An internal server error occurred."}), 500
        return render_template("base.html", page_title="Server Error", content="<div class='container py-5 text-center'><h2>Internal Error</h2><p class='text-muted'>Something went wrong on the server.</p><a href='/' class='btn btn-primary mt-3'>Back to Home</a></div>"), 500

    return app

app = create_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    host = os.getenv("HOST", "0.0.0.0")
    debug_mode = os.getenv("FLASK_DEBUG", "0") in ("1", "true", "True")

    if debug_mode:
        logger.info(f"Starting BhashaDub AI (Flask Development Server) on http://localhost:{port}")
        app.run(host=host, port=port, debug=True)
    else:
        try:
            from waitress import serve
            print(f"\n=======================================================")
            print(f"  BhashaDub AI — Production WSGI Server (Waitress)")
            print(f"  Live at: http://localhost:{port} (host: {host})")
            print(f"  Production ready: Multi-threaded (8 workers)")
            print(f"  Press Ctrl+C to stop.")
            print(f"=======================================================\n")
            serve(app, host=host, port=port, threads=8)
        except ImportError:
            logger.info(f"Starting BhashaDub AI Web Server on http://localhost:{port}")
            app.run(host=host, port=port, debug=Config.DEBUG)
