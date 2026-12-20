"""Page 1: Login and Registration (Patient & Family/Caregiver roles)."""

from __future__ import annotations

import streamlit as st

from utils.security import hash_password, verify_password
from utils.ui import (
    apply_theme,
    get_coordinator,
    render_disclaimer_footer,
    render_sidebar,
    set_current_user,
)
from utils.validators import (
    validate_email,
    validate_full_name,
    validate_password,
    validate_phone,
    validate_role,
)

st.set_page_config(page_title="Login - Sehat Saathi AI", page_icon="🔐", layout="centered")
apply_theme()
coordinator = get_coordinator()
user = render_sidebar()

st.markdown(
    """
    <div class="hero-card">
        <h2>🔐 Login &amp; Registration</h2>
        <p class="urdu-text" style="font-size:1.05rem;">لاگ ان اور نیا اکاؤنٹ رجسٹریشن</p>
    </div>
    """,
    unsafe_allow_html=True,
)

if user:
    st.success(f"You are currently signed in as **{user['full_name']}** (`{user['role']}`).")
    if user["role"] == "patient":
        st.page_link("pages/2_Patient_Dashboard.py", label="Open Patient Dashboard", icon="🏠")
    else:
        st.page_link("pages/6_Family_Dashboard.py", label="Open Family Dashboard", icon="👨‍👩‍👧")
    render_disclaimer_footer()
    st.stop()

tab_login, tab_register = st.tabs(["Sign In", "Create New Account"])

with tab_login:
    with st.form("login_form"):
        email = st.text_input("Email Address", placeholder="patient@example.com")
        password = st.text_input("Password", type="password", placeholder="Enter your password")
        submitted = st.form_submit_button("Sign In", type="primary", width="stretch")

        if submitted:
            ok_email, norm_email = validate_email(email)
            if not ok_email:
                st.error(norm_email)
            elif not password:
                st.error("Please enter your password.")
            else:
                record = coordinator.db.get_user_by_email(norm_email, include_password=True)
                if not record or not verify_password(password, record["password_hash"]):
                    st.error("Invalid email address or password.")
                elif not record.get("is_active", 1):
                    st.error("This account is inactive.")
                else:
                    set_current_user(record)
                    st.success(f"Welcome, {record['full_name']}!")
                    if record["role"] == "patient":
                        st.switch_page("pages/2_Patient_Dashboard.py")
                    else:
                        st.switch_page("pages/6_Family_Dashboard.py")

    with st.expander("Use Synthetic Demo Accounts"):
        st.markdown(
            """
            - **Patient:** `patient@example.com` | Password: `DemoUser123`
            - **Family Member:** `family@example.com` | Password: `DemoUser123`
            """
        )

with tab_register:
    with st.form("register_form"):
        full_name = st.text_input("Full Name", placeholder="e.g., Muhammad Ali")
        reg_email = st.text_input("Email Address", placeholder="you@example.com")
        phone = st.text_input("Phone Number (optional)", placeholder="+92-300-1234567")
        role_display = st.selectbox(
            "Account Role",
            options=["patient", "family"],
            format_func=lambda r: "Patient (مریض)" if r == "patient" else "Family Member / Caregiver (خاندانی رکن)",
        )
        preferred_language = st.selectbox(
            "Preferred Language",
            options=["ur", "roman", "en"],
            format_func=lambda c: {"ur": "Urdu (اردو)", "roman": "Roman Urdu", "en": "English"}[c],
        )
        reg_password = st.text_input(
            "Password (min 8 chars, letters + numbers)", type="password"
        )
        reg_confirm = st.text_input("Confirm Password", type="password")
        reg_submit = st.form_submit_button("Register Account", type="primary", width="stretch")

        if reg_submit:
            errors = []
            ok_name, clean_name = validate_full_name(full_name)
            if not ok_name:
                errors.append(clean_name)
            ok_email, clean_email = validate_email(reg_email)
            if not ok_email:
                errors.append(clean_email)
            ok_phone, clean_phone = validate_phone(phone, required=False)
            if not ok_phone:
                errors.append(clean_phone)
            ok_role, clean_role = validate_role(role_display)
            if not ok_role:
                errors.append(clean_role)
            ok_pw, pw_err = validate_password(reg_password)
            if not ok_pw:
                errors.append(pw_err)
            if reg_password != reg_confirm:
                errors.append("Passwords do not match.")

            if errors:
                for err in errors:
                    st.error(err)
            elif coordinator.db.get_user_by_email(clean_email):
                st.error("An account with this email address already exists.")
            else:
                user_id = coordinator.db.create_user(
                    full_name=clean_name,
                    email=clean_email,
                    password_hash=hash_password(reg_password),
                    role=clean_role,
                    phone=clean_phone,
                    preferred_language=preferred_language,
                )
                created = coordinator.db.get_user_by_id(user_id)
                if created:
                    set_current_user(created)
                st.success("Account created successfully! Redirecting...")
                if clean_role == "patient":
                    st.switch_page("pages/2_Patient_Dashboard.py")
                else:
                    st.switch_page("pages/6_Family_Dashboard.py")

render_disclaimer_footer()
