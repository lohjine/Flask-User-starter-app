from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

# Counts requests per IP address. Configured with the RATELIMIT_* settings in app/settings.py.
limiter = Limiter(key_func=get_remote_address)
