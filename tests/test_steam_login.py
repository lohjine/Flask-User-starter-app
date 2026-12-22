from urllib.parse import parse_qs, urlparse

import pytest
from flask import url_for

from app.models.user_models import OAuth


STEAM_ID = '76561198000000000'
CLAIMED_ID = f'https://steamcommunity.com/openid/id/{STEAM_ID}'


class ResponseStub:
    def __init__(self, text='', payload=None):
        self.text = text
        self.payload = payload or {}

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def steam_authorized_query(client):
    """Start a sign-in, and return the query parameters that Steam would respond with."""
    location = client.get(url_for('steam.login')).location
    return_to = parse_qs(urlparse(location).query)['openid.return_to'][0]
    return {
        'state': parse_qs(urlparse(return_to).query)['state'][0],
        'openid.ns': 'http://specs.openid.net/auth/2.0',
        'openid.mode': 'id_res',
        'openid.op_endpoint': 'https://steamcommunity.com/openid/login',
        'openid.claimed_id': CLAIMED_ID,
        'openid.identity': CLAIMED_ID,
        'openid.return_to': return_to,
        'openid.response_nonce': 'nonce',
        'openid.assoc_handle': 'handle',
        'openid.signed': 'signed,op_endpoint,claimed_id,identity,return_to,response_nonce,assoc_handle',
        'openid.sig': 'signature',
    }


def test_steam_login_redirects_to_openid_provider(app, client):
    response = client.get(url_for('steam.login'))

    assert response.status_code == 302
    location = urlparse(response.location)
    params = parse_qs(location.query)

    assert location.scheme == 'https'
    assert location.netloc == 'steamcommunity.com'
    assert location.path == '/openid/login'
    assert params['openid.mode'] == ['checkid_setup']
    assert params['openid.return_to'][0].startswith('http://localhost/login/steam/authorized?state=')
    assert params['openid.identity'] == [
        'http://specs.openid.net/auth/2.0/identifier_select'
    ]


def test_steam_authorized_creates_local_user(app, client, session, monkeypatch):
    def post_stub(url, data, timeout):
        assert url == 'https://steamcommunity.com/openid/login'
        assert data['openid.mode'] == 'check_authentication'
        assert timeout == 5
        return ResponseStub('ns:http://specs.openid.net/auth/2.0\nis_valid:true\n')

    def get_stub(url, params, timeout):
        assert params['steamids'] == STEAM_ID
        assert timeout == 5
        return ResponseStub(
            payload={
                'response': {
                    'players': [
                        {
                            'steamid': STEAM_ID,
                            'personaname': 'Steam Display Name',
                        }
                    ]
                }
            }
        )

    monkeypatch.setitem(app.config, 'STEAM_API_KEY', 'test-steam-key')
    monkeypatch.setattr('app.oauth.steam.requests.post', post_stub)
    monkeypatch.setattr('app.oauth.steam.requests.get', get_stub)

    response = client.get(
        url_for('steam.authorized'),
        query_string=steam_authorized_query(client),
    )

    oauth = OAuth.query.filter_by(provider='steam', provider_user_id=STEAM_ID).one()

    assert response.status_code == 302
    assert response.location == '/'
    assert oauth.user.active is True
    assert oauth.user.email is None
    assert oauth.provider_user_login == 'Steam Display Name'


def test_steam_authorized_rejects_unverified_identity(app, client, session, monkeypatch):
    def post_stub(url, data, timeout):
        return ResponseStub('ns:http://specs.openid.net/auth/2.0\nis_valid:false\n')

    monkeypatch.setattr('app.oauth.steam.requests.post', post_stub)

    response = client.get(
        url_for('steam.authorized'),
        query_string=steam_authorized_query(client),
    )

    assert response.status_code == 302
    assert response.location == '/user/sign-in'
    assert OAuth.query.filter_by(provider='steam', provider_user_id=STEAM_ID).first() is None


@pytest.fixture()
def steam_says_valid(app, monkeypatch):
    monkeypatch.setitem(app.config, 'STEAM_API_KEY', '')
    monkeypatch.setattr('app.oauth.steam.requests.post', lambda *args, **kwargs: ResponseStub('is_valid:true\n'))


def is_signed_in(client):
    return client.get(url_for('main.member_page')).status_code == 200


def test_steam_response_must_belong_to_this_browser(client, app, session, steam_says_valid):
    # An attacker starts a sign-in, and lures a signed in user to the resulting link
    query = steam_authorized_query(app.test_client())
    client.post(url_for('user.login'), data=dict(email='member@example.com', password='Password1'))

    response = client.get(url_for('steam.authorized'), query_string=query)
    assert response.status_code == 302
    assert OAuth.query.filter_by(provider='steam').first() is None


@pytest.mark.parametrize('change', [
    {'openid.return_to': 'https://other-site.example/login'},    # Issued to another site
    {'openid.signed': 'signed,op_endpoint,return_to'},           # Identity is not signed
    {'openid.op_endpoint': 'https://other-provider.example/'},
])
def test_steam_rejects_manipulated_responses(client, session, steam_says_valid, change):
    query = steam_authorized_query(client)
    client.get(url_for('steam.authorized'), query_string={**query, **change})
    assert not is_signed_in(client)


def test_steam_sign_in_again_with_linked_account(client, session, steam_says_valid):
    client.get(url_for('steam.authorized'), query_string=steam_authorized_query(client))
    assert is_signed_in(client)

    response = client.get(url_for('steam.authorized'), query_string=steam_authorized_query(client), follow_redirects=True)
    assert 'already linked to your account' in response.text
