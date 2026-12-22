# Copyright 2014 SolidBuilds.com. All rights reserved
#
# Authors: Ling Thio <ling.thio@gmail.com>


from flask import abort, Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_user import current_user, login_required, roles_required

from app import db
from app.models.user_models import UserProfileForm

main_blueprint = Blueprint('main', __name__, template_folder='templates')


# The Home page is accessible to anyone
@main_blueprint.route('/')
def home_page():
    return render_template('main/home_page.html')


# The User page is accessible to authenticated users (users that have logged in)
@main_blueprint.route('/member')
@login_required  # Limits access to authenticated users
def member_page():
    return render_template('main/user_page.html')


# The Admin page is accessible to users with the 'admin' role
@main_blueprint.route('/admin')
@roles_required('admin')  # Limits access to users with the 'admin' role
def admin_page():
    return render_template('main/admin_page.html')


@main_blueprint.route('/main/profile', methods=['GET', 'POST'])
@login_required
def user_profile_page():
    # Initialize form
    form = UserProfileForm(request.form, obj=current_user)

    # Process valid POST
    if form.validate_on_submit():
        # Copy form fields to user_profile fields
        form.populate_obj(current_user)

        # Save user_profile
        db.session.commit()

        flash('Successfully updated!', 'success')
        return redirect(url_for('main.user_profile_page'))

    # Process GET or invalid POST
    return render_template('main/user_profile_page.html',
                           form=form)


@main_blueprint.route('/main/unlink/<provider>', methods=['POST'])
@login_required
def unlink_account(provider):
    """Unlink the account of an OAuth/OpenID provider."""
    oauth = current_user.oauth.get(provider)
    if not oauth:
        abort(404)

    # Users must keep a way to sign in
    other_providers = [name for name in current_user.oauth if name != provider and name in current_app.blueprints]
    if other_providers or current_user.has_email_login():
        db.session.delete(oauth)
        db.session.commit()
        flash('The account has been unlinked.', 'success')
    else:
        flash('This is your only way to sign in. Link an email or another account first.', 'error')
    return redirect(url_for('main.user_profile_page'))
