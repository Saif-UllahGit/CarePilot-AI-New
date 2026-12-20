


from __future__ import annotations

import streamlit as st

from agents.coordinator import MainCoordinator


_CUSTOM_CSS = """
<style>
.stApp {
    background: linear-gradient(145deg, #FCE7F3 0%, #FDF2F8 50%, #FBCFE8 100%);
    color: #831843;
}

.main .block-container {
    padding-top: 1.5rem;
    padding-bottom: 2.5rem;
    max-width: 1250px;
}

section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #F9A8D4 0%, #FCE7F3 100%);
    border-right: 2px solid #F472B6;
}

section[data-testid="stSidebar"] * {
    color: #831843;
}

h1, h2, h3 {
    color: #9D174D !important;
    font-weight: 750 !important;
}

p, label, .stMarkdown {
    color: #831843;
}

.hero-card {
    background: linear-gradient(120deg, #BE185D 0%, #DB2777 55%, #EC4899 100%);
    color: #FFFFFF;
    padding: 2rem;
    border-radius: 20px;
    margin-bottom: 1.5rem;
    box-shadow: 0 8px 24px rgba(190, 24, 93, 0.22);
}

.hero-card h1, .hero-card h2, .hero-card p {
    color: #FFFFFF !important;
    margin: 0.25rem 0;
}

.stat-card {
    background: linear-gradient(145deg, #FBCFE8, #F9A8D4);
    border: 1px solid #F472B6;
    border-left: 6px solid #BE185D;
    border-radius: 16px;
    padding: 1rem 1.2rem;
    margin-bottom: 0.8rem;
    min-height: 118px;
    box-shadow: 0 4px 12px rgba(190, 24, 93, 0.10);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
}

.stat-label {
    font-size: 0.88rem;
    color: #831843;
    margin-bottom: 0.25rem;
}

.stat-value {
    font-size: 1.8rem;
    font-weight: 800;
    color: #9D174D;
}

.med-card {
    background: #FCE7F3;
    border: 1px solid #F9A8D4;
    border-left: 5px solid #DB2777;
    border-radius: 15px;
    padding: 1.1rem 1.3rem;
    margin-bottom: 0.85rem;
    box-shadow: 0 3px 12px rgba(190, 24, 93, 0.08);
}

.status-pill {
    display: inline-block;
    padding: 0.3rem 0.8rem;
    border-radius: 999px;
    font-size: 0.8rem;
    font-weight: 700;
    background: #FBCFE8;
    color: #9D174D;
}

.stButton > button {
    background: linear-gradient(120deg, #BE185D, #DB2777);
    color: #FFFFFF !important;
    border: none;
    border-radius: 12px;
    padding: 0.55rem 1.2rem;
    font-weight: 700;
    transition: all 0.2s ease;
}

.stButton > button:hover {
    background: #9D174D;
    color: #FFFFFF !important;
    border: none;
    box-shadow: 0 5px 15px rgba(190, 24, 93, 0.22);
}

.stTextInput input,
.stTextArea textarea,
.stNumberInput input,
.stSelectbox div[data-baseweb="select"] {
    background-color: #FFF1F7 !important;
    border: 1px solid #F472B6 !important;
    border-radius: 10px !important;
    color: #831843 !important;
}

.disclaimer-box {
    background: #FBCFE8;
    border: 1px solid #EC4899;
    border-radius: 12px;
    padding: 0.9rem 1.1rem;
    font-size: 0.88rem;
    color: #831843;
    margin-top: 1.2rem;
}

.urdu-text {
    direction: rtl;
    text-align: right;
    unicode-bidi: plaintext;
    font-family: "Noto Nastaliq Urdu",
                 "Jameel Noori Nastaleeq",
                 "Segoe UI", Tahoma, sans-serif;
    font-size: 1.15rem;
    line-height: 2.1;
    color: #831843;
}

[data-testid="stDataFrame"] {
    border: 1px solid #F472B6;
    border-radius: 12px;
}

hr {
    border-color: #F9A8D4;
}

@media (max-width: 768px) {
    .hero-card {
        padding: 1.2rem;
    }

    .stat-value {
        font-size: 1.4rem;
    }

    .urdu-text {
        font-size: 1.02rem;
    }
}
</style>
"""


def get_coordinator() -> MainCoordinator:
    """Return the shared application coordinator."""
    if "coordinator" not in st.session_state:
        st.session_state.coordinator = MainCoordinator()
    return st.session_state.coordinator


def apply_theme() -> None:
    """Apply the Sehat Saathi AI pink theme."""
    st.markdown(_CUSTOM_CSS, unsafe_allow_html=True)


def get_current_user():
    """Get the logged-in user."""
    return st.session_state.get("current_user")


def set_current_user(user) -> None:
    """Save the logged-in user."""
    st.session_state["current_user"] = user


def logout_user() -> None:
    """Clear login session."""
    st.session_state.pop("current_user", None)
    st.session_state.pop("user", None)
    st.rerun()


def render_sidebar() -> None:
    """Render application sidebar."""
    with st.sidebar:
        st.markdown(
            """
            <div style="
                text-align:center;
                padding:20px 8px;
                background:linear-gradient(135deg,#BE185D,#EC4899);
                border-radius:16px;
                margin-bottom:20px;
            ">
                <h2 style="color:white !important;margin:0;">
                    Sehat Saathi AI
                </h2>
                <p style="color:white !important;margin:5px 0 0;">
                    Your Health Companion
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        user = get_current_user()

        if user:
            st.markdown("### 👤 Account")

            if isinstance(user, dict):
                st.write(user.get("full_name", "User"))
                st.caption(user.get("role", "").title())
            else:
                st.write(str(user))


def require_login(allowed_roles: list[str] | None = None):
    """Ensure user is logged in and has the required role."""
    user = get_current_user()

    if not user:
        st.warning("Please log in to continue.")
        st.switch_page("pages/1_Login.py")
        st.stop()

    if allowed_roles and user.get("role") not in allowed_roles:
        st.error("You do not have permission to access this page.")
        st.stop()

    return user


def render_urdu_block(
    text: str,
    font_size: str = "1.15rem"
) -> None:
    """Display Urdu text with right-to-left formatting."""

    safe_text = (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )

    st.markdown(
        f"""
        <div class="urdu-text" style="font-size: {font_size};">
            {safe_text}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_status_pill(status: str) -> None:
    """Display a styled status label."""
    safe_status = (
        str(status)
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )

    st.markdown(
        f'<span class="status-pill">{safe_status}</span>',
        unsafe_allow_html=True,
    )


def render_stat_card(
    label: str,
    value: str,
    border_color: str = "#BE185D",
) -> None:
    """Display a pink statistics card."""
    safe_label = (
        str(label)
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )

    safe_value = (
        str(value)
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )

    safe_color = (
        border_color
        if isinstance(border_color, str)
        and len(border_color) == 7
        and border_color.startswith("#")
        else "#BE185D"
    )

    st.markdown(
        f"""
        <div class="stat-card" style="border-left-color:{safe_color};">
            <div class="stat-label">{safe_label}</div>
            <div class="stat-value">{safe_value}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_disclaimer_footer() -> None:
    """Display the medical safety disclaimer."""
    st.markdown(
        """
        <div class="disclaimer-box">
            <strong>Medical Safety Notice:</strong>
            Sehat Saathi AI is a medication assistance tool.
            Always verify prescription details with a qualified
            healthcare professional. Never change medication dosage
            based only on AI-generated information.
        </div>
        """,
        unsafe_allow_html=True,
    )