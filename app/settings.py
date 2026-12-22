# Settings common to all environments (development|staging|production)
# Place environment specific settings in local_settings.py
# An example file (local_settings_example.py) can be used as a starting point

import os

# Application settings
APP_NAME = "Flask-User starter app"
APP_SYSTEM_ERROR_SUBJECT_LINE = APP_NAME + " system error"

# Flask settings
SESSION_COOKIE_SAMESITE = 'Lax'  # Do not send cookies along with requests from other sites
REMEMBER_COOKIE_SAMESITE = 'Lax'
PROXY_COUNT = 0  # Number of reverse proxies in front of this app. See flask_app.py

# Flask-SQLAlchemy settings
SQLALCHEMY_TRACK_MODIFICATIONS = False

# Flask-Limiter settings
# Each visitor (IP address) can submit each of these forms this many times
RATELIMIT_FORMS = '10 per minute;100 per hour'
RATELIMIT_FORM_ENDPOINTS = [
    'user.login',
    'user.register',
    'user.forgot_password',
    'user.reset_password',
    'user.resend_email_confirmation',
    'user.change_password',
    'user.linkemail',
]
# Every server process counts separately and forgets its counts on a restart. For exact limits, use
# for example 'redis://localhost:6379' (and add redis to requirements.txt)
RATELIMIT_STORAGE_URI = 'memory://'

# Flask-User settings
USER_APP_NAME = APP_NAME
USER_APP_VERSION = 'v1.0'  # Shown in the page footer
USER_CORPORATION_NAME = 'MyCorp'  # Shown in the page footer
USER_COPYRIGHT_YEAR = 2026  # Shown in the page footer
USER_ENABLE_CHANGE_PASSWORD = True  # Allow users to change their password
USER_ENABLE_CHANGE_USERNAME = False  # Allow users to change their username
USER_ENABLE_CONFIRM_EMAIL = True  # Force users to confirm their email
USER_ENABLE_FORGOT_PASSWORD = True  # Allow users to reset their passwords
USER_ENABLE_EMAIL = True  # Register with Email
USER_ENABLE_REGISTER = True  # Allow new users to register
USER_REQUIRE_RETYPE_PASSWORD = True  # Prompt for `retype password`
USER_ENABLE_USERNAME = False  # Register and Login with username
USER_AFTER_LOGIN_ENDPOINT = 'main.member_page'
USER_AFTER_LOGOUT_ENDPOINT = 'main.home_page'

# OAuth sign-in. A provider is enabled when its client ID and secret are set in local_settings.py
GOOGLE_OAUTH_CLIENT_ID = ''
GOOGLE_OAUTH_CLIENT_SECRET = ''
FACEBOOK_OAUTH_CLIENT_ID = ''
FACEBOOK_OAUTH_CLIENT_SECRET = ''
GITHUB_OAUTH_CLIENT_ID = ''
GITHUB_OAUTH_CLIENT_SECRET = ''

# Steam sign-in uses OpenID 2.0 and does not require OAuth client credentials.
# STEAM_API_KEY is optional and only used to fetch a display name.
STEAM_OPENID_ENABLED = True
STEAM_API_KEY = os.getenv('STEAM_API_KEY', '')

# Send error emails to these addresses, when DEBUG is off
ADMINS = []
