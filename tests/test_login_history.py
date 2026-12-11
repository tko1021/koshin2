# -*- coding: utf-8 -*-
"""ログイン履歴（シート「ログイン履歴」への記録と、直近10件の読み出し）のテスト。"""
import re

import pytest

gspread = pytest.importorskip("gspread")

from dips import auth, store  # noqa: E402


class FakeWS:
    def __init__(self, rows=None):
        self.rows = rows or []

    def row_values(self, n):
        return self.rows[n - 1] if len(self.rows) >= n else []

    def update(self, range_name, values, **kw):
        self.rows[:1] = values

    def append_row(self, row, **kw):
        self.rows.append(row)

    def col_values(self, n):
        return [r[n - 1] if len(r) >= n else "" for r in self.rows]


class FakeSS:
    def __init__(self):
        self.sheets = {}

    def worksheet(self, title):
        if title not in self.sheets:
            raise gspread.WorksheetNotFound(title)
        return self.sheets[title]

    def add_worksheet(self, title, rows, cols):
        self.sheets[title] = FakeWS()
        return self.sheets[title]


@pytest.fixture
def ss(monkeypatch):
    fake = FakeSS()
    monkeypatch.setattr(store, "_spreadsheet", lambda sheet_id=None: fake)
    return fake


def test_first_login_creates_sheet_with_header(ss):
    store.append_login("2026-12-12 00:10:00")
    ws = ss.sheets[store.LOGIN_WS]
    assert ws.rows[0] == store.LOGIN_HEADER
    assert ws.rows[1] == ["2026-12-12 00:10:00"]


def test_read_logins_newest_first_and_limit(ss):
    for i in range(1, 13):
        store.append_login(f"2026-12-{i:02d} 09:00:00")
    got = store.read_logins(10)
    assert len(got) == 10
    assert got[0] == "2026-12-12 09:00:00"      # 新しい順
    assert got[-1] == "2026-12-03 09:00:00"     # 11件目・12件目（古い2件）は出ない


def test_read_logins_empty(ss):
    assert store.read_logins(10) == []


def test_other_sheets_untouched(ss):
    ss.sheets[store.HISTORY_WS] = FakeWS([store.HISTORY_HEADER, ["x"]])
    store.append_login("2026-12-12 00:10:00")
    assert ss.sheets[store.HISTORY_WS].rows == [store.HISTORY_HEADER, ["x"]]


def test_now_is_japan_time_format():
    s = auth.now_jst_str()
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", s)
    assert auth.JST.utcoffset(None).total_seconds() == 9 * 3600


def test_record_login_failure_does_not_raise(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("sheet down")
    monkeypatch.setattr(store, "append_login", boom)
    assert auth.record_login() == []          # 記録に失敗してもログインは止めない


def test_record_login_returns_recent(ss):
    store.append_login("2026-12-01 09:00:00")
    got = auth.record_login()
    assert len(got) == 2 and got[1] == "2026-12-01 09:00:00"


def test_sidebar_shows_history_after_login():
    """画面の通し：ログイン前は履歴を出さず、ログイン後に左側へ直近の日時が出る。"""
    testing = pytest.importorskip("streamlit.testing.v1")
    keep = (auth._password, auth.record_login)

    def app():
        import streamlit as st
        from dips import auth
        auth._password = lambda: "pw-for-test"
        auth.record_login = lambda: ["2026-12-12 00:10:00", "2026-12-11 23:00:00"]
        auth.require_login()
        st.write("本体")

    try:
        at = testing.AppTest.from_function(app).run()
        assert not at.exception
        assert len(at.sidebar.text) == 0                      # ログイン前は出さない
        at.text_input[0].set_value("wrong").run()
        at.button[0].click().run()
        assert len(at.sidebar.text) == 0 and at.error         # 間違いでは記録も表示もしない
        at.text_input[0].set_value("pw-for-test").run()
        at.button[0].click().run()
        assert not at.exception
        assert any("ログイン履歴" in c.value for c in at.sidebar.caption)
        shown = "\n".join(t.value for t in at.sidebar.text)
        assert "2026-12-12 00:10:00" in shown and "2026-12-11 23:00:00" in shown
    finally:
        auth._password, auth.record_login = keep
