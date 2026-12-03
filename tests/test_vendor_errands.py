"""Тесты поручений торговцев."""

from __future__ import annotations

import tempfile
from pathlib import Path

from app.storage import Storage
from app import vendor_errands as ve


def _memory_storage() -> Storage:
    tmp = tempfile.mkdtemp()
    db = str(Path(tmp) / "test.db")
    snap = str(Path(tmp) / "test.backup.json")
    storage = Storage(db, snapshot_path=snap)
    storage.init_db()
    return storage


def _new_player() -> Storage:
    storage = _memory_storage()
    storage.create_character(2001, "Errander", "male")
    storage.set_faction(2001, "Долг")
    return storage


def test_take_and_turn_in_errand() -> None:
    storage = _new_player()
    res = ve.take_errand(storage, 2001, "medic")
    assert res.ok
    active = ve.get_active_errand(storage, 2001)
    assert active is not None
    item_key = str(active["item_key"])
    need = int(active["need"])
    money_reward = int(active["reward_money"])
    # убираем возможный стартовый запас, чтобы проверить нехватку
    have0 = int((storage.get_character(2001, refresh_energy=False).inventory or {}).get(item_key, 0))
    if have0: 
        storage.remove_item(2001, item_key, have0)
    fail = ve.turn_in_errand(storage, 2001)
    assert not fail.ok
    # выдаём предметы и сдаём
    storage.add_item(2001, item_key, need)
    player_before = storage.get_character(2001, refresh_energy=False)
    money_before = player_before.money
    ok = ve.turn_in_errand(storage, 2001)
    assert ok.ok
    assert ve.get_active_errand(storage, 2001) is None
    player_after = storage.get_character(2001, refresh_energy=False)
    assert player_after.money == money_before + money_reward
    assert player_after.inventory.get(item_key, 0) == 0


def test_second_errand_blocked_by_cooldown() -> None:
    storage = _new_player()
    ve.take_errand(storage, 2001, "tech")
    active = ve.get_active_errand(storage, 2001)
    storage.add_item(2001, str(active["item_key"]), int(active["need"]))
    assert ve.turn_in_errand(storage, 2001).ok
    again = ve.take_errand(storage, 2001, "tech")
    assert not again.ok
    # другой торговец доступен
    other = ve.take_errand(storage, 2001, "barkeep")
    assert other.ok


def test_only_one_active_errand() -> None:
    storage = _new_player()
    assert ve.take_errand(storage, 2001, "medic").ok
    blocked = ve.take_errand(storage, 2001, "barkeep")
    assert not blocked.ok


def test_cancel_sets_cooldown() -> None:
    storage = _new_player()
    ve.take_errand(storage, 2001, "medic")
    assert ve.cancel_errand(storage, 2001).ok
    assert ve.get_active_errand(storage, 2001) is None
    again = ve.take_errand(storage, 2001, "medic")
    assert not again.ok