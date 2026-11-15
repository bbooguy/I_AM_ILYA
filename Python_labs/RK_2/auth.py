import hashlib
import hmac
from pathlib import Path
import re
import secrets
import sqlite3
from contextlib import closing

import streamlit as st

DB = Path(__file__).with_name("accounts.sqlite3")


def connect():
    return sqlite3.connect(DB)


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)


def account_page():
    st.title("Аналитика CVE")
    login_tab, register_tab = st.tabs(["Вход", "Регистрация"])
    try:
        with closing(connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS accounts (
                login TEXT PRIMARY KEY, email TEXT NOT NULL,
                salt BLOB NOT NULL, password_hash BLOB NOT NULL
            )""")
            with login_tab, st.form("sign_in", clear_on_submit=True):
                login = st.text_input("Логин")
                password = st.text_input("Пароль", type="password")
                if st.form_submit_button("Войти", type="primary"):
                    username = login.strip().casefold()
                    account = db.execute(
                        "SELECT salt, password_hash FROM accounts WHERE login = ?",
                        (username,),
                    ).fetchone()
                    if account and hmac.compare_digest(password_hash(password, account[0]), account[1]):
                        st.session_state.user = username
                        st.rerun()
                    st.error("Неверный логин или пароль.")
            with register_tab, st.form("sign_up", clear_on_submit=True):
                username = st.text_input("Новый логин").strip().casefold()
                email = st.text_input("E-mail").strip()
                new_password = st.text_input("Пароль (от 8 символов)", type="password")
                confirmation = st.text_input("Повторите пароль", type="password")
                if st.form_submit_button("Создать аккаунт", type="primary"):
                    if not username or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
                        st.error("Введите логин и корректный e-mail.")
                    elif len(new_password) < 8:
                        st.error("Пароль должен содержать не менее 8 символов.")
                    elif new_password != confirmation:
                        st.error("Пароли не совпадают.")
                    else:
                        salt = secrets.token_bytes(16)
                        try:
                            db.execute(
                                "INSERT INTO accounts VALUES (?, ?, ?, ?)",
                                (username, email, salt, password_hash(new_password, salt)),
                            )
                            db.commit()
                        except sqlite3.IntegrityError:
                            st.error("Этот логин уже занят.")
                        else:
                            st.success("Аккаунт создан. Откройте вкладку «Вход».")
    except sqlite3.Error:
        st.error("Не удалось открыть или обновить базу учётных записей.")
