import os

# *****************************
# Environment specific settings
# *****************************

# DO NOT use "DEBUG = True" in production environments
DEBUG = True

# DO NOT use unsecure secrets in production environments.
# Generate a safe one with:
#     python -c "import secrets; print(secrets.token_urlsafe(48))"
# Flask-User token encryption requires at least 32 bytes of SECRET_KEY text.
SECRET_KEY = 'This is an UNSECURE Secret. CHANGE THIS for production environments.'

# Production: only accept requests for your own domain, and only send cookies over https
# TRUSTED_HOSTS = ['www.example.com']
SESSION_COOKIE_SECURE = not DEBUG
REMEMBER_COOKIE_SECURE = not DEBUG

# SQLAlchemy settings
SQLALCHEMY_DATABASE_URI = 'sqlite:///../app.sqlite'
SQLALCHEMY_TRACK_MODIFICATIONS = False    # Avoids a SQLAlchemy Warning

# OAuth
os.environ['OAUTHLIB_RELAX_TOKEN_SCOPE'] = '1' # Indicates that it's OK for Google to return different OAuth scopes than requested; Google does that sometimes.
if DEBUG:
    os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1' # Allows OAuth over http:// for development only

GOOGLE_OAUTH_CLIENT_ID = ''
GOOGLE_OAUTH_CLIENT_SECRET = ''

FACEBOOK_OAUTH_CLIENT_ID = ''
FACEBOOK_OAUTH_CLIENT_SECRET = ''

GITHUB_OAUTH_CLIENT_ID = ''
GITHUB_OAUTH_CLIENT_SECRET = ''

STEAM_OPENID_ENABLED = True
STEAM_API_KEY = ''

# recaptcha v2
RECAPTCHA_PUBLIC_KEY = ''
RECAPTCHA_PRIVATE_KEY = ''

# Flask-Mail settings
# For smtp.gmail.com to work, you MUST create an app password (your normal password is refused):
# https://myaccount.google.com/apppasswords
MAIL_SERVER = 'smtp.gmail.com'
MAIL_PORT = 587
MAIL_USE_SSL = False
MAIL_USE_TLS = True
MAIL_USERNAME = 'yourname@gmail.com'
MAIL_PASSWORD = 'password'

# Sendgrid settings
SENDGRID_API_KEY='place-your-sendgrid-api-key-here'

# Flask-User settings
USER_APP_NAME = 'Flask-User starter app'
USER_EMAIL_SENDER_NAME = 'Your name'
USER_EMAIL_SENDER_EMAIL = 'yourname@gmail.com'

# Unhandled errors are emailed to these addresses, when DEBUG is off
ADMINS = [
    '"Admin One" <admin1@gmail.com>',
    ]
