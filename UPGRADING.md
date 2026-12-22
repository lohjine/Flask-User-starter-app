# Upgrading a site to Flask-User v1.1

This guide is for sites that started as a copy of this starter app, and install the
Flask-User library as a package. It is written for both people and AI agents.

A site gets changes in two ways:

| Part | Where it lives | How a site gets the changes |
| --- | --- | --- |
| Flask-User library | A pinned line in `requirements.txt` | Change the pin. See step 2. |
| Starter app | Copied into the site, and changed since | Copy the parts that you need by hand. See step 5. |

What changed, and why, is listed in [CHANGELOG.md](CHANGELOG.md) for the starter app and in
[CHANGES.rst](https://github.com/lohjine/Flask-User/blob/master/CHANGES.rst) for the library.

**What your visitors notice:** they stay signed in, and their passwords keep working. Links
in emails that were sent before the upgrade (confirm email, reset password and, from v1.0.2.2,
invitations) stop working. They can request a new one.


## 1. Before you start

1. Make a branch, and back up the database.
2. Check which versions the site uses now, with the Python of the site:

       python --version
       python -m pip list | grep -iE "flask|sqlalchemy|werkzeug|passlib|bcrypt"

   Python 3.10 or higher is required, and 3.11 or higher for the starter app.
3. Install the new versions in a **new** virtual environment, and keep the old one. That makes
   it easy to go back.

AI agents: do not print, copy or commit `app/local_settings.py`, `.env`, `*.ini` or database files.
Test with a copy of the site that has its own empty database. Check first that starting the
app does not also start scrapers, bots, scheduled jobs or emails.


## 2. Update the packages

Replace the Flask-User line in `requirements.txt`:

    Flask-User @ https://github.com/lohjine/Flask-User/archive/refs/tags/v1.1.0.zip

`Flask-User==1.0.2.2` from PyPI is the original library, without any of the fixes in this
repository. PyPI does not have v1.1.0.

Copy the versions of the other packages from [requirements.txt](requirements.txt) of this
starter app. They have been tested together. In particular:

- Remove pins of `passlib` 1.7 and `bcrypt` 4.0, also from a `constraints.txt`. The library needs
  `passlib>=1.9` and `bcrypt>=4,<5`. bcrypt 5 refuses passwords of more than 72 bytes.
- Remove `Flask-Script`. It does not work with Flask 2 and higher.

### Extra steps when the site has Flask 2, Flask-SQLAlchemy 2 or older

- **SQLite: check the path of the database before you start the site.** Relative paths now start
  in the `instance` directory instead of in `app`. With the wrong path the site starts with a
  new, empty database, as if all users are gone.

  | `SQLALCHEMY_DATABASE_URI` | Flask-SQLAlchemy 2 | Flask-SQLAlchemy 3 |
  | --- | --- | --- |
  | `sqlite:///../app.sqlite` | `app.sqlite` | `app.sqlite` (no change needed) |
  | `sqlite:///app.sqlite` | `app/app.sqlite` | `instance/app.sqlite`. Use `sqlite:///../app/app.sqlite`. |

- Remove `MigrateCommand` from `from flask_migrate import Migrate, MigrateCommand`. Use
  `flask --app flask_app.py db upgrade` instead of `python manage.py db upgrade`.
- Scripts that use the database outside of a request need `with app.app_context():`.
- Raw SQL needs `db.session.execute(text('...'))`, with `from sqlalchemy import text`. `db.engine.execute()`
  has been removed.
- `Markup` and `escape` now come from `markupsafe` instead of `flask`. `@app.before_first_request`
  has been removed.


## 3. Find what to change

Run this in the directory of the site. Every line that it prints needs one of the changes in step 4.

    grep -rnE --include=*.py --include=*.html --exclude-dir=venv --exclude-dir=.venv \
      "message ?\| ?safe|Dear \{\{|MigrateCommand|flask_script|def register_view|def _do_login_user|def linkemail_view|def login_required|token_manager\.verify_token|generate_confirm_email_token|USER_ENABLE_REGISTRATION|USER_AUTO_LOGIN\b|__about__|lazy_gettext as _" .


## 4. Change your code

### `{{ message|safe }}` in `layout.html`

Change it to `{{ message }}`. **This is a security fix**: flash messages can contain text from
the address of the page. Use `flash(Markup('...'))` for your own messages that contain HTML.

### `{{ user.email }}` in `flask_user/emails/base_message.html`

Change it to `{{ email }}`, which is the address that the email is sent to. This only matters for sites with
provider sign-in or multiple emails per user. Without it, some emails start with 'Dear None'.

### `def register_view`

Delete your copy of this method, because it does not receive fixes. Move your additions to
`customize_new_user()`, which is called before a new user is saved:

    class CustomUserManager(UserManager):

        def customize_new_user(self, user, register_form):
            user.unsubscribe_key = secrets.token_urlsafe(20)

`register_form` is `None` for users that sign up with Google, Facebook, GitHub or Steam. Fields
of your registration form that have the same name as a column are saved automatically.

If you do keep a copy that uses invitations: replace
`self.token_manager.verify_token(invite_token, self.USER_INVITE_EXPIRATION)` with
`self.verify_invite_token(invite_token)`. Otherwise all invitations are rejected. Also call
`self.invitation_accepted(user_invitation)` after saving the user, so that they work only once.

### `def _do_login_user`

Keep only your own checks, and leave the rest to the library:

    def _do_login_user(self, user, safe_next_url, remember_me=False):
        if user and user.banned:
            flash('Your account is banned.', 'error')
            return redirect(url_for('user.login'))
        return super()._do_login_user(user, safe_next_url, remember_me)

### `def login_required` in `app/views/decorators.py`

Import `login_required`, `roles_required` and `roles_accepted` from `flask_user` instead. Let
them accept users that signed in with a provider by adding this to your `UserManager`:

    def user_is_confirmed(self, user):
        return bool(user.oauth) or super().user_is_confirmed(user)

You can keep your own decorators if they do more than this.

### `def linkemail_view`

See 'Sites with Google, Facebook or Steam sign-in' in step 5.

### `generate_confirm_email_token(user.id)`

Pass the user instead of the ID: `generate_confirm_email_token(user)`. This is mostly used in tests.

### `USER_ENABLE_REGISTRATION`

This setting does nothing, and never has. The name is `USER_ENABLE_REGISTER`. **If you
have set it to `False`, registration is still open.** Also delete `USER_AUTO_LOGIN`, which has been removed.

### `__about__`

Delete this workaround for bcrypt (usually in `core.py`). passlib 1.9 does not need it.

### `lazy_gettext as _`

This is fine for form labels and validators. Do not use it in `flash()`, because that fails when Flask-Babel is
installed. Use `from flask_user.translation_utils import gettext` there.

### Your own templates

- `flask_user/_macros.html` now produces markup for Bootstrap 5, which also works with Bootstrap 4.
  Sites with Bootstrap 3 should keep the old file as `app/templates/flask_user/_macros.html`. Get it from the
  library with `git show ff4586a:flask_user/templates/flask_user/_macros.html`.
- `flask_user/manage_emails.html`: the actions now need a `POST` form with a CSRF token. Start
  again from the template in the library.

### Behavior that changed

- Registering with an email that is already in use no longer shows an error. The page looks the same
  as for a new user, and the owner of the address gets an email. This hides who has an account. Set
  `USER_SHOW_EMAIL_DOES_NOT_EXIST = True` to show the error again.
- Changing a password signs out the other devices of that user, and a disabled user is signed out right away.


## 5. Copy the security fixes of the starter app

Your site does not get these by updating the library.

### Limit sign-in attempts

The library does not limit how often someone can try a password. Copy `RATELIMIT_FORMS`, `RATELIMIT_FORM_ENDPOINTS` and
`RATELIMIT_STORAGE_URI` from [app/settings.py](app/settings.py) to yours. Remove `user.linkemail` from the list if your
site does not have that page. Then add this to `create_app()`, after the `UserManager` has been created:

    for endpoint in app.config['RATELIMIT_FORM_ENDPOINTS']:
        limit = limiter.limit(app.config['RATELIMIT_FORMS'], methods=['POST'])
        app.view_functions[endpoint] = limit(app.view_functions[endpoint])

If the site has no limiter yet, also copy [core.py](core.py), and call `limiter.init_app(app)` after the
settings have been loaded.

Behind a reverse proxy, such as nginx or PythonAnywhere, also copy `PROXY_COUNT` and the lines with `ProxyFix`. Otherwise all
visitors share one limit. Do not set it without a proxy, because visitors could then avoid the limit.

### Production settings

- `SECRET_KEY` must be unique for each site. Anyone who knows it can sign in as any user. Copy
  `check_settings()` from [app/\_\_init\_\_.py](app/__init__.py) to refuse the example value. Changing the key signs everyone out.
- Set `SESSION_COOKIE_SECURE = True`, `REMEMBER_COOKIE_SECURE = True`, `SESSION_COOKIE_SAMESITE = 'Lax'` and
  `REMEMBER_COOKIE_SAMESITE = 'Lax'`.
- Set `TRUSTED_HOSTS` to your domain names. Links in emails are made from the host name of the request. Requires Flask 3.1.
- Do not set `OAUTHLIB_INSECURE_TRANSPORT` in production, not even to `'0'`.

### Sites with Google, Facebook or Steam sign-in

Copy these, and merge your own changes back in:

- `app/oauth/`. Set `scope` in `google.py` as in the new version. With the old scopes, Google sign-in only works when
  `OAUTHLIB_RELAX_TOKEN_SCOPE` has been set, and otherwise shows an error page.
- From `app/models/user_models.py`: `LinkEmailForm`, `ChangeEmailForm`, `User.has_email_login()`, and all of
  `UserManagerExtended`, except for the parts that you changed.
- From `app/templates/`: `flask_user/link_email.html` and the `confirm_new_email_*` and `email_changed_*` files in
  `flask_user/emails/`.
- From `app/__init__.py`: the `OAuth2Error` handler.
- Optional: `unlink_account()` in `app/views/main_views.py`, and its button in `main/user_profile_page.html`.

This fixes two ways to get into someone else's account. The old `linkemail_view()` stored an email address before it was
confirmed, so that someone could prepare an account with your address and wait for you to confirm it. The old Steam
sign-in accepted responses that were meant for another browser or another site.


## 6. Update the database

The library does not need changes to the database.

**Sites with Google, Facebook or Steam sign-in:** remove the unconfirmed email addresses that the old
`linkemail_view()` stored, after a backup. The users can add their address again. Skip this if
`USER_ENABLE_CONFIRM_EMAIL` is off.

    UPDATE users SET email = NULL
    WHERE email_confirmed_at IS NULL
      AND id IN (SELECT user_id FROM flask_dance_oauth);

The starter app now has a unique constraint on `provider` plus `provider_user_id`, instead of on `provider_user_id`
alone. That only matters if two providers use the same ID, so existing sites can leave it as it is.

Flask-Migrate 4 also detects changed column types. Read the first migration that it generates with care.


## 7. Check

On a copy of the site first, and then in production:

- [ ] The tests of the site pass.
- [ ] Someone who was signed in before the upgrade still is, and existing users can sign in. If not, check the path of the
      database and `SECRET_KEY`.
- [ ] Register with a new address. The email arrives, its link works, and your own columns have been filled in.
- [ ] Forgot password, change password and sign out work.
- [ ] Every provider works, for both a new and an existing user.
- [ ] A wrong password 11 times within a minute shows 'Too many Requests' (error 429).
- [ ] The account pages look right, also with an error in the form.
- [ ] A page that requires a role still refuses other users.


## 8. Go back

Restore the old virtual environment and the old code. The database can stay as it is, since the old version can read
everything that the new version writes. Links in emails that were sent in the meantime stop working.
