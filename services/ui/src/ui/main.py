"""Streamlit entry point for the current browser session."""

import os
from collections.abc import Generator
from contextlib import contextmanager

import httpx
import streamlit as st

from dq_http import IamClient, IamError


@contextmanager
def iam_client() -> Generator[IamClient]:
    with httpx.Client(
        base_url=os.environ.get("IAM_URL", "http://127.0.0.1:8000"), timeout=5.0
    ) as http:
        yield IamClient(http)


def sign_in() -> None:
    username = st.session_state["username"]
    password = st.session_state["password"]
    st.session_state["password"] = ""
    if not username.strip() or not password:
        st.session_state["error"] = "Введите логин и пароль."
        return

    try:
        with iam_client() as iam:
            st.session_state["access_token"] = iam.login(username, password)
    except IamError as exc:
        st.session_state["error"] = {
            401: "Неверный логин или пароль.",
            403: "Доступ к системе запрещён.",
            422: "IAM отклонил формат учётных данных. Проверьте логин и пароль.",
            429: "Слишком много попыток входа. Попробуйте позже.",
            503: "Сервис входа IAM временно недоступен. Попробуйте позже.",
        }.get(exc.status_code, "Не удалось выполнить вход через IAM. Попробуйте позже.")


def sign_out() -> None:
    token = st.session_state.pop("access_token")
    try:
        with iam_client() as iam:
            iam.logout(token)
    except IamError as exc:
        if exc.status_code != 401:
            st.session_state["error"] = (
                "Вы вышли из интерфейса. IAM не подтвердил отзыв токена. "
                "Сессия на сервере может оставаться активной."
            )


def main() -> None:
    st.set_page_config(page_title="Контроль качества данных", layout="centered")
    st.title("Контроль качества данных")
    if error := st.session_state.pop("error", None):
        st.error(error)
    if "access_token" in st.session_state:
        st.success("Вы вошли в систему.")
        st.button("Выйти", on_click=sign_out)
    else:
        with st.form("sign_in"):
            st.subheader("Вход в систему")
            st.text_input("Логин", key="username", autocomplete="username")
            st.text_input("Пароль", key="password", type="password", autocomplete="off")
            st.form_submit_button("Войти", type="primary", on_click=sign_in)


if __name__ == "__main__":
    main()
