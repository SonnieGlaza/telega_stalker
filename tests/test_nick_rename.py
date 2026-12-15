# -*- coding: utf-8 -*-
from __future__ import annotations

import tempfile
from pathlib import Path

from app import game_logic as gl
from app.keyboards import pda_keyboard
from app.storage import Storage


def _storage() -> Storage:
    tmp = tempfile.mkdtemp()
    db = str(Path(tmp) / "nick.db")
    snap = str(Path(tmp) / "nick.backup.json")
    st = Storage(db, snapshot_path=snap)
    st.init_db()
    return st


def _player(st: Storage) -> int:
    tid = 5001
    st.create_character(tid, "OldNick", "male")
    st.set_faction(tid, "Долг")
    return tid


def test_first_rename_is_free() -> None:
    st = _storage()
    tid = _player(st)
    before = st.get_character(tid, refresh_energy=False).money
    res = gl.change_nickname(st, tid, "NewNick")
    assert res.ok, res.text
    ch = st.get_character(tid, refresh_energy=False)
    assert ch.nickname == "NewNick"
    assert ch.money == before


def test_second_rename_costs_coins() -> None:
    st = _storage()
    tid = _player(st)
    st.change_money(tid, gl.NICK_RENAME_COST + 500)
    st.set_meta(f"nick_rename_used:{tid}", "1")
    before = st.get_character(tid, refresh_energy=False).money
    res = gl.change_nickname(st, tid, "PaidNick")
    assert res.ok, res.text
    ch = st.get_character(tid, refresh_energy=False)
    assert ch.nickname == "PaidNick"
    assert ch.money == before - gl.NICK_RENAME_COST


def test_rename_without_money_after_free() -> None:
    st = _storage()
    tid = _player(st)
    before = st.get_character(tid, refresh_energy=False).money
    # денег меньше стоимости
    st.change_money(tid, -before + 50)
    st.set_meta(f"nick_rename_used:{tid}", "1")
    res = gl.change_nickname(st, tid, "PoorNick")
    assert not res.ok
    assert str(gl.NICK_RENAME_COST) in res.text
    assert st.get_character(tid, refresh_energy=False).nickname == "OldNick"


def test_rename_rejects_taken_and_same() -> None:
    st = _storage()
    tid = _player(st)
    st.create_character(5002, "BusyNick", "male")
    assert not gl.change_nickname(st, tid, "BusyNick").ok
    assert not gl.change_nickname(st, tid, "OldNick").ok
    assert st.get_character(tid, refresh_energy=False).nickname == "OldNick"


def test_pda_keyboard_has_rename_button() -> None:
    kb = pda_keyboard()
    labels = [b.text for row in kb.keyboard for b in row]
    assert "✏️ Сменить ник" in labels
