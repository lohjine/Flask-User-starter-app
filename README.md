## Changes in fork

* Upgraded package versions, e.g. Flask -> 3.*
* Upgraded Bootstrap to v5
* Added OAuth/OpenID support (Google, Facebook, GitHub, Steam)
* Users can change their email address
* Added rate limits on the account forms with Flask-Limiter (see `RATELIMIT_*` in app/settings.py)
* Added error log to logs/ directory
* Changed First name/Last name to be optional, since default register form does not have either field
* Added recaptcha v2 support

# Flask-User starter app

This code base serves as starting point for writing your next Flask application.

It uses Flask-User v1.1.

Do you have a site that started as a copy of this app? See [UPGRADING.md](UPGRADING.md).

## Code characteristics

* Well organized directories with lots of comments
    * app
        * models
        * oauth
        * static
        * templates
        * views
    * tests
* Includes database migration framework (`Flask-Migrate`)
* Sends error emails to admins for unhandled exceptions

## Setting up a development environment

Requires Python 3.11 or higher.

This app uses the Flask-User library from a sibling directory, so clone both:

    parent/
      Flask-User/
      Flask-User-starter-app/

    # Clone the code repositories
    git clone https://github.com/lohjine/Flask-User.git
    git clone https://github.com/lohjine/Flask-User-starter-app.git
    cd Flask-User-starter-app

    # Create virtual environment
    python -m venv .venv
    .venv\Scripts\Activate.ps1        # Windows
    source .venv/bin/activate         # Linux and macOS

    # Install required Python packages
    python -m pip install -r requirements.txt

The requirements install `../Flask-User` in editable mode, so changes to the
library take effect right away.


## Configuring local settings

Copy the `local_settings_example.py` file to `local_settings.py`.

    cp app/local_settings_example.py app/local_settings.py

Edit the `local_settings.py` file for your database, mail server, OAuth/OpenID
providers and Recaptcha keys. It is ignored by git, because it holds your secrets.

Settings that are the same everywhere are in `app/settings.py`.


## Going to production

Check these settings in `app/local_settings.py`:

- `DEBUG = False`
- `SECRET_KEY`: a new secret. The app refuses to start with the example value. Generate one with

      python -c "import secrets; print(secrets.token_urlsafe(48))"

- `SESSION_COOKIE_SECURE = True` and `REMEMBER_COOKIE_SECURE = True`: only send cookies over https.
- `OAUTHLIB_INSECURE_TRANSPORT`: remove this line, or only set it when `DEBUG` is on.
- `TRUSTED_HOSTS`: your domain name(s). Links in emails are made from the host name of the request.
- `ADMINS`: who receives an email when an error occurs.
- `MAIL_*`: an account for application mail, instead of your personal password.

`PROXY_COUNT` must be the number of reverse proxies in front of the app. Rate limits
are counted per IP address, so with a wrong value visitors either share one limit or can
avoid it. `flask_app.py` sets it to 1, which is right for PythonAnywhere.

Rate limits are kept in memory for each server process. Set `RATELIMIT_STORAGE_URI` to
use shared storage, such as Redis.

Delete the example users that `init_db.py` creates, or change their passwords.


## Initializing the Database

    # Create DB tables and populate the roles and users tables
    # This deletes existing data. It asks for confirmation if there are tables already.
    python init_db.py

    # Optional: create migration infrastructure for an app you are developing
    flask db init


## Migrating Database

    # Do a backup, e.g.
    sqlite3 app.sqlite ".backup backup_app.sqlite"

    # Creating a migration
    flask db migrate -m "changes"

    # Check migrations/versions/*.py for correct migration generation, then
    flask db upgrade


## Running the app

    # Start the Flask development web server
    flask --app flask_app.py run

Point your web browser to http://localhost:5000/

You can make use of the following users:
- email `member@example.com` with password `Password1`.
- email `admin@example.com` with password `Password1`.


## Running the automated tests

    python -m pytest tests -q


## Signing in with Google, Facebook, GitHub and Steam

A button appears for each provider that is configured in `app/local_settings.py`. Create
the client ID and secret at the provider, and enter this callback URL there:

| Provider | Settings | Create them at | Callback URL |
| --- | --- | --- | --- |
| Google | `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` | [Google Cloud console](https://console.cloud.google.com/apis/credentials) | `https://example.com/login/google/authorized` |
| Facebook | `FACEBOOK_OAUTH_CLIENT_ID`, `FACEBOOK_OAUTH_CLIENT_SECRET` | [Meta for Developers](https://developers.facebook.com/apps/) | `https://example.com/login/facebook/authorized` |
| GitHub | `GITHUB_OAUTH_CLIENT_ID`, `GITHUB_OAUTH_CLIENT_SECRET` | [GitHub developer settings](https://github.com/settings/developers) | `https://example.com/login/github/authorized` |
| Steam | `STEAM_OPENID_ENABLED = True` | Not needed. [`STEAM_API_KEY`](https://steamcommunity.com/dev/apikey) is optional, to show the name of the account. | Not needed |

Signing in for the first time creates an account, unless `USER_ENABLE_REGISTER` is off or
`USER_REQUIRE_INVITATION` is on. These accounts have no email address or password. On the
profile page, users can link other providers, unlink them, and add an email and password.

To add a provider that [Flask-Dance supports](https://flask-dance.readthedocs.io/en/latest/providers.html):
copy `app/oauth/github.py`, add its name to `OAUTH_PROVIDER_LABELS` in `app/oauth/utils.py`, and
register its blueprint in `app/__init__.py`.


## Trouble shooting

If you make changes in the Models and run into DB schema issues, either create a
migration (see above), or run `python init_db.py` to start with an empty database.


## See also

* [FlaskDash](https://github.com/twintechlabs/flaskdash) is a starter app for Flask
  with [Flask-User](https://readthedocs.org/projects/flask-user/)
  and [CoreUI](https://coreui.io/) (A Bootstrap Admin Template).

## Acknowledgements

With thanks to the following Flask extensions:

* [Alembic](https://alembic.sqlalchemy.org/)
* [Flask](https://flask.palletsprojects.com/)
* [Flask-Dance](https://flask-dance.readthedocs.io/)
* [Flask-Limiter](https://flask-limiter.readthedocs.io/)
* [Flask-Login](https://flask-login.readthedocs.io/)
* [Flask-Migrate](https://flask-migrate.readthedocs.io/)
* [Flask-User](https://flask-user.readthedocs.io/en/latest/)

<!-- Please consider leaving this line. Thank you -->
[Flask-User-starter-app](https://github.com/lingthio/Flask-User-starter-app) was used as a starting point for this code repository.


## Authors

- Ling Thio -- ling.thio AT gmail DOT com
