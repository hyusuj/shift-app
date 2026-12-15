"""SHIFT application entry point and dependency composition."""

import os

from dotenv import load_dotenv
from flask import Flask
from flask_wtf.csrf import CSRFProtect

if __package__:
    from .config import AUDIENCE_GUIDANCE, AUDIENCES, MAX_REQUEST_BYTES, TONES
    from .controller import ShiftController
    from .services import AccountRepository, DatabaseService, GeminiTextConverter, HistoryRepository, UploadProcessor
else:
    from config import AUDIENCE_GUIDANCE, AUDIENCES, MAX_REQUEST_BYTES, TONES
    from controller import ShiftController
    from services import AccountRepository, DatabaseService, GeminiTextConverter, HistoryRepository, UploadProcessor

load_dotenv()


class ShiftApplication:
    """Builds and wires the Flask app and its application services."""

    def __init__(self):
        self.flask_app = Flask(__name__)
        self._configure_flask()
        self._register_extensions()
        self._register_services()

    def _configure_flask(self):
        self.flask_app.secret_key = os.getenv("FLASK_SECRET_KEY", "local-development-only")
        self.flask_app.config.update(
            MAX_CONTENT_LENGTH=MAX_REQUEST_BYTES,
            SESSION_COOKIE_HTTPONLY=True,
            SESSION_COOKIE_SAMESITE="Lax",
            SESSION_COOKIE_SECURE=False,
        )

    def _register_extensions(self):
        self.csrf = CSRFProtect(self.flask_app)

    def _register_services(self):
        self.database = DatabaseService()
        self.accounts = AccountRepository(self.database)
        self.history = HistoryRepository(self.database)
        self.converter = GeminiTextConverter(TONES, AUDIENCES, AUDIENCE_GUIDANCE)
        self.uploads = UploadProcessor()
        self.controller = ShiftController(
            self.flask_app,
            self.database,
            self.accounts,
            self.history,
            self.converter,
            self.uploads,
        )
        self.controller.register_routes()

    def run(self):
        self.flask_app.run(
            host="0.0.0.0",
            port=int(os.getenv("PORT", "5000")),
            debug=os.getenv("FLASK_DEBUG") == "1",
        )


application = ShiftApplication()
app = application.flask_app


if __name__ == "__main__":
    application.run()
