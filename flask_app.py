# This file is used for hosting at PythonAnywhere.com
# 'app' must point to a Flask Application object.

from app import create_app

# PythonAnywhere runs apps behind one reverse proxy. Without this setting every visitor appears to
# have the IP address of that proxy, and they would all share the same rate limits.
# Set it to 0 when visitors connect to this app directly.
app = create_app({'PROXY_COUNT': 1})
