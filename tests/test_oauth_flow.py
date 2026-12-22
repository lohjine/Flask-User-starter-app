"""Signing in with OAuth providers, from the button to the profile page. Only the provider itself is faked."""

import json
from urllib.parse import parse_qs, urlparse

import pytest
import requests
from flask_user import user_logged_in, user_registered

from app import create_app, db
from app.models.user_models import OAuth, User

PROFILES = {
    'google': {'id': '1', 'email': 'joe@gmail.com'},
    'facebook': {'id': '2', 'name': 'Joe'},
    'github': {'id': 3, 'login': 'joe-dev', 'name': None},
}


@pytest.fixture()
def oauth_app(app, monkeypatch):
    settings = {f'{name.upper()}_OAUTH_CLIENT_{key}': 'x' for name in PROFILES for key in ('ID', 'SECRET')}
    the_app, app = app, create_app(dict(TESTING=True, WTF_CSRF_ENABLED=False, SQLALCHEMY_DATABASE_URI='sqlite://', **settings))
    app.test_client_class = the_app.test_client_class
    app.profiles = {name: dict(profile) for name, profile in PROFILES.items()}
    monkeypatch.setenv('OAUTHLIB_INSECURE_TRANSPORT', '1')
    monkeypatch.delenv('OAUTHLIB_RELAX_TOKEN_SCOPE', raising=False)

    def send(self, request, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response.request = request
        if request.method == 'POST':
            body = {'access_token': 'token', 'token_type': 'bearer'}
            if 'google' in request.url:    # Google does not repeat the scopes in the way they were requested
                body['scope'] = 'openid https://www.googleapis.com/auth/userinfo.email ' \
                                'https://www.googleapis.com/auth/userinfo.profile'
        else:
            assert request.headers['Authorization'] == 'Bearer token'
            body = next(profile for name, profile in app.profiles.items() if name in request.url)
        response._content = json.dumps(body).encode()
        response.headers['Content-Type'] = 'application/json'
        return response
    monkeypatch.setattr(requests.Session, 'send', send)

    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


def sign_in(client, provider):
    location = client.get(f'/login/{provider}').location
    state = parse_qs(urlparse(location).query)['state'][0]
    return client.get(f'/login/{provider}/authorized?code=x&state={state}')


def profile_page(client):
    return client.get('/main/profile')


@pytest.mark.parametrize('provider,login', [('google', 'joe@gmail.com'), ('facebook', 'Joe'), ('github', 'joe-dev')])
def test_sign_up_and_sign_in(oauth_app, provider, login):
    events = []
    on_register = lambda sender, user, **extra: events.append('registered')
    on_sign_in = lambda sender, user, **extra: events.append('signed in')
    client = oauth_app.test_client()
    with user_registered.connected_to(on_register, oauth_app), user_logged_in.connected_to(on_sign_in, oauth_app):
        assert client.get('/main/profile').status_code == 302
        assert sign_in(client, provider).location == '/main/profile'    # The page that was requested
        assert login in profile_page(client).text
        sign_in(oauth_app.test_client(), provider)
    assert events == ['registered', 'signed in', 'signed in']
    assert User.query.count() == 1


def test_name_is_updated_when_signing_in(oauth_app):
    sign_in(oauth_app.test_client(), 'github')
    oauth_app.profiles['github']['login'] = 'renamed'
    sign_in(oauth_app.test_client(), 'github')
    assert OAuth.query.one().provider_user_login == 'renamed'


@pytest.mark.parametrize('setting,value', [('USER_ENABLE_REGISTER', False), ('USER_REQUIRE_INVITATION', True)])
def test_sign_up_respects_the_registration_settings(oauth_app, setting, value):
    sign_in(oauth_app.test_client(), 'google')
    setattr(oauth_app.user_manager, setting, value)
    client = oauth_app.test_client()
    assert sign_in(client, 'github').location == '/user/sign-in'
    assert 'Registration is closed' in client.get('/user/sign-in').text
    assert User.query.count() == 1

    # Existing users can still sign in
    sign_in(client, 'google')
    assert profile_page(client).status_code == 200


def test_link_and_unlink(oauth_app):
    client = oauth_app.test_client()
    sign_in(client, 'google')
    sign_in(client, 'github')
    assert User.query.count() == 1 and OAuth.query.count() == 2

    client.post('/main/unlink/google')
    assert [oauth.provider for oauth in OAuth.query] == ['github']
    client.post('/main/unlink/github')
    assert 'your only way to sign in' in profile_page(client).text
    assert OAuth.query.count() == 1

    assert client.post('/main/unlink/google').status_code == 404
    assert client.get('/main/unlink/github').status_code == 405
    assert oauth_app.test_client().post('/main/unlink/github').location.startswith('/user/sign-in')


def test_one_account_per_provider(oauth_app):
    client = oauth_app.test_client()
    sign_in(client, 'google')
    oauth_app.profiles['google'] = {'id': '9', 'email': 'other@gmail.com'}
    sign_in(client, 'google')
    page = profile_page(client).text
    assert 'already linked to another Google account' in page and 'joe@gmail.com' in page
    assert OAuth.query.count() == 1


def test_unconfirmed_users_can_not_link(oauth_app):
    manager = oauth_app.user_manager
    manager.USER_ALLOW_LOGIN_WITHOUT_CONFIRMED_EMAIL = True
    db.session.add(User(active=True, email='victim@example.com', password=manager.hash_password('Password1')))
    db.session.commit()
    client = oauth_app.test_client()
    client.post('/user/sign-in', data=dict(email='victim@example.com', password='Password1'))
    sign_in(client, 'google')
    assert OAuth.query.count() == 0


def test_incomplete_responses(oauth_app):
    client = oauth_app.test_client()
    oauth_app.profiles['google'] = {'error': 'unavailable'}
    assert sign_in(client, 'google').location == '/user/sign-in'
    assert 'no profile received' in client.get('/user/sign-in').text

    # The provider returns to this site without a code
    client.get('/login/google')
    with client.session_transaction() as session:
        state = session['google_oauth_state']
    assert client.get(f'/login/google/authorized?state={state}').location == '/user/sign-in'
    assert User.query.count() == 0


def test_admins_can_sign_in_with_oauth(oauth_app):
    from app.models.user_models import Role
    client = oauth_app.test_client()
    sign_in(client, 'google')
    assert client.get('/admin').status_code == 302
    User.query.one().roles.append(Role(name='admin'))
    db.session.commit()
    assert client.get('/admin').status_code == 200
