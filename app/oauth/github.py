from flask_dance.contrib.github import make_github_blueprint

from app.oauth.utils import connect_provider, make_token_storage

blueprint = make_github_blueprint(storage=make_token_storage())
connect_provider(blueprint, '/user', login_fields=['login', 'id'])
