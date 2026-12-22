# Changelog

## December 2026

For Flask-User v1.1.0.

### Upgrade notes

See [UPGRADING.md](UPGRADING.md) for step by step instructions. In short:

- Update the sibling `Flask-User` library as well, and install the requirements again.
  Python 3.11 or higher is required.
- With `DEBUG = False`, the app no longer starts with the example `SECRET_KEY`.
- Copy the new lines from `app/local_settings_example.py` to your `local_settings.py`:
  `SESSION_COOKIE_SECURE`, `REMEMBER_COOKIE_SECURE`, and the `if DEBUG:` line for
  `OAUTHLIB_INSECURE_TRANSPORT`.
- Set `PROXY_COUNT` if you do not start the app through `flask_app.py`.
- If you have your own `layout.html`: remove `|safe` from the flash messages. Use
  `flash(Markup(...))` for your own messages that contain HTML.
- The `OAuth` table is now unique on `provider` plus `provider_user_id`, instead of on
  `provider_user_id` alone. Existing databases keep working. Create a migration to update them.
- Clear the unconfirmed email addresses of OAuth accounts. See 'Update the database' in UPGRADING.md.
- Confirmation and reset links that were sent before the update stop working.

### Security

- Steam: a sign-in response is now bound to the browser that started it, and must be issued to
  this site. Before, one click on a link could attach someone else's Steam account to a signed
  in user, and responses issued to other sites were accepted.
- Sign-in, registration, password and email forms are rate limited: 10 per minute and 100 per
  hour for each visitor. `RATELIMIT_*` settings were ignored before.
- Linking an email to an OAuth account no longer reserves that address before it is confirmed.
  Before, someone could prepare an account with your address, wait until you confirmed it, and
  keep access to it. The confirmation link now only works while signed in to the same account.
- Signing up with a provider respects `USER_ENABLE_REGISTER` and `USER_REQUIRE_INVITATION`.
- Flash messages are escaped, which fixes cross-site scripting through the address of a page.
- A link that confirms an email address no longer confirms an address that was entered later.
- `OAUTHLIB_INSECURE_TRANSPORT = '0'` now disables insecure transport. OAuthLib treats any
  value, also `'0'`, as enabled.
- Added `SameSite` cookies and basic security headers.
- Updated Flask, Werkzeug and pytest to versions without known vulnerabilities.
- See `CHANGES.rst` of Flask-User for the security fixes in the library.

### Added

- GitHub sign-in.
- Users can change their email address, with a confirmation email to the new address and a
  notification to the old one.
- Users can unlink a provider on the profile page, unless it is their only way to sign in.

### Fixed

- Admins that signed in with a provider can open pages with `@roles_required`.
- Signing up and signing in with a provider sends the `user_registered` and `user_logged_in` signals.
- The name of a linked account is updated when signing in.
- Cancelling a Google or Facebook sign-in, and opening the link email page without being signed
  in, no longer cause an error (HTTP 500).
- Signing in with a provider that is already linked to your account no longer says that it belongs
  to another account.
- Error emails use the same mail settings as other emails, so they also work with SSL (port 465).
- The error log is written to `logs/` of the app, regardless of the working directory.
- `init_db.py` asks for confirmation before it deletes an existing database.
- The profile form shows what is wrong, instead of a general error.

### Changed

- New responsive navigation bar and footer with Bootstrap 5.3.9. The footer text is configured with
  `USER_APP_VERSION`, `USER_CORPORATION_NAME` and `USER_COPYRIGHT_YEAR`.
- Provider buttons are links, so that they work with a keyboard and a screen reader. They only
  appear for providers that are configured.
- Password managers recognize the fields of the account forms (`autocomplete`).
- Added pages for 'not found', 'too many attempts' and 'form has expired'.
- `UserManagerExtended.user_is_confirmed()` replaces the separate `login_required` in
  `app/views/decorators.py`. Use the decorators of Flask-User.
- The providers share their code in `app/oauth/utils.py`.
- Removed `fabfile.py`, which only worked with Python 2.
- Removed the bcrypt workaround from `core.py`. It is not needed with passlib 1.9.
- Updated all requirements.

### Earlier changes

- Fixed registration silently failing when no reCAPTCHA keys are configured: the hidden
  captcha field was still required, so the form re-rendered without any visible error. The
  field is now dropped without keys, and all form errors are listed above the form.
- Added Steam OpenID sign-in and account linking alongside Google and Facebook OAuth.
- Updated the starter app for the modern Flask 3 / Flask-SQLAlchemy 3 dependency path.
- Switched development installs to the sibling `../Flask-User` source in editable mode.
- Refreshed starter-app account templates for Bootstrap 5 and added page-render coverage.
- Documented stronger production secret-key, OAuth, rate-limit, and optional-integration expectations.
