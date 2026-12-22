"""Regression tests for security fixes and production settings."""

import logging
import os
import re

import pytest
from flask import url_for

from app import MailErrorHandler, check_settings, create_app, mail
from app.models.user_models import OAuth, User
from core import limiter


def sign_in(client, email='member@example.com', password='Password1'):
    return client.post(url_for('user.login'), data=dict(email=email, password=password))


def sign_in_with_oauth_only(client, session):
    user = User(active=True, oauth={'google': OAuth(
        provider='google', provider_user_id='id', provider_user_login='<b>login</b>', token={})})
    session.add(user)
    session.commit()
    with client.session_transaction() as client_session:
        client_session['_user_id'] = user.get_id()
    return user


@pytest.fixture()
def rate_limits(monkeypatch):
    monkeypatch.setattr(limiter, 'enabled', True)
    limiter.reset()
    yield
    limiter.reset()


def test_account_forms_are_rate_limited(client, rate_limits):
    codes = [sign_in(client, password='wrong').status_code for _ in range(11)]
    assert codes == [200] * 10 + [429]
    assert 'Too many attempts' in sign_in(client).text

    # Viewing pages is not limited, and neither are other visitors
    assert client.get(url_for('user.login')).status_code == 200
    other_visitor = client.post(url_for('user.login'), data={}, environ_base={'REMOTE_ADDR': '10.0.0.2'})
    assert other_visitor.status_code == 200


def test_visitor_address_behind_proxy():
    from flask import request
    app = create_app(dict(TESTING=True, PROXY_COUNT=1))
    app.add_url_rule('/ip', 'ip', lambda: request.remote_addr)
    # The last address is added by our own proxy. Visitors can add anything before it.
    response = app.test_client().get('/ip', headers={'X-Forwarded-For': '1.1.1.1, 2.2.2.2'})
    assert response.text == '2.2.2.2'


def test_example_secret_key_is_refused_in_production(app, monkeypatch):
    monkeypatch.setitem(app.config, 'SECRET_KEY', 'This is an UNSECURE Secret. CHANGE THIS for production environments.')
    check_settings(app)    # Fine while testing or debugging
    monkeypatch.setitem(app.config, 'TESTING', False)
    monkeypatch.setitem(app.config, 'DEBUG', False)
    with pytest.raises(RuntimeError, match='SECRET_KEY'):
        check_settings(app)


def test_insecure_oauth_transport_can_be_disabled_with_zero(app, monkeypatch):
    from oauthlib.oauth2.rfc6749.utils import is_secure_transport
    monkeypatch.setenv('OAUTHLIB_INSECURE_TRANSPORT', '0')
    check_settings(app)
    assert 'OAUTHLIB_INSECURE_TRANSPORT' not in os.environ
    assert not is_secure_transport('http://example.com')


def test_errors_are_mailed_with_the_mail_settings(app, monkeypatch):
    monkeypatch.setitem(app.config, 'ADMINS', ['admin@example.com'])
    logger = logging.Logger('test')
    logger.addHandler(MailErrorHandler(app))
    with mail.record_messages() as outbox:
        logger.warning('Ignored')
        try:
            1 / 0
        except ZeroDivisionError:
            logger.exception('Failed')
    assert len(outbox) == 1
    assert outbox[0].recipients == ['admin@example.com']
    assert 'ZeroDivisionError' in outbox[0].body


def test_starts_from_any_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    create_app(dict(TESTING=True))
    assert not list(tmp_path.iterdir())


def test_security_headers(client):
    headers = client.get('/').headers
    assert headers['X-Frame-Options'] == 'SAMEORIGIN'
    assert headers['X-Content-Type-Options'] == 'nosniff'


def test_expired_form_shows_a_helpful_page(app, client, monkeypatch):
    monkeypatch.setitem(app.config, 'WTF_CSRF_ENABLED', True)
    response = sign_in(client)
    assert response.status_code == 400
    assert 'This form has expired' in response.text


def test_page_not_found(client):
    response = client.get('/nothing-here')
    assert response.status_code == 404
    assert 'Page not found' in response.text


def test_link_email_requires_sign_in(client):
    response = client.get(url_for('user.linkemail'))
    assert response.status_code == 302
    assert response.location.startswith('/user/sign-in')


def test_link_email_confirms_only_the_address_that_received_the_link(app, client, session, monkeypatch):
    user = sign_in_with_oauth_only(client, session)
    links = []
    monkeypatch.setattr(app.user_manager.email_adapter, 'send_email_message',
                        lambda to, subject, html, text, *sender: links.append(re.search(r'http://localhost(\S+)', text).group(1)))

    for email in ('attacker@example.com', 'victim@example.com'):
        client.post(url_for('user.linkemail'), data=dict(
            email=email, password='Password1', retype_password='Password1'))
    assert user.email == 'victim@example.com'

    client.get(links[0])
    assert user.email_confirmed_at is None
    client.get(links[1])
    assert user.email_confirmed_at


def test_provider_names_and_messages_are_escaped(app, client, session):
    sign_in_with_oauth_only(client, session)
    assert '<b>login</b>' not in client.get(url_for('main.user_profile_page')).text


def test_same_id_at_different_providers(session):
    for provider in ('google', 'facebook'):
        session.add(User(active=True, oauth={provider: OAuth(
            provider=provider, provider_user_id='same', provider_user_login='x', token={})}))
    session.commit()


def test_profile_shows_errors(client):
    sign_in(client)
    response = client.post(url_for('main.user_profile_page'), data=dict(first_name='x' * 51))
    assert 'invalid-feedback' in response.text


@pytest.mark.parametrize('query,message', [
    ('error=access_denied', 'was cancelled'),
    ('error=other&error_description=<img src=x>', '&lt;img src=x&gt;'),
])
def test_oauth_provider_errors(session, query, message):
    app = create_app(dict(TESTING=True, WTF_CSRF_ENABLED=False, SQLALCHEMY_DATABASE_URI='sqlite://',
                          GOOGLE_OAUTH_CLIENT_ID='id', GOOGLE_OAUTH_CLIENT_SECRET='secret'))
    response = app.test_client().get('/login/google/authorized?' + query, follow_redirects=True)
    assert response.status_code == 200
    assert message in response.text
    assert 'oauth-btn-google' in response.text


@pytest.mark.parametrize('path', ['/user/edit_user_profile', '/user/change-password'])
def test_flask_user_pages_use_the_app_layout(client, path):
    sign_in(client)
    assert 'css/app.css' in client.get(path).text
