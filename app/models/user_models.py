# Copyright 2014 SolidBuilds.com. All rights reserved
#
# Authors: Ling Thio <ling.thio@gmail.com>

from flask import abort, current_app, flash, redirect, render_template, request, session, url_for
from flask_dance.consumer.storage.sqla import OAuthConsumerMixin
from flask_login import login_user
from flask_user import current_user, UserManager, UserMixin
from flask_user.forms import RegisterForm, password_validator, unique_email_validator
from flask_user.translation_utils import gettext, lazy_gettext as _    # map _() to lazy_gettext()
from flask_wtf import FlaskForm
from flask_wtf.recaptcha import Recaptcha, RecaptchaField
from sqlalchemy.orm import attribute_keyed_dict
from wtforms import HiddenField, PasswordField, StringField, SubmitField, validators, ValidationError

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
        self.LinkEmailFormClass = LinkEmailForm
        self.RegisterFormClass = RegisterFormExtended

        def linkemail_stub():
            if not self.USER_ENABLE_EMAIL: abort(404)
            return self.linkemail_view()

        app.add_url_rule(self.USER_LINKEMAIL_URL, 'user.linkemail', linkemail_stub,
                         methods=['GET', 'POST'])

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
        """ Display linkemail form to link email to User."""

        if not current_user.is_authenticated:
            return self.unauthenticated_view()

        # if account already has confirmed email, redirect them
        if current_user.email_confirmed_at:
            return redirect(url_for('main.user_profile_page'))

        # Initialize form
        linkemail_form = self.LinkEmailFormClass(request.form)

        # Process valid POST
        if request.method == 'POST' and linkemail_form.validate():

            # Add the email/password login to the user
            user = current_user._get_current_object()
            user.email = linkemail_form.email.data
            user.password = self.hash_password(linkemail_form.password.data)

            # Send 'confirm email' or 'registered' email. Nothing has been saved yet if this fails.
            if self.USER_SEND_REGISTERED_EMAIL:
                self._send_link_email(user, self.USER_ENABLE_CONFIRM_EMAIL)

            self.db_manager.commit()

            # password change invalidates token (see UserMixin.py), so just login user again
            login_user(user)

            return redirect(self._endpoint_url(self.USER_AFTER_LINKEMAIL_ENDPOINT))  # redirect to profile page

        # Render form
        self.prepare_domain_translations()
        return render_template(self.USER_LINKEMAIL_TEMPLATE,
                      form=linkemail_form,
                      linkemail_form=linkemail_form)

    def _send_link_email(self, user, request_email_confirmation):
        # Send 'registered' email, with or without a confirmation request
        self.email_manager.send_registered_email(user, user, request_email_confirmation)

        # Flash a system message
        if request_email_confirmation:
            flash(gettext('A confirmation email has been sent to %(email)s with instructions to complete the creation of your email/password login.', email=user.email), 'success')
        else:
            flash(gettext('Email/password login successfully created.'), 'success')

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
    """Link email form."""

    reg_next = HiddenField()

    email = StringField(_('Email'), validators=[
        validators.DataRequired(_('Email is required')),
        validators.Email(_('Invalid Email')),
        unique_email_validator])
    password = PasswordField(_('Password'), validators=[
        validators.DataRequired(_('Password is required')),
        password_validator])
    retype_password = PasswordField(_('Retype Password'), validators=[
        validators.EqualTo('password', message=_('Password and Retype Password did not match'))])

    submit = SubmitField(_('Link email'))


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
