import json

import requests
from flask import current_app, flash, redirect, session, url_for
from flask_dance.consumer import oauth_authorized, oauth_error
from flask_dance.consumer.storage.sqla import SQLAlchemyStorage
from flask_user import current_user, signals

from app import db
from app.models.user_models import OAuth, User

OAUTH_PROVIDER_LABELS = {
    'google': 'Google',
    'facebook': 'Facebook',
    'github': 'GitHub',
    'steam': 'Steam',
}


def make_token_storage():
    """Store the tokens of Flask-Dance in the OAuth table."""
    return SQLAlchemyStorage(OAuth, db.session, user=current_user)


def connect_provider(blueprint, profile_url, login_fields):
    """Create, link, or sign in a local user after an OAuth provider redirects back to this site.

    ``login_fields`` are the profile fields to show as the name of the account. The first one with a value is used.
    """
    provider_label = OAUTH_PROVIDER_LABELS[blueprint.name]

    @oauth_authorized.connect_via(blueprint)
    def authorized(blueprint, token):
        profile = None
        if token:
            try:
                response = blueprint.session.get(profile_url, timeout=10)
                profile = response.json() if response.ok else None
            except requests.RequestException:
                current_app.logger.exception('Could not load the %s profile', provider_label)
        if not profile or not profile.get('id'):
            return handle_oauth_error(provider_label, 'no profile received')

        return handle_oauth_authorized(blueprint.name, token, {
            'id': profile['id'],
            'login': next(profile[field] for field in login_fields if profile.get(field)),
            'provider_label': provider_label,
            'data': profile,
        })

    @oauth_error.connect_via(blueprint)
    def error(blueprint, error, error_description=None, error_uri=None):
        return handle_oauth_error(provider_label, error, error_description)


def pop_safe_next_url(default='/'):
    next_url = session.pop('next_url', default)
    return current_app.user_manager.make_safe_url(next_url)


def handle_oauth_error(provider_label, error, error_description=None):
    """Return to the sign-in page after the provider reported an error."""
    if error == 'access_denied':
        flash(f'Signing in with {provider_label} was cancelled.', 'error')
    else:
        flash(f'Signing in with {provider_label} failed: {error_description or error}', 'error')
    return redirect(url_for('user.login'))


def handle_oauth_authorized(provider_name, token, profile):
    """Create, link, or sign in a local user after provider authorization."""
    provider_user_id = str(profile['id'])
    provider_label = profile['provider_label']

    oauth = OAuth.query.filter_by(
        provider=provider_name,
        provider_user_id=provider_user_id,
    ).one_or_none()
    is_new = not oauth
    if is_new:
        oauth = OAuth(provider=provider_name, provider_user_id=provider_user_id)

    # Keep the name and the token of the provider up to date
    oauth.provider_user_login = str(profile['login'])
    oauth.provider_data = json.dumps(profile['data'])
    oauth.token = token

    if current_user.is_anonymous:
        return _sign_in(oauth, is_new)
    return _link(oauth, is_new, provider_label)


def _sign_in(oauth, is_new):
    user_manager = current_app.user_manager
    if is_new:
        # Signing in with a provider for the first time is a registration
        if not user_manager.USER_ENABLE_REGISTER or user_manager.USER_REQUIRE_INVITATION:
            flash('Registration is closed. Sign in to link this account to your existing account.', 'error')
            return redirect(url_for('user.login'))
        oauth.user = User(active=True)
        user_manager.customize_new_user(oauth.user, None)
        db.session.add_all([oauth.user, oauth])
    db.session.commit()

    if is_new:
        signals.user_registered.send(current_app._get_current_object(), user=oauth.user, user_invitation=None)

    # This also rejects users that have been disabled
    return user_manager._do_login_user(oauth.user, pop_safe_next_url())


def _link(oauth, is_new, provider_label):
    user = current_user._get_current_object()
    if not is_new and oauth.user == user:
        flash(f'This {provider_label} account is already linked to your account.', 'success')
    elif not is_new:
        flash(
            f'The {provider_label} account ({oauth.provider_user_login}) has '
            'already been used to link to another account here. '
            'If you would like to access that account, sign out of this '
            f'account and log in using {provider_label}.',
            'error',
        )
    elif oauth.provider in user.oauth:
        flash(f'Your account is already linked to another {provider_label} account. Unlink that one first.', 'error')
    elif not current_app.user_manager.user_is_confirmed(user):
        # Otherwise somebody could keep access to an account that they registered with another person's email
        flash('Confirm your email address before you link another account.', 'error')
    else:
        oauth.user = user
        db.session.add(oauth)
        flash(f'Successfully linked {provider_label} account.', 'success')
    db.session.commit()
    return redirect(url_for('main.user_profile_page'))
