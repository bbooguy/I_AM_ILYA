import streamlit as st
from auth import account_page
from analytics import dashboard
from settings import settings_page

st.set_page_config(page_title="РК-2 · Аналитика CVE", layout="wide")

if "user" not in st.session_state:
    st.navigation([st.Page(account_page, title="Вход и регистрация")]).run()
else:
    st.sidebar.caption(st.session_state.user)
    if st.sidebar.button("Выйти"):
        st.session_state.clear()
        st.rerun()
    st.navigation([
        st.Page(dashboard, title="Аналитика", default=True),
        st.Page(settings_page, title="Настройки"),
    ]).run()
