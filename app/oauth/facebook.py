from flask_dance.contrib.facebook import make_facebook_blueprint

from app.oauth.utils import connect_provider, make_token_storage

blueprint = make_facebook_blueprint(storage=make_token_storage())
connect_provider(blueprint, '/me?fields=id,name', login_fields=['name', 'id'])
