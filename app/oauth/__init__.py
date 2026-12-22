"""OAuth and OpenID providers. Each one is enabled in app/__init__.py when it is configured."""

from .google import blueprint as google_blueprint
from .facebook import blueprint as facebook_blueprint
from .github import blueprint as github_blueprint
from .steam import blueprint as steam_blueprint
