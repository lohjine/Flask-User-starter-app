# __init__.py is a special Python file that allows a directory to become
# a Python package so it can be accessed using the 'import' statement.

import logging
import os
from logging.handlers import WatchedFileHandler

from flask import flash, Flask, redirect, render_template, url_for
from flask_sqlalchemy import SQLAlchemy
from flask_mail import Mail, Message
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFError, CSRFProtect
from oauthlib.oauth2 import OAuth2Error
from werkzeug.middleware.proxy_fix import ProxyFix
from wtforms.fields import HiddenField

from core import limiter


# Instantiate Flask extensions
csrf_protect = CSRFProtect()
db = SQLAlchemy()
mail = Mail()
migrate = Migrate()

# Initialize Flask Application
def create_app(extra_config_settings=None):
    """Create a Flask application.
    """
    # Instantiate Flask
    app = Flask(__name__)

    # Load common settings
    app.config.from_object('app.settings')
    # Load environment specific settings
    app.config.from_object('app.local_settings')
    # Load extra settings from extra_config_settings param
    app.config.update(extra_config_settings or {})
    check_settings(app)

    # Use the visitor's IP address and scheme, instead of those of the reverse proxy
    if app.config['PROXY_COUNT']:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=app.config['PROXY_COUNT'], x_proto=app.config['PROXY_COUNT'])

    # Setup Flask-Limiter
    limiter.init_app(app)

    # Setup Flask-SQLAlchemy
    db.init_app(app)

    # Setup Flask-Migrate
    migrate.init_app(app, db)

    # Setup Flask-Mail
    mail.init_app(app)

    # Setup WTForms CSRFProtect
    csrf_protect.init_app(app)

    # Register blueprints
    from .views import register_blueprints
    register_blueprints(app)

    # Add OAuth (through Flask-Dance) and Steam sign-in, for each provider that is configured
    if app.config['GOOGLE_OAUTH_CLIENT_ID'] and app.config['GOOGLE_OAUTH_CLIENT_SECRET']:
        from .oauth import google_blueprint
        app.register_blueprint(google_blueprint, url_prefix="/login")

    if app.config['FACEBOOK_OAUTH_CLIENT_ID'] and app.config['FACEBOOK_OAUTH_CLIENT_SECRET']:
        from .oauth import facebook_blueprint
        app.register_blueprint(facebook_blueprint, url_prefix="/login")

    if app.config['GITHUB_OAUTH_CLIENT_ID'] and app.config['GITHUB_OAUTH_CLIENT_SECRET']:
        from .oauth import github_blueprint
        app.register_blueprint(github_blueprint, url_prefix="/login")

    if app.config['STEAM_OPENID_ENABLED']:
        from .oauth import steam_blueprint
        app.register_blueprint(steam_blueprint, url_prefix="/login")

    # Define bootstrap_is_hidden_field for flask-bootstrap's bootstrap_wtf.html
    def is_hidden_field_filter(field):
        return isinstance(field, HiddenField)

    app.jinja_env.globals['bootstrap_is_hidden_field'] = is_hidden_field_filter

    # Log errors to a file, and email them to app.config.ADMINS
    init_error_log(app)
    init_email_error_handler(app)

    # Setup Flask-User to handle user account related forms
    from .models.user_models import User, UserManagerExtended
    UserManagerExtended(app, db, User)

    # Limit the number of times that a visitor can submit the account forms
    for endpoint in app.config['RATELIMIT_FORM_ENDPOINTS']:
        limit = limiter.limit(app.config['RATELIMIT_FORMS'], methods=['POST'])
        app.view_functions[endpoint] = limit(app.view_functions[endpoint])

    @app.context_processor
    def context_processor():
        from .oauth.utils import OAUTH_PROVIDER_LABELS
        # The providers that are configured, for example: {'google': 'Google'}
        return dict(oauth_providers={
            name: label for name, label in OAUTH_PROVIDER_LABELS.items() if name in app.blueprints})

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
        response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        return response

    @app.errorhandler(CSRFError)
    @app.errorhandler(404)
    @app.errorhandler(429)
    def error_page(error):
        return render_template('main/error_page.html', error=error), error.code

    @app.errorhandler(OAuth2Error)
    def oauth_error_page(error):
        # For example: the page was reloaded, or a sign-in was completed in another browser tab
        app.logger.warning('OAuth sign-in failed: %s', error)
        flash('Signing in has failed. Please try again.', 'error')
        return redirect(url_for('user.login'))

    return app


def check_settings(app):
    """Refuse to start a production site with settings that are only safe for development."""
    if not app.debug and not app.testing and 'UNSECURE' in app.config['SECRET_KEY']:
        raise RuntimeError(
            'SECRET_KEY still has its example value. Anyone can sign in as any user with it. '
            'Set a new SECRET_KEY in app/local_settings.py. Generate one with: '
            'python -c "import secrets; print(secrets.token_urlsafe(48))"')

    # OAuthLib allows http:// for any value of this variable, including '0'
    if os.environ.get('OAUTHLIB_INSECURE_TRANSPORT') == '0':
        del os.environ['OAUTHLIB_INSECURE_TRANSPORT']


def init_error_log(app):
    """Write error-level messages to logs/flask_app_error.log."""
    log_dir = os.path.join(os.path.dirname(app.root_path), 'logs')
    os.makedirs(log_dir, exist_ok=True)
    file_handler = WatchedFileHandler(os.path.join(log_dir, 'flask_app_error.log'), encoding='utf-8', delay=True)
    file_handler.setLevel(logging.ERROR)
    file_handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s : %(message)s'))
    app.logger.addHandler(file_handler)


class MailErrorHandler(logging.Handler):
    """Emails log messages to the admins, with the same mail settings as all other emails."""

    def __init__(self, app):
        super().__init__(logging.ERROR)
        self.app = app

    def emit(self, record):
        try:
            with self.app.app_context():
                mail.send(Message(
                    subject=self.app.config['APP_SYSTEM_ERROR_SUBJECT_LINE'],
                    sender=self.app.config['USER_EMAIL_SENDER_EMAIL'],
                    recipients=self.app.config['ADMINS'],
                    body=self.format(record)))
        except Exception:
            self.handleError(record)


def init_email_error_handler(app):
    """
    Initialize a logger to send emails on error-level messages.
    Unhandled exceptions will now send an email message to app.config.ADMINS.
    """
    # Do not send error emails while developing
    if app.debug or not app.config['ADMINS']:
        return

    app.logger.addHandler(MailErrorHandler(app))

    # Log errors using: app.logger.error('Some error message')
