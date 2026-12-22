# Copyright 2014 SolidBuilds.com. All rights reserved
#
# Authors: Ling Thio <ling.thio@gmail.com>

from datetime import UTC, datetime

from flask import abort, current_app, flash, redirect, render_template, request, session, url_for
from flask_dance.consumer.storage.sqla import OAuthConsumerMixin
from flask_login import login_user
from flask_user import current_user, signals, UserManager, UserMixin
from flask_user.forms import EMAIL_IN_USE_MESSAGE, RegisterForm, password_validator
from flask_user.translation_utils import gettext, lazy_gettext as _    # map _() to lazy_gettext()
from flask_wtf import FlaskForm
from flask_wtf.recaptcha import Recaptcha, RecaptchaField
from sqlalchemy.orm import attribute_keyed_dict
from wtforms import PasswordField, StringField, SubmitField, validators, ValidationError

from app import db


# Define the User data model. Make sure to add the flask_user.UserMixin !!
class User(db.Model, UserMixin):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)

    # User authentication information (required for Flask-User)
    email = db.Column(db.Unicode(255), nullable=True, unique=True)
    email_confirmed_at = db.Column(db.DateTime())
    password = db.Column(db.String(255), nullable=False, server_default='')
    
    # reset_password_token = db.Column(db.String(100), nullable=False, server_default='')

    # User information
    active = db.Column('is_active', db.Boolean(), nullable=False, server_default='0')
    first_name = db.Column(db.Unicode(50), nullable=True) 
    last_name = db.Column(db.Unicode(50), nullable=True)

    # Relationships
    roles = db.relationship('Role', secondary='users_roles',
                            backref=db.backref('users', lazy='dynamic'))

    def has_email_login(self):
        """Returns True if this user can sign in with an email address and a password."""
        return bool(self.email and self.password) \
            and current_app.user_manager.db_manager.user_has_confirmed_email(self)


class OAuth(OAuthConsumerMixin, db.Model):
    # IDs are only unique within one provider
    __table_args__ = (db.UniqueConstraint('provider', 'provider_user_id'),)

    provider_user_id = db.Column(db.String(256), nullable=False)
    provider_user_login = db.Column(db.String(255), nullable=False)
    provider_data = db.Column(db.String(), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey(User.id, ondelete='CASCADE'), nullable=False)
    user = db.relationship(User,
        # This `backref` thing sets up an `oauth` property on the User model,
        # which is a dictionary of OAuth models associated with that user,
        # where the dictionary key is the OAuth provider name.
        backref=db.backref(
            "oauth",
            collection_class=attribute_keyed_dict("provider"),
            cascade="all, delete-orphan",
        ),)

# Define the Role data model
class Role(db.Model):
    __tablename__ = 'roles'
    id = db.Column(db.Integer(), primary_key=True)
    name = db.Column(db.String(50), nullable=False, server_default=u'', unique=True)  # for @roles_accepted()
    label = db.Column(db.Unicode(255), server_default=u'')  # for display purposes


# Define the UserRoles association model
class UsersRoles(db.Model):
    __tablename__ = 'users_roles'
    id = db.Column(db.Integer(), primary_key=True)
    user_id = db.Column(db.Integer(), db.ForeignKey('users.id', ondelete='CASCADE'))
    role_id = db.Column(db.Integer(), db.ForeignKey('roles.id', ondelete='CASCADE'))


# # Define the User registration form
# # It augments the Flask-User RegisterForm with additional fields
# class MyRegisterForm(RegisterForm):
#     first_name = StringField('First name', validators=[
#         validators.DataRequired('First name is required')])
#     last_name = StringField('Last name', validators=[
#         validators.DataRequired('Last name is required')])




class UserManagerExtended(UserManager):

    def customize(self, app):
        # Configure customized forms

        self.USER_LINKEMAIL_TEMPLATE = 'flask_user/link_email.html'
        self.USER_AFTER_LINKEMAIL_ENDPOINT = 'main.user_profile_page'
        self.USER_LINKEMAIL_URL = '/user/link_email'
        self.USER_CONFIRM_NEW_EMAIL_URL = '/user/confirm-new-email/<token>'
        self.LinkEmailFormClass = LinkEmailForm
        self.ChangeEmailFormClass = ChangeEmailForm
        self.RegisterFormClass = RegisterFormExtended

        def linkemail_stub():
            if not self.USER_ENABLE_EMAIL: abort(404)
            return self.linkemail_view()

        def confirm_new_email_stub(token):
            if not self.USER_ENABLE_EMAIL: abort(404)
            return self.confirm_new_email_view(token)

        app.add_url_rule(self.USER_LINKEMAIL_URL, 'user.linkemail', linkemail_stub,
                         methods=['GET', 'POST'])
        app.add_url_rule(self.USER_CONFIRM_NEW_EMAIL_URL, 'user.confirm_new_email', confirm_new_email_stub)

    def user_is_confirmed(self, user):
        """Users that signed in with OAuth do not need a confirmed email address."""
        return bool(user.oauth) or super().user_is_confirmed(user)

    def password_validator(self, form, field):
        """Ensure that passwords have at least 8 characters that is not all lowercase/uppercase/number
        unless password length is 15 then no other restrictions.

        Override the default password validator which is at least 6 characters with one lowercase letter, one uppercase letter and one number.
        """
        password = field.data

        # Count the kinds of characters: lowercase, uppercase and numbers
        kinds = (any(ch.islower() for ch in password)
                 + any(ch.isupper() for ch in password)
                 + any(ch.isdigit() for ch in password))

        if not (len(password) >= 15 or len(password) >= 8 and kinds >= 2):
            raise ValidationError(
                _('Password must have at least 8 characters, not just all lowercase letters'))

    def linkemail_view(self):
        """ Add an email/password login to an OAuth account, or change the email address of an account."""

        if not current_user.is_authenticated:
            return self.unauthenticated_view()

        # Initialize form
        user = current_user._get_current_object()
        is_change = user.has_email_login() or not user.oauth
        form = self.ChangeEmailFormClass(request.form) if is_change else self.LinkEmailFormClass(request.form)

        # Process valid POST
        if request.method == 'POST' and form.validate():
            email = form.email.data
            other_user = self.db_manager.get_user_and_user_email_by_email(email)[0]
            if other_user == user:
                other_user = None

            if other_user and not self.USER_ENABLE_CONFIRM_EMAIL:
                form.email.errors = [EMAIL_IN_USE_MESSAGE]
            else:
                if not is_change:
                    # This password can not be used until the email address has been confirmed
                    user.password = self.hash_password(form.password.data)
                    if not user.email_confirmed_at:
                        user.email = None

                # Nothing has been saved yet if sending an email fails
                if not self.USER_ENABLE_CONFIRM_EMAIL:
                    user.email = email
                    flash(gettext('Your email address has been saved.'), 'success')
                elif other_user:
                    # Do not reveal that this email is registered. Tell its owner instead.
                    self.email_manager.send_already_registered_email(other_user, other_user)
                    self._flash_confirm_new_email_sent(email)
                else:
                    self._send_confirm_new_email(user, email)
                    self._flash_confirm_new_email_sent(email)
                self.db_manager.commit()

                # password change invalidates token (see UserMixin.py), so just login user again
                if not is_change:
                    login_user(user)

                return redirect(self._endpoint_url(self.USER_AFTER_LINKEMAIL_ENDPOINT))  # redirect to profile page

        # Render form
        self.prepare_domain_translations()
        return render_template(self.USER_LINKEMAIL_TEMPLATE, form=form, is_change=is_change)

    def confirm_new_email_view(self, token):
        """ Store the new email address of a user, after they opened the link that was sent to it."""

        # Whoever receives the link must also be signed in to this account. Otherwise users could be tricked
        # into confirming their email address for the account of somebody else.
        if not current_user.is_authenticated:
            return self.unauthenticated_view()

        user = current_user._get_current_object()
        data_items = self._verify_purpose_token(token, 'confirm_new_email', self.USER_CONFIRM_EMAIL_EXPIRATION)
        if not data_items or data_items[:-1] != self._confirm_new_email_token_items(user):
            flash(gettext('This confirmation link is invalid, has expired, or belongs to another account.'), 'error')
            return redirect(url_for('main.user_profile_page'))

        email = bytes.fromhex(data_items[-1]).decode()
        other_user = self.db_manager.get_user_and_user_email_by_email(email)[0]
        if other_user and other_user != user:
            flash(str(EMAIL_IN_USE_MESSAGE), 'error')
            return redirect(url_for('main.user_profile_page'))

        old_email = user.email
        user.email = email
        user.email_confirmed_at = datetime.now(UTC).replace(tzinfo=None)
        self.db_manager.commit()
        signals.user_confirmed_email.send(current_app._get_current_object(), user=user)
        if old_email:
            self.email_manager._send_notification(old_email, user, 'flask_user/emails/email_changed')

        flash(gettext('Your email has been confirmed.'), 'success')
        return redirect(url_for('main.user_profile_page'))

    def _confirm_new_email_token_items(self, user):
        # The link stops working once the email address or the password of this user changes
        return [user.id, self._email_fingerprint(user.email), (user.password or '')[-8:]]

    def _send_confirm_new_email(self, user, email):
        # The email is encoded, because it may contain characters that tokens use as separators
        token = self.generate_token(
            'confirm_new_email', *self._confirm_new_email_token_items(user), email.encode().hex())
        self.email_manager._render_and_send_email(
            email, user, 'flask_user/emails/confirm_new_email',
            confirm_email_link=url_for('user.confirm_new_email', token=token, _external=True))

    def _flash_confirm_new_email_sent(self, email):
        flash(gettext('A confirmation email has been sent to %(email)s. Open the link in that email to start using this address.', email=email), 'success')

    def unauthenticated_view(self):
        """ Prepare a Flash message and redirect to USER_UNAUTHENTICATED_ENDPOINT"""
        # Remember the page for OAuth sign-in, which does not support the 'next' query parameter
        session['next_url'] = self.make_safe_url(request.url)
        return super().unauthenticated_view()

    def _do_login_user(self, user, safe_next_url, remember_me=False):
        response = super()._do_login_user(user, safe_next_url, remember_me)

        # Clear the page that was remembered for OAuth sign-in
        if current_user.is_authenticated:
            session.pop('next_url', None)
        return response


class LinkEmailForm(FlaskForm):
    """Add an email/password login to an OAuth account."""

    email = StringField(_('Email'), validators=[
        validators.DataRequired(_('Email is required')),
        validators.Email(_('Invalid Email'))])
    password = PasswordField(_('Password'), validators=[
        validators.DataRequired(_('Password is required')),
        password_validator])
    retype_password = PasswordField(_('Retype Password'), validators=[
        validators.EqualTo('password', message=_('Password and Retype Password did not match'))])

    submit = SubmitField(_('Link email'))


class ChangeEmailForm(FlaskForm):
    """Change the email address of an account."""

    email = StringField(_('New Email'), validators=[
        validators.DataRequired(_('Email is required')),
        validators.Email(_('Invalid Email'))])
    password = PasswordField(_('Current Password'), validators=[
        validators.DataRequired(_('Password is required'))])

    submit = SubmitField(_('Change email'))

    def validate_password(self, field):
        if not current_app.user_manager.verify_password(field.data, current_user.password):
            raise ValidationError(_('Incorrect Password'))


class RegisterFormExtended(RegisterForm):
    recaptcha = RecaptchaField(validators=[
        Recaptcha(message="Please fill in the captcha")])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Without keys the template cannot render the captcha, so a required
        # captcha would silently fail every registration. Drop the field instead.
        if not current_app.config.get('RECAPTCHA_PUBLIC_KEY'):
            del self.recaptcha


# Define the User profile form
class UserProfileForm(FlaskForm):
    # The maximum lengths match the columns of the User data model
    first_name = StringField('First name (optional)', validators=[validators.Length(max=50)])
    last_name = StringField('Last name (optional)', validators=[validators.Length(max=50)])
    submit = SubmitField('Save')
