# -*- coding: utf-8 -*-
"""簡易ログイン（パスワード）。クラウド公開時に個人情報を保護するため。

st.secrets["app_password"] が設定されていればログインを要求する。
未設定（ローカル等）なら制限しない。各ページの先頭で require_login() を呼ぶ。

ログインに成功した日時は、シート「ログイン履歴」に1行ずつ記録し、
ログイン後は左側（サイドバー）に直近10件を表示する。
共通パスワードのため、誰がログインしたかは記録できない（日時だけ）。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import streamlit as st

JST = timezone(timedelta(hours=9))       # クラウドの時計はUTCなので、日本時間に直して記録する
LOGIN_HISTORY_LIMIT = 10
_HIST_KEY = "_login_hist"


def _password() -> str | None:
    try:
        return st.secrets.get("app_password")
    except Exception:  # noqa: BLE001 secrets未設定
        return None


def now_jst_str() -> str:
    return datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S")


def record_login() -> list[str]:
    """ログイン成功を記録し、直近の履歴（新しい順）を返す。失敗してもログインは止めない。"""
    try:
        from . import store          # gspread が無い環境（ローカル版）でも auth を読めるように遅延import
        store.append_login(now_jst_str())
        return store.read_logins(LOGIN_HISTORY_LIMIT)
    except Exception:  # noqa: BLE001 シートに書けなくてもログインは通す
        return []


def _show_history() -> None:
    hist = st.session_state.get(_HIST_KEY) or []
    st.caption(f"ログイン履歴（直近{LOGIN_HISTORY_LIMIT}件・日本時間）")
    if hist:
        st.text("\n".join(hist))
    else:
        st.caption("履歴を読めませんでした。")


def require_login() -> None:
    pw = _password()
    if not pw:                       # 未設定ならゲートしない
        return
    if st.session_state.get("_authed"):
        with st.sidebar:
            if st.button("🔓 ログアウト"):
                st.session_state["_authed"] = False
                st.rerun()
            _show_history()
        return
    st.title("🔒 ログイン")
    st.caption("スタッフ用パスワードを入力してください。")
    entered = st.text_input("パスワード", type="password")
    if st.button("ログイン", type="primary"):
        if entered == pw:
            st.session_state["_authed"] = True
            st.session_state[_HIST_KEY] = record_login()
            st.rerun()
        else:
            st.error("パスワードが違います。")
    st.stop()
