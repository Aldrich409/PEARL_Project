import streamlit as st


def get_lang() -> str:
    """Returns the active UI language ('en' or 'fil')."""
    if "app_lang" not in st.session_state:
        st.session_state.app_lang = "en"
    return st.session_state.app_lang


def set_lang(lang: str) -> None:
    """Sets the active UI language ('en' or 'fil')."""
    st.session_state.app_lang = "fil" if lang == "fil" else "en"


def is_fil() -> bool:
    return get_lang() == "fil"


def tr(en_text: str, fil_text: str) -> str:
    """Returns Filipino text when Filipino mode is active, otherwise English."""
    return fil_text if is_fil() else en_text


def render_language_toggle(key_suffix: str = "main") -> None:
    """Renders a user-friendly English / Filipino language selector."""
    current = get_lang()
    options = ["en", "fil"]
    labels = {"en": "🇺🇸 English", "fil": "🇵🇭 Filipino"}
    selected = st.segmented_control(
        tr("Language", "Wika"),
        options=options,
        default=current,
        format_func=lambda x: labels[x],
        key=f"lang_switch_{key_suffix}",
        label_visibility="collapsed",
    ) if hasattr(st, "segmented_control") else st.radio(
        tr("Language", "Wika"),
        options=options,
        index=0 if current == "en" else 1,
        format_func=lambda x: labels[x],
        horizontal=True,
        key=f"lang_switch_{key_suffix}",
        label_visibility="collapsed",
    )
    if selected and selected != current:
        set_lang(selected)
        st.rerun()


def render_friendly_tip(en_tip: str, fil_tip: str) -> None:
    """Shows a simple, non-technical 1-line guide at the top of a page."""
    st.info(f"💡 **{tr('Quick Guide:', 'Gabay:')}** {tr(en_tip, fil_tip)}")
