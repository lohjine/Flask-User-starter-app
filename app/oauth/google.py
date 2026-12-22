from flask_dance.contrib.google import make_google_blueprint

from app.oauth.utils import connect_provider, make_token_storage

# These are the full names of the scopes, because sign-in fails if Google replies with other names than requested
blueprint = make_google_blueprint(
    scope=['openid', 'https://www.googleapis.com/auth/userinfo.email', 'https://www.googleapis.com/auth/userinfo.profile'],
    storage=make_token_storage(),
)
connect_provider(blueprint, '/oauth2/v2/userinfo', login_fields=['email', 'id'])
