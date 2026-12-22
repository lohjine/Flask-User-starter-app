# This file contains pytest 'fixtures'.
# If a test functions specifies the name of a fixture function as a parameter,
# the fixture function is called and its result is passed to the test function.
#
# Copyright 2014 SolidBuilds.com. All rights reserved
#
# Authors: Ling Thio <ling.thio@gmail.com>

from pathlib import Path

import pytest

workspace_root = Path(__file__).resolve().parents[2]
library_root = workspace_root / 'Flask-User'

import flask_user

flask_user_path = Path(flask_user.__file__).resolve()
if library_root.resolve() not in flask_user_path.parents:
    raise RuntimeError(
        'Tests must run against the sibling Flask-User source. '
        f'Expected {library_root}, got {flask_user_path}. '
        'Run "python -m pip install -r requirements.txt" from Flask-User-starter-app/.'
    )

from flask import g
from flask.testing import FlaskClient

from app import create_app, db as the_db
from core import limiter

# Initialize the Flask-App with test-specific settings
the_app = create_app(dict(
    TESTING=True,  # Propagate exceptions
    LOGIN_DISABLED=False,  # Enable @register_required
    MAIL_SUPPRESS_SEND=True,  # Disable Flask-Mail send
    SERVER_NAME='localhost',  # Enable url_for() without request context
    SQLALCHEMY_DATABASE_URI='sqlite:///:memory:',  # In-memory SQLite DB
    WTF_CSRF_ENABLED=False,  # Disable CSRF form validation
))

limiter.enabled = False  # Tests submit forms more often than visitors do


class IsolatedClient(FlaskClient):
    """Loads the user from the session on every request, like a real app does.

    Flask-Login remembers the user in the app context, which these tests share between requests.
    """
    def open(self, *args, **kwargs):
        g.pop('_login_user', None)
        return super().open(*args, **kwargs)


the_app.test_client_class = IsolatedClient

# Setup an application context (since the tests run outside of the webserver context)
the_app.app_context().push()

@pytest.fixture(scope='session')
def app():
    """ Makes the 'app' parameter available to test functions. """
    return the_app


@pytest.fixture(scope='session')
def db():
    """ Makes the 'db' parameter available to test functions. """
    from init_db import init_db

    init_db()
    return the_db


@pytest.fixture(scope='function')
def session(db):
    """Creates a new database session for a test."""
    from sqlalchemy.orm import scoped_session, sessionmaker

    connection = db.engine.connect()
    transaction = connection.begin()

    original_session = db.session
    session = scoped_session(sessionmaker(bind=connection))
    db.session = session

    try:
        yield session
    finally:
        session.remove()
        transaction.rollback()
        connection.close()
        db.session = original_session


@pytest.fixture(scope='function')
def client(app, db):
    return app.test_client()

