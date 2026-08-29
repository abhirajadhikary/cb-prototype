"""
Web entry point.

Run the Flask dev server:
    python web.py

Or with Gunicorn in production:
    gunicorn "app.web.server:create_app()" --bind 0.0.0.0:5000
"""
from app.web.server import create_app

app = create_app()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
