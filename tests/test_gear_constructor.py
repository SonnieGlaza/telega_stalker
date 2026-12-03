from __future__ import annotations

import tempfile
from pathlib import Path

from app.storage import Storage
from app.gear_constructor import (
    assemble_gear,
    can_assemble_blueprint,
    blueprint_label,
    blueprint_missing_parts,
    WEAPON_BLUEPRINTS,
    ARMOR_BLUEPRINTS,
    GEAR_PART_KEYS,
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
    storage.create_character(4001, "GearTest", "m")
    return storage


def test_missing_parts_initially() -> None:
    storage = _new_player()
    player = storage.get_character(4001, refresh_energy=False)
    assert not can_assemble_blueprint(player, "bp_aks74u")
    assert set(blueprint_missing_parts(player, "bp_aks74u")) == set(WEAPON_BLUEPRINTS["bp_aks74u"]["parts"])


def test_assemble_weapon_success() -> None:
    storage = _new_player()
    for key in WEAPON_BLUEPRINTS["bp_aks74u"]["parts"]:
        storage.add_item(4001, key, 1)
    storage.change_money(4001, 5000)
    player = storage.get_character(4001, refresh_energy=False)
    assert can_assemble_blueprint(player, "bp_aks74u")
    result = assemble_gear(storage, 4001, "bp_aks74u")
    assert result.ok
    player = storage.get_character(4001, refresh_energy=False)
    assert int(player.inventory.get("weapon_aks74u", 0)) == 1
    for key in WEAPON_BLUEPRINTS["bp_aks74u"]["parts"]:
        assert int(player.inventory.get(key, 0)) == 0


def test_assemble_armor_success() -> None:
    storage = _new_player()
    for key in ARMOR_BLUEPRINTS["bp_bulat"]["parts"]:
        storage.add_item(4001, key, 1)
    storage.change_money(4001, 6000)
    result = assemble_gear(storage, 4001, "bp_bulat")
    assert result.ok
    player = storage.get_character(4001, refresh_energy=False)
    assert int(player.inventory.get("armor_bulat", 0)) == 1


def test_assemble_fails_without_parts() -> None:
    storage = _new_player()
    result = assemble_gear(storage, 4001, "bp_aks74u")
    assert not result.ok


def test_blueprint_label_is_catalog_name() -> None:
    assert blueprint_label("bp_aks74u")
    assert blueprint_label("bp_exo")


def test_all_part_keys_covered() -> None:
    used = set()
    for bp in list(WEAPON_BLUEPRINTS.values()) + list(ARMOR_BLUEPRINTS.values()):
        used.update(bp["parts"])
    assert used <= set(GEAR_PART_KEYS)
    assert used == set(GEAR_PART_KEYS)