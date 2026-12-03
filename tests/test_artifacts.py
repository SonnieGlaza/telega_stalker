"""Тесты артефактов: слоты, бонусы лута и дохода."""

from __future__ import annotations

import tempfile
from pathlib import Path

from app.storage import Storage
from app import game_logic as gl
from app.artifact_features import (
    scaled_artifact_loot_bonus,
    scaled_artifact_income_mult,
    artifact_bonus_entry,
)


def _memory_storage() -> Storage:
    tmp = tempfile.mkdtemp()
    db = str(Path(tmp) / "test.db")
    snap = str(Path(tmp) / "test.backup.json")
    storage = Storage(db, snapshot_path=snap)
    storage.init_db()
    return storage


def _new_player() -> Storage:
    storage = _memory_storage()
    storage.create_character(3001, "ArtTest", "male")
    storage.set_faction(3001, "Долг")
    return storage


def test_default_one_slot() -> None:
    storage = _new_player()
    player = storage.get_character(3001, refresh_energy=False)
    assert gl.max_artifact_slots(player) >= 1


def test_upgrade_slots_to_three() -> None:
    storage = _new_player()
    storage.set_equipment_item(3001, "armor", "Броня "+chr(171)+"Гаусс"+chr(187))
    storage.update_equipment_fields(3001, {"artifact_slot_upgrade": 2, "artifact_slots": 3})
    player = storage.get_character(3001, refresh_energy=False)
    assert gl.artifact_slot_upgrade_level(player) == 2
    assert gl.max_artifact_slots(player) == 3


def test_loot_bonus_from_equipped_artifact() -> None:
    storage = _new_player()
    storage.set_equipment_item(3001, "artifact", "Арт "+chr(171)+"Сила"+chr(187))
    player = storage.get_character(3001, refresh_energy=False)
    assert scaled_artifact_loot_bonus(player) > 0


def test_income_mult_from_equipped_artifact() -> None:
    storage = _new_player()
    storage.set_equipment_item(3001, "artifact", "Арт "+chr(171)+"Живучесть"+chr(187))
    player = storage.get_character(3001, refresh_energy=False)
    assert scaled_artifact_income_mult(player) > 1.0


def test_bonus_entry_has_new_effects() -> None:
    b = artifact_bonus_entry("Арт "+chr(171)+"Сила"+chr(187))
    assert int(b.get("loot_chance", 0)) > 0
    b2 = artifact_bonus_entry("Арт "+chr(171)+"Живучесть"+chr(187))
    assert int(b2.get("income", 0)) > 0