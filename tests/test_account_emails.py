"""Adding an email/password login to an OAuth account, and changing the email address of an account."""

import re

import pytest
from flask import url_for

from app.models.user_models import User
from tests.test_security import sign_in, sign_in_with_oauth_only


@pytest.fixture()
def mailbox(app, monkeypatch):
    """The recipient, subject and first link of every email."""
    mails = []

    def send_email_message(recipient, subject, html, text, *sender):
        link = re.search(r'http://localhost(\S+)', text)
        mails.append((recipient, subject, link and link.group(1)))
    monkeypatch.setattr(app.user_manager.email_adapter, 'send_email_message', send_email_message)
    return mails


@pytest.fixture()
def user(client, session, app):
    """A user that is signed in with an email and a password."""
    from init_db import find_or_create_user
    user = find_or_create_user('Joe', 'Example', 'joe@example.com', 'Password1')
    session.commit()
    sign_in(client, 'joe@example.com')
    return user


def link_email(client, email, password='Password1'):
    return client.post(url_for('user.linkemail'), follow_redirects=True, data=dict(
        email=email, password=password, retype_password=password))


def is_signed_in(client):
    return client.get(url_for('main.user_profile_page')).status_code == 200


def test_link_email(app, client, session, mailbox):
    user = sign_in_with_oauth_only(client, session)
    page = link_email(client, 'new|~1@example.com').text
    assert 'confirmation email has been sent to new|~1@example.com' in page
    assert is_signed_in(client)

    # The address does not belong to this user until it has been confirmed
    assert user.email is None
    sign_in(other := app.test_client(), 'new|~1@example.com')
    assert not is_signed_in(other)

    assert 'has been confirmed' in client.get(mailbox[0][2], follow_redirects=True).text
    assert user.email == 'new|~1@example.com' and user.email_confirmed_at
    sign_in(other, 'new|~1@example.com')
    assert is_signed_in(other)
    assert len(mailbox) == 1


def test_link_email_does_not_reserve_the_address(app, client, session, mailbox):
    user = sign_in_with_oauth_only(client, session)
    link_email(client, 'owner@example.com')
    app.test_client().post(url_for('user.register'), data=dict(
        email='owner@example.com', password='Password2', retype_password='Password2'))
    assert User.query.filter_by(email='owner@example.com').one() != user

    # The older link can not take it over anymore
    assert 'already in use' in client.get(mailbox[0][2], follow_redirects=True).text
    assert user.email is None


def test_link_email_only_works_for_the_account_that_requested_it(app, client, session, mailbox):
    user = sign_in_with_oauth_only(client, session)
    link_email(client, 'victim@example.com')

    # The owner of the address opens the link without being signed in, or while signed in to another account
    victim = app.test_client()
    assert victim.get(mailbox[0][2]).location.startswith('/user/sign-in')
    sign_in(victim)
    assert 'belongs to another account' in victim.get(mailbox[0][2], follow_redirects=True).text
    assert user.email is None


def test_link_email_does_not_reveal_registered_addresses(client, session, mailbox):
    user = sign_in_with_oauth_only(client, session)
    page = link_email(client, 'member@example.com').text
    assert 'confirmation email has been sent to member@example.com' in page
    assert mailbox[0][0] == 'member@example.com' and 'confirm' not in mailbox[0][2]
    assert user.email is None


def test_link_email_without_confirmation(app, client, session, mailbox, monkeypatch):
    monkeypatch.setattr(app.user_manager, 'USER_ENABLE_CONFIRM_EMAIL', False)
    user = sign_in_with_oauth_only(client, session)
    assert 'already in use' in link_email(client, 'member@example.com').text
    link_email(client, 'new@example.com')
    assert user.email == 'new@example.com'
    sign_in(other := app.test_client(), 'new@example.com')
    assert is_signed_in(other)


def test_change_email(app, client, session, user, mailbox):
    assert 'Incorrect Password' in link_email(client, 'new@example.com', 'wrong').text
    link_email(client, 'new@example.com')
    link_email(client, 'other@example.com')
    assert user.email == 'joe@example.com'

    client.get(mailbox[0][2])
    assert user.email == 'new@example.com'
    # The previous address is told about it, and other links stop working
    assert mailbox[2][0] == 'joe@example.com' and 'has been changed' in mailbox[2][1]
    client.get(mailbox[1][2])
    assert user.email == 'new@example.com'


def test_password_reset_cancels_an_email_change(app, client, session, user, mailbox):
    link_email(client, 'attacker@example.com')
    user.password = app.user_manager.hash_password('Password2')
    session.commit()
    sign_in(client, 'joe@example.com', 'Password2')
    client.get(mailbox[0][2])
    assert user.email == 'joe@example.com'
