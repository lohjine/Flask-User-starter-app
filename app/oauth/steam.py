"""Steam OpenID sign-in support.

Steam sign-in uses OpenID 2.0 rather than OAuth. This module adapts the
verified Steam identity into the starter app's shared OAuth account-linking
model so Steam users can sign in and later link an email/password login.
"""

import re
import secrets
from urllib.parse import urlencode

import requests
from flask import Blueprint, current_app, flash, redirect, request, session, url_for

from app.oauth.utils import handle_oauth_authorized


OPENID_ENDPOINT = 'https://steamcommunity.com/openid/login'
STEAM_ID_RE = re.compile(r'^https?://steamcommunity\.com/openid/id/(\d{17})/?$')

# Steam must have signed at least these fields (OpenID 2.0, section 10.1)
SIGNED_FIELDS = {'op_endpoint', 'return_to', 'response_nonce', 'assoc_handle', 'claimed_id', 'identity'}

blueprint = Blueprint('steam', __name__)


@blueprint.route('/steam')
def login():
    """Redirect the user to Steam's OpenID provider."""
    # Bind Steam's response to this browser with an unguessable return URL. Otherwise a response could
    # be taken from another site, or be used to link someone else's Steam account to this user.
    return_to = url_for('steam.authorized', state=secrets.token_urlsafe(16), _external=True)
    session['steam_return_to'] = return_to
    realm = request.host_url.rstrip('/')
    params = {
        'openid.ns': 'http://specs.openid.net/auth/2.0',
        'openid.mode': 'checkid_setup',
        'openid.return_to': return_to,
        'openid.realm': realm,
        'openid.identity': 'http://specs.openid.net/auth/2.0/identifier_select',
        'openid.claimed_id': 'http://specs.openid.net/auth/2.0/identifier_select',
    }
    return redirect(f'{OPENID_ENDPOINT}?{urlencode(params)}')


@blueprint.route('/steam/authorized')
def authorized():
    """Verify Steam's OpenID assertion and sign in or link the local account."""
    return_to = session.pop('steam_return_to', None)
    if request.args.get('openid.mode') != 'id_res':
        flash('Failed to log in with Steam.', category='error')
        return redirect(url_for('user.login'))

    if not return_to or request.args.get('openid.return_to') != return_to:
        flash('Your Steam sign-in has expired. Please try again.', category='error')
        return redirect(url_for('user.login'))

    claimed_id = request.args.get('openid.claimed_id', '')
    match = STEAM_ID_RE.match(claimed_id)
    if not match:
        flash('Steam returned an invalid identity.', category='error')
        return redirect(url_for('user.login'))

    steam_id = match.group(1)
    if not _verify_openid_response(request.args):
        flash('Steam could not verify your sign-in.', category='error')
        return redirect(url_for('user.login'))

    profile = _load_profile(steam_id)
    return handle_oauth_authorized(
        'steam',
        {'steam_id': steam_id},
        {
            'id': steam_id,
            'login': profile.get('personaname') or steam_id,
            'provider_label': 'Steam',
            'data': profile,
        },
    )


def _verify_openid_response(args):
    if args.get('openid.op_endpoint') != OPENID_ENDPOINT \
            or not SIGNED_FIELDS.issubset(args.get('openid.signed', '').split(',')):
        return False

    verify_params = args.to_dict(flat=True)
    verify_params['openid.mode'] = 'check_authentication'
    try:
        response = requests.post(OPENID_ENDPOINT, data=verify_params, timeout=5)
        response.raise_for_status()
    except requests.RequestException:
        return False
    return 'is_valid:true' in response.text.splitlines()


def _load_profile(steam_id):
    profile = {'steamid': steam_id}
    api_key = current_app.config.get('STEAM_API_KEY')
    if not api_key:
        return profile

    try:
        response = requests.get(
            'https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v0002/',
            params={'key': api_key, 'steamids': steam_id},
            timeout=5,
        )
        response.raise_for_status()
        players = response.json().get('response', {}).get('players', [])
    except requests.RequestException:
        return profile
    if players:
        profile.update(players[0])
    return profile
