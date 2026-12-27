"""Login and register screen."""
import html

import streamlit as st

import db
import theme


def require_login():
    """Shows the login page and stops the app until someone is logged in."""
    db.init_db()
    if st.session_state.get("user"):
        return st.session_state.user

    theme.auth_brand()   
    st.title("Smart Document Q&A")
    st.caption("Log in or create an account to continue.")
    tab_login, tab_register = st.tabs(["Login", "Register"])

    with tab_login:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Login")
        if submitted:
            user = db.check_login(username, password)
            if user:
                st.session_state.user = user
                st.rerun()
            else:
                st.error("Wrong username or password.")

    with tab_register:
        with st.form("register_form"):
            new_user = st.text_input("Choose a username (at least 3 characters)")
            new_pass = st.text_input("Choose a password (at least 6 characters)", type="password")
            confirm = st.text_input("Repeat the password", type="password")
            created = st.form_submit_button("Create account")
        if created:
            if len(new_user.strip()) < 3:
                st.error("The username must have at least 3 characters.")
            elif len(new_pass) < 6:
                st.error("The password must have at least 6 characters.")
            elif new_pass != confirm:
                st.error("The two passwords do not match.")
            elif db.add_user(new_user, new_pass):
                st.success("Account created. Now open the Login tab and log in.")
            else:
                st.error("That username is already taken.")

    theme.auth_footer()  
    st.stop()


def account_box(user):
    """Small box in the sidebar with the user name and a Logout button."""
    name = str(user["username"])
    initial = html.escape(name[:1].upper())
    role = "Admin" if user["is_admin"] else "Member"
    st.markdown(
        f'<div class="sb-user"><div class="sb-avatar">{initial}</div>'
        f'<div class="sb-user-text"><div class="sb-user-name">{html.escape(name)}</div>'
        f'<div class="sb-user-role">Logged in &middot; {role}</div></div></div>',
        unsafe_allow_html=True,
    )
    if st.button("Logout"):
        st.session_state.clear()
        st.rerun()
