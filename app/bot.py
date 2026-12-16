from __future__ import annotations

import asyncio
import json
import logging
import os
from html import unescape
from io import BytesIO
from pathlib import Path
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    BotCommand,
    BotCommandScopeAllGroupChats,
    BotCommandScopeDefault,
    CallbackQuery,
    ChatMemberUpdated,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
    ReplyKeyboardMarkup,
    TelegramObject,
)

from app.fsm_nav import abort_fsm_if_nav, is_reply_menu_button, nav_button
from app.artifact_hunt import (
    _load_location_thumb,
    abandon_artifact_hunt,
    get_hunt_session,
    hunt_status_caption,
    move_artifact_hunt,
    process_hunt_timeouts,
    render_hunt_for_player,
    shoot_artifact_hunt,
    start_artifact_hunt,
    hunt_combat_action,
    hunt_medkit_action,
)
from app.stash_hunt import (
    abandon_stash_hunt,
    get_stash_session,
    move_stash_hunt,
    stash_combat_action,
    render_stash_frame,
    render_stash_for_player,
    stash_status_caption,
    stash_medkit_action,
    start_stash_hunt,
)
from app.location_walk import (
    WALK_GRID,
    get_walk_position,
    move_walk_position,
    render_walk_frame,
    zone_at,
)
from app.quest_mission import (
    abandon_quest_mission,
    get_mission_session,
    mission_shoot_available,
    mission_status_caption,
    move_quest_mission,
    process_quest_timeouts,
    render_mission_for_player,
    shoot_quest_mission,
    use_mission_medkit,
)
from app.smuggle_mission import (
    abandon_smuggle_mission,
    get_smuggle_session,
    move_smuggle_mission,
    process_smuggle_timeouts,
    render_smuggle_for_player,
    smuggle_status_caption,
)
from app.duel_grid import (
    duel_forfeit,
    duel_move,
    duel_shoot,
    duel_use_medkit,
    get_duel_session_by_player,
    process_duel_turn_timeouts,
    render_duel_frame,
    save_duel_session,
)
from app.clan_war_grid import (
    cwar_forfeit,
    cwar_move,
    cwar_shoot,
    cwar_status_caption,
    cwar_use_medkit,
    get_cwar_session_by_player,
    process_cwar_turn_timeouts,
    render_cwar_frame,
    save_cwar_session,
)
from app.raid_grid import (
    clear_stale_raid_grid_session,
    find_raid_grid_session_for_faction,
    get_raid_grid_session_by_player,
    process_rgrid_turn_timeouts,
    render_rgrid_frame,
    rgrid_forfeit,
    rgrid_move,
    rgrid_revive_ally,
    rgrid_shoot,
    rgrid_status_caption,
    rgrid_use_medkit,
    save_raid_grid_session,
)
from app.neutral_capture import (
    NCAP_MIN_MEMBERS,
    get_ncap_lobby_by_player,
    get_ncap_session,
    join_ncap_lobby,
    leave_ncap_lobby,
    ncap_forfeit,
    ncap_lobby_menu_text,
    ncap_move,
    ncap_shoot,
    ncap_status_caption,
    ncap_use_medkit,
    process_ncap_turn_timeouts,
    render_ncap_frame,
    save_ncap_session,
    start_ncap_from_lobby,
)
from app.arena_grid import (
    arena_forfeit,
    arena_move,
    arena_shoot,
    arena_status_caption,
    arena_use_medkit,
    get_arena_session,
    process_arena_turn_timeouts,
    render_arena_frame,
    save_arena_session,
    start_arena,
)
from app.coop_mission import (
    can_evacuate,
    coop_evacuate,
    coop_forfeit,
    coop_menu_text,
    coop_move,
    coop_shoot,
    coop_shoot_available,
    coop_status_caption,
    coop_use_medkit,
    create_coop_lobby,
    get_coop_lobby_by_player,
    get_coop_session_by_player,
    join_coop_lobby,
    leave_coop_lobby,
    list_open_coop_lobbies,
    process_coop_turn_timeouts,
    render_coop_frame,
    save_coop_session,
    set_coop_lobby_mission,
    start_coop_mission,
)
from app.config import load_settings
from app.html_utils import html_safe as h, nickname_validation_error
from app.game_logic import (
    ActionResult,
    apply_referral_rewards,
    build_referral_link,
    parse_referral_payload,
    REFERRAL_INVITER_BONUS_RU,
    REFERRAL_STARTER_PACK,
    ITEM_LABELS,
    append_survival_craving_notice,
    attack_location,
    start_smuggling_run,
    abandon_smuggling_run,
    resolve_smuggling_if_pending,
    build_smuggling_overview,
    list_smuggling_destinations,
    get_active_smuggling,
    roll_arrival_encounter,
    faction_home_base,
    FACTION_HOME_BASE,
    DUEL_LOSER_MONEY_PERCENT,
    DUEL_LOSER_MONEY_CAP,
    DUEL_LOSER_HP_REMAINING,
    TRANSFER_FEE_PERCENT,
    TRAVEL_SPEED_BICYCLE,
    TRAVEL_SPEED_NIVA,
    TRAVEL_SPEED_TRUCK,
    TRANSPORT_QUEST_REWARD_MULT,
    RESOURCE_POINT_INCOME_PER_HOUR,
    BASE_POINT_INCOME_PER_HOUR,
    build_achievements_overview,
    build_character_stats_overview,
    build_economy_overview,
    build_faction_group_overview,
    build_events_overview,
    build_quick_status_text,
    build_raids_overview,
    build_rating_overview,
    build_season_rating_overview,
    build_faction_rating_overview,
    build_season_schedule_text,
    set_season_end,
    MSK_TZ,
    build_rating_menu_text,
    BULK_BUY_ITEM_KEYS,
    SHOP_ITEMS,
    buy_item,
    buy_first_faction_auction,
    cancel_own_first_auction,
    build_exchange_lots_overview,
    buy_exchange_lot,
    EXCHANGE_SELL_FEE_PERCENT,
    cancel_own_auction,
    cancel_all_raids_by_leader,
    cancel_raid_by_leader,
    create_faction_auction,
    create_or_join_faction_raid,
    create_or_join_depot_raid,
    launch_open_raid,
    resolve_open_raid_kind,
    list_war_enemy_factions,
    DEPOT_RAID_KINDS,
    build_quest_overview,
    accept_quest_contract,
    cancel_quest_contract,
    try_auto_turn_in_contract,
    run_contract_work,
    is_traveling,
    travel_status_text,
    travel_status_with_smuggle,
    format_location_display,
    QUEST_CONTRACTS,
    apply_controlled_points_income,
    process_emission_cycle,
    process_rating_season,
    DAILY_CONTRACT_BONUS_PERCENT,
    WEEKLY_CONTRACT_BONUS_PERCENT,
    NCAP_SUCCESS_PAY_RU,
    WAR_SUCCESS_PAY_RU,
    WAR_ALLY_SUCCESS_PAY_RU,
    WAR_ALLY_SUCCESS_RATING,
    WAR_LOBBY_ENERGY_COST,
    WAR_MIN_FACTION_MEMBERS,
    RATING_REWARD,
    QUESTS,
    QUEST_RATING_BY_DIFFICULTY,
    ARTIFACT_SEARCH_ENERGY_COST,
    ARTIFACT_DROP_KEYS,
    DEPOT_RAID_ENERGY_COST,
    TOPUP_RATE_RU_PER_STAR,
    process_due_travels,
    process_due_garage_vehicle_rentals,
    collect_travel_eta_notices,
    process_zone_event_cycle,
    build_players_root_text,
    build_players_faction_page_text,
    trader_screen_text,
    touch_player_activity,
    build_faction_broadcast_text,
    list_faction_broadcast_targets,
    deposit_to_faction_warehouse,
    garage_deposit_fuel,
    garage_withdraw_fuel,
    garage_deposit_niva,
    garage_withdraw_niva,
    garage_deposit_truck,
    garage_withdraw_truck,
    request_garage_vehicle_rental,
    approve_garage_rental_request,
    deny_garage_rental_request,
    build_garage_rental_requests_overview,
    list_garage_rental_requests_for_faction,
    can_request_garage_vehicle_rental,
    format_inventory,
    repair_gear,
    upgrade_armor,
    sell_item,
    list_owned_trader_sell_buttons,
    trader_sell_categories_with_stock,
    travel_to,
    list_available_travel_modes,
    describe_travel_fuel_status,
    needs_field_repair,
    field_repair_vehicle,
    can_travel_by_truck,
    use_energy_drink,
    use_nitrous_oxide,
    can_use_n2o_during_travel,
    use_medkit,
    use_medkit_army,
    use_medkit_science,
    repair_truck,
    repair_niva,
    use_vodka,
    use_antirad,
    use_antibiotic,
    use_bread,
    use_sausage,
    use_stew,
    use_water,
    use_mineralka,
    use_beard_tea,
    open_stash,
    transfer_money_with_fee,
    create_duel_challenge,
    accept_duel,
    decline_duel,
    create_or_join_war_lobby,
    launch_war_lobby,
    list_assaultable_locations,
    dissolve_war_lobby,
    can_dissolve_war_lobby,
    build_war_lobby_overview,
    transfer_location_to_ally,
    create_market_lot,
    buy_market_lot,
    preview_bazaar_lot,
    BAZAAR_FACTION_TAX_PERCENT,
    build_market_lots_overview,
    list_sellable_market_equipment,
    cancel_own_first_market_lot,
    list_sellable_exchange_items,
    create_custom_exchange_lot,
    withdraw_from_faction_warehouse,
    withdraw_from_faction_treasury,
    deposit_to_faction_treasury,
    can_withdraw_faction_treasury,
    can_withdraw_faction_warehouse,
    upgrade_faction_base,
    assign_faction_rank,
    build_faction_ranks_overview,
    build_faction_member_rank_pick_text,
    character_rank_title,
    build_dead_character_text,
    build_battle_death_text,
    append_death_log_once,
    build_artifact_find_log_text,
    build_death_log_text,
    respawn_character,
    format_personal_stash,
    deposit_to_personal_stash,
    withdraw_from_personal_stash,
    list_stash_deposit_buttons,
    list_stash_withdraw_buttons,
    build_alliance_overview,
    propose_alliance,
    break_alliance,
    accept_alliance,
    declare_war,
    equip_artifact,
    equip_armor,
    equip_weapon,
    unequip_artifact,
    install_armor_upgrade,
    unequip_armor_upgrade,
    build_equip_root_text,
    build_equip_slot_page,
    claim_daily_login,
    get_notify_prefs,
    toggle_notify_pref,
    is_notify_enabled,
    build_notify_prefs_text,
    build_player_stats_text,
    build_tutorial_page,
    has_seen_tutorial,
    claim_tutorial_completion,
    format_faction_lore,
    build_clan_quest_overview,
    claim_clan_quest,
    can_claim_clan_quest,
    maybe_daily_login_hint,
)
from app.keyboards import (
    economy_keyboard,
    bazaar_confirm_buy_kb,
    trade_offer_keyboard,
    smuggling_keyboard,
    faction_group_keyboard,
    faction_change_keyboard,
    garage_rental_requests_keyboard,
    faction_ranks_members_keyboard,
    faction_rank_pick_keyboard,
    inventory_equipment_keyboard,
    inventory_consumables_keyboard,
    personal_stash_menu_keyboard,
    personal_stash_items_keyboard,
    personal_stash_amount_keyboard,
    location_zones_keyboard,
    location_walk_keyboard,
    blockpost_keyboard,
    secret_trader_sell_keyboard,
    lab_combat_keyboard,
    lab_transition_keyboard,
    lab_ambush_choice_keyboard,
    artifact_hunt_keyboard,
    artifact_hunt_combat_keyboard,
    stash_combat_keyboard,
    stash_hunt_keyboard,
    quest_mission_keyboard,
    smuggle_mission_keyboard,
    dead_character_keyboard,
    faction_keyboard,
    gender_keyboard,
    locations_keyboard,
    main_menu_keyboard,
    group_bot_link_inline_keyboard,
    pda_keyboard,
    sortie_keyboard,
    quests_keyboard,
    quests_info_keyboard,
    travel_keyboard,
    travel_in_transit_keyboard,
    travel_transport_keyboard,
    smuggle_transport_keyboard,
    raid_keyboard,
    topup_keyboard,
    topup_root_keyboard,
    trader_buy_categories_keyboard,
    trader_buy_armor_keyboard,
    trader_buy_consumables_keyboard,
    buy_item_qty_keyboard,
    trader_buy_consumable_qty_keyboard,
    trader_buy_gear_keyboard,
    trader_buy_repair_keyboard,
    trader_buy_weapons_keyboard,
    trader_keyboard,
    barkeep_menu_keyboard,
    barkeep_food_keyboard,
    medic_menu_keyboard,
    medic_buy_keyboard,
    tech_menu_keyboard,
    tech_supplies_keyboard,
    vendor_upgrade_keyboard,
    vendor_errand_row,
    errand_menu_keyboard,
    trader_sell_categories_keyboard,
    trader_sell_armor_keyboard,
    trader_sell_consumables_keyboard,
    trader_sell_gear_keyboard,
    trader_sell_trophies_keyboard,
    trader_sell_weapons_keyboard,
    equip_root_keyboard,
    equip_slot_page_keyboard,
    equip_artifact_slot_picker_keyboard,
    tech_craft_junk_keyboard,
    alliance_keyboard,
    alliance_target_keyboard,
    alliance_pending_keyboard,
    duel_challenge_keyboard,
    duel_grid_keyboard,
    cwar_grid_keyboard,
    rgrid_keyboard,
    ncap_grid_keyboard,
    ncap_lobby_keyboard,
    arena_grid_keyboard,
    coop_menu_keyboard,
    coop_lobby_list_keyboard,
    coop_mission_keyboard,
    coop_mission_pick_keyboard,
    war_lobby_keyboard,
    war_transfer_keyboard,
    market_lots_keyboard,
    market_create_select_keyboard,
    exchange_lots_keyboard,
    exchange_custom_select_keyboard,
    war_sections_keyboard,
    monolith_attack_targets_keyboard,
    players_factions_keyboard,
    players_faction_page_keyboard,
    ratings_keyboard,
    rating_page_keyboard,
    notify_prefs_keyboard,
    tutorial_keyboard,
    clan_quest_keyboard,
)
from app.export_players import (
    build_players_export_files,
    load_current_payload,
    load_legacy_payload,
    migrate_payload_to_storage,
)
from app.profile_card import build_character_card
from app.faction_ranks import ranks_for_faction
from app.storage import Character, Storage, NicknameTakenError
from app.zone_map import TELEGRAM_PHOTO_MAX_BYTES, build_zone_map_image
from app.location_zones import (
    artifact_hunt_cd_remaining_text,
    build_location_zones_caption,
    location_zones_for,
    resupply_cooldown_text,
    resupply_equipment,
    start_search_zone,
    zone_cooldown_remaining_text,
)
from app.secret_trader import (
    SECRET_TRADER_LOCATION,
    secret_trader_menu_text,
    sell_all_intel,
    sell_intel_item,
)
from app.lab_mission import (
    get_lab_session,
    lab_abandon,
    lab_ambush_choice,
    lab_enter_level,
    lab_interact,
    lab_medkit,
    lab_move,
    lab_shoot,
    lab_status_caption,
    render_lab_for_player,
    start_lab,
)

logger = logging.getLogger(__name__)

router = Router()

GROUP_CHAT_TYPES = frozenset({"group", "supergroup"})
GROUP_CHAT_ALLOWED_COMMANDS = frozenset({"/start", "/menu", "/badge", "/top", "/info", "/season"})
GROUP_CHAT_LINK_BUTTON_TEXT = "🔗 Ссылка на бота"


async def _send_group_bot_link(message: Message, bot: Bot) -> None:
    from app.chat_medals import remember_group_chat

    remember_group_chat(get_storage(), message.chat.id)
    me = await bot.get_me()
    username = (me.username or "").strip()
    if not username:
        await message.answer("Игра доступна только в личных сообщениях с ботом.")
        return
    url = f"https://t.me/{username}?start=from_group"
    await message.answer(
        "S.T.A.L.K.E.R. RPG — играется только в личке с ботом.\n"
        f'Нажми кнопку ниже или открой <a href="{url}">@{username}</a>.',
        reply_markup=group_bot_link_inline_keyboard(username),
        disable_web_page_preview=True,
    )


async def setup_bot_commands(bot: Bot) -> None:
    """В группах — только /start; полное меню команд — в личке."""
    private_commands = [
        BotCommand(command="start", description="Начать или войти"),
        BotCommand(command="menu", description="Главное меню"),
        BotCommand(command="info", description="Справка по игре"),
        BotCommand(command="season", description="Когда кончится сезон рейтинга"),
        BotCommand(command="top", description="Топ по деньгам и артам"),
        BotCommand(command="cancel", description="Отменить ввод"),
        BotCommand(command="pay", description="Перевод RU по id или нику"),
        BotCommand(command="trade", description="Обмен 1-в-1 на локации"),
        BotCommand(command="duel", description="Вызвать на дуэль"),
        BotCommand(command="respawn", description="Респавн, если мёртв"),
        BotCommand(command="fixme", description="Сброс зависшей вылазки"),
        BotCommand(command="sbor", description="Сбор группировки (лидер)"),
        BotCommand(command="support", description="Поддержка — написать админу"),
    ]
    await bot.set_my_commands(private_commands, scope=BotCommandScopeDefault())
    await bot.set_my_commands(
        [BotCommand(command="start", description="Ссылка на бота")],
        scope=BotCommandScopeAllGroupChats(),
    )
storage: Storage | None = None
admin_ids: tuple[int, ...] = ()
SNAPSHOT_SYNC_SECONDS = 300
POINTS_INCOME_TICK_SECONDS = 60
TITLE_SYNC_EVERY_TICKS = 10  # раз в ~10 мин проставить титулы во все известные группы
TRAVEL_ETA_TICK_SECONDS = 1
TRAVEL_ETA_MSG_META_PREFIX = "travel_eta_msg:"
_travel_eta_locks: dict[int, asyncio.Lock] = {}


def _travel_eta_lock(telegram_id: int) -> asyncio.Lock:
    lock = _travel_eta_locks.get(telegram_id)
    if lock is None:
        lock = asyncio.Lock()
        _travel_eta_locks[telegram_id] = lock
    return lock


def _release_travel_eta_lock(telegram_id: int) -> None:
    _travel_eta_locks.pop(int(telegram_id), None)

TOPUP_PAYLOAD_PREFIX = "topup_stars:"
TOPUP_FACTION_PAYLOAD_PREFIX = "topup_faction:"
TOPUP_ALLOWED_AMOUNTS = {1, 5, 10, 25}
TOPUP_MIN_STARS = 1
TOPUP_MAX_STARS = 500
# Telegram callback alerts are limited to 200 characters.
CALLBACK_ALERT_MAX_LEN = 200


def _travel_eta_msg_key(telegram_id: int) -> str:
    return f"{TRAVEL_ETA_MSG_META_PREFIX}{int(telegram_id)}"


def get_travel_eta_message_id(storage: Storage, telegram_id: int) -> int | None:
    raw = storage.get_meta(_travel_eta_msg_key(telegram_id))
    if not raw:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def set_travel_eta_message_id(storage: Storage, telegram_id: int, message_id: int) -> None:
    storage.set_meta(_travel_eta_msg_key(telegram_id), str(int(message_id)))


def clear_travel_eta_message_id(storage: Storage, telegram_id: int) -> None:
    """Сбросить id live-сообщения ETA. Лок не трогаем — иначе гонка с upsert даёт дубли «В пути»."""
    storage.delete_meta(_travel_eta_msg_key(telegram_id))


async def upsert_travel_eta_message(
    bot: Bot,
    telegram_id: int,
    text: str,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Создать или отредактировать live-сообщение о времени в пути.

    Всегда один активный message_id на игрока: правка под локом, без параллельных send.
    """
    storage = get_storage()
    clean = (text or "").strip()
    if not clean:
        return
    async with _travel_eta_lock(telegram_id):
        message_id = get_travel_eta_message_id(storage, telegram_id)
        if message_id is not None:
            try:
                await bot.edit_message_text(
                    chat_id=telegram_id,
                    message_id=message_id,
                    text=clean,
                    reply_markup=reply_markup,
                )
                return
            except TelegramBadRequest as exc:
                low = str(exc).lower()
                if "message is not modified" in low:
                    return
                logger.debug("Travel ETA edit failed for %s: %s", telegram_id, exc)
            except Exception:
                logger.debug("Travel ETA edit error for %s", telegram_id, exc_info=True)
            # Только meta: лок уже удерживаем, pop ломает взаимное исключение.
            storage.delete_meta(_travel_eta_msg_key(telegram_id))
        try:
            sent = await bot.send_message(telegram_id, clean, reply_markup=reply_markup)
            set_travel_eta_message_id(storage, telegram_id, sent.message_id)
        except Exception:
            logger.debug("Travel ETA send failed for %s", telegram_id, exc_info=True)


async def publish_travel_live_eta(bot: Bot, telegram_id: int) -> None:
    storage = get_storage()
    player = storage.get_character(telegram_id, refresh_energy=False)
    if player is None or not is_traveling(player):
        return
    status = travel_status_with_smuggle(storage, telegram_id) or travel_status_text(player)
    if status:
        show_n2o = can_use_n2o_during_travel(storage, telegram_id)
        markup = travel_in_transit_keyboard(show_n2o_button=show_n2o)
        await upsert_travel_eta_message(bot, telegram_id, status, reply_markup=markup)


async def finish_travel_eta_message(storage: Storage, telegram_id: int) -> None:
    """После прибытия: сбросить meta и освободить лок (под локом, без гонок)."""
    async with _travel_eta_lock(telegram_id):
        storage.delete_meta(_travel_eta_msg_key(telegram_id))
    _release_travel_eta_lock(telegram_id)


TELEGRAM_MESSAGE_LIMIT = 4096


def _is_stale_callback_error(exc: TelegramBadRequest) -> bool:
    message = str(exc).lower()
    return "query is too old" in message or "query id is invalid" in message


def _is_benign_callback_answer_error(exc: TelegramBadRequest) -> bool:
    message = str(exc).lower()
    return _is_stale_callback_error(exc) or "query already answered" in message


async def safe_callback_answer(callback: CallbackQuery, *args: Any, **kwargs: Any) -> None:
    try:
        await callback.answer(*args, **kwargs)
    except TelegramBadRequest as exc:
        if _is_benign_callback_answer_error(exc):
            logger.debug("Ignored callback answer for user %s: %s", callback.from_user.id, exc)
            return
        raise


async def edit_menu_message(
    callback: CallbackQuery,
    text: str,
    reply_markup: Any = None,
    *,
    answer_callback: bool = True,
) -> None:
    """Обновляет меню на месте, чтобы не копить сообщения в чате."""
    message = callback.message
    if message is None:
        if answer_callback:
            await safe_callback_answer(callback)
        return
    if len(text) > TELEGRAM_MESSAGE_LIMIT:
        text = text[: TELEGRAM_MESSAGE_LIMIT - 1].rstrip() + "…"
    try:
        await message.edit_text(text, reply_markup=reply_markup)
    except TelegramBadRequest as exc:
        error_text = str(exc).lower()
        if "message is not modified" in error_text:
            if answer_callback:
                await safe_callback_answer(callback)
            return
        # Нельзя отредактировать (например, это не текст) — шлём новое и пытаемся убрать старое.
        await message.answer(text, reply_markup=reply_markup)
        try:
            await message.delete()
        except TelegramBadRequest:
            pass
    if answer_callback:
        await safe_callback_answer(callback)


def action_notify_pairs(result: Any) -> list[tuple[int, str]]:
    payload = getattr(result, "payload", None)
    if not payload:
        return []
    raw = payload.get("notify")
    if not raw:
        return []
    pairs: list[tuple[int, str]] = []
    for item in raw:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            pairs.append((int(item[0]), str(item[1])))
    return pairs


async def notify_player(bot: Bot, user_id: int, text: str) -> None:
    clean = action_result_text(user_id, text)
    if not clean:
        return
    try:
        await bot.send_message(user_id, clean)
    except Exception:
        logger.exception("Failed to notify player %s", user_id)


async def apply_action_notifies(bot: Bot, result: Any) -> None:
    for user_id, text in action_notify_pairs(result):
        await notify_player(bot, user_id, text)


async def reply_action_result(
    callback: CallbackQuery,
    text: str,
    *,
    bot: Bot | None = None,
    short_ack: str = "Готово",
    ephemeral: bool = False,
) -> None:
    """Короткий итог — popup; длинный — сообщение в чат."""
    clean = action_result_text(callback.from_user.id, text)
    if not clean:
        await safe_callback_answer(callback)
        return
    if len(clean) <= CALLBACK_ALERT_MAX_LEN:
        await safe_callback_answer(callback, clean, show_alert=True)
        return
    await safe_callback_answer(callback, short_ack)
    message = callback.message
    if message is not None:
        sent = await message.answer(clean)
        if ephemeral:
            from app.ephemeral_messages import schedule_battle_message_deletion

            schedule_battle_message_deletion(get_storage(), callback.from_user.id, sent.message_id)
    elif bot is not None:
        sent = await bot.send_message(callback.from_user.id, clean)
        if ephemeral:
            from app.ephemeral_messages import schedule_battle_message_deletion

            schedule_battle_message_deletion(get_storage(), callback.from_user.id, sent.message_id)


async def finish_callback_action(
    callback: CallbackQuery,
    result: Any,
    bot: Bot,
    *,
    short_ack: str = "Готово",
) -> None:
    await reply_action_result(callback, result.text, bot=bot, short_ack=short_ack)
    await apply_action_notifies(bot, result)


async def deliver_group_result(
    callback: CallbackQuery,
    bot: Bot,
    result: Any,
    *,
    prefix: str = "📣",
    short_ack: str = "Готово",
) -> None:
    initiator_id = callback.from_user.id
    member_ids = getattr(result, "notify_member_ids", ()) or ()
    for member_id in member_ids:
        if member_id == initiator_id:
            continue
        try:
            await bot.send_message(
                member_id,
                action_result_text(member_id, f"{prefix}\n{result.text}"),
            )
        except Exception:
            logger.exception("Failed to deliver group result to %s", member_id)
    await reply_action_result(callback, result.text, bot=bot, short_ack=short_ack)
    await apply_action_notifies(bot, result)


@router.error()
async def ignore_stale_callback_query_error(event: Any) -> bool:
    exc = getattr(event, "exception", None)
    if isinstance(exc, TelegramBadRequest) and _is_stale_callback_error(exc):
        logger.debug("Ignored stale callback query error: %s", exc)
        return True
    return False


class Registration(StatesGroup):
    nickname = State()
    gender = State()
    topup_custom_stars = State()
    market_lot_price = State()
    auction_lot_price = State()
    treasury_deposit_custom = State()
    treasury_withdraw_custom = State()
    warehouse_deposit_custom = State()
    warehouse_withdraw_custom = State()
    support_message = State()
    nick_rename = State()


# Получатели /поддержка: юзернеймы разработчиков (+ все ADMIN_IDS).
SUPPORT_CONTACT_USERNAMES: tuple[str, ...] = ("potych", "Andreyteacher1")
SUPPORT_MESSAGE_MAX_LEN = 3500

TREASURY_CUSTOM_MIN_RU = 1
TREASURY_CUSTOM_MAX_RU = 1_000_000
WAREHOUSE_CUSTOM_MIN = 1
WAREHOUSE_CUSTOM_MAX = 10_000
WAREHOUSE_CUSTOM_ITEM_KEYS = frozenset({"ammo_pack", "medkit", "energy_drink", "materials", *ARTIFACT_DROP_KEYS})
FSM_CANCEL_HINT = "\nОтмена: /cancel или «⬅️ В меню»."


def get_storage() -> Storage:
    if storage is None:
        raise RuntimeError("Storage is not initialized")
    return storage


def is_admin_user(user_id: int) -> bool:
    return user_id in admin_ids


def resolve_player_id(storage: Storage, token: str) -> int | None:
    """telegram_id или прозвище (без учёта регистра). @username ищется отдельно через бота."""
    raw = (token or "").strip().lstrip("@")
    if not raw:
        return None
    if raw.isdigit():
        return int(raw)
    return storage.find_telegram_id_by_nickname(raw)


async def resolve_player_id_async(bot: Bot, storage: Storage, token: str) -> int | None:
    found = resolve_player_id(storage, token)
    if found is not None:
        return found
    raw = (token or "").strip().lstrip("@")
    if not raw or raw.isdigit():
        return None
    try:
        chat = await bot.get_chat("@" + raw)
        uid = int(getattr(chat, "id", 0) or 0)
        return uid if uid > 0 else None
    except Exception:
        logger.debug("Telegram username lookup failed for %s", raw, exc_info=True)
        return None


def parse_target_and_int(args: str | None) -> tuple[str | None, int | None]:
    """'id|ник число' — ник может содержать пробелы."""
    parts = (args or "").strip().split()
    if len(parts) < 2:
        return None, None
    try:
        value = int(parts[-1])
    except ValueError:
        return None, None
    target = " ".join(parts[:-1]).strip()
    return (target or None), value


def player_ready(player: Character) -> bool:
    return player.faction is not None


def parse_topup_payload(payload: str) -> tuple[int, str] | None:
    """(stars, dest) dest = self | faction."""
    dest = "self"
    raw = payload or ""
    if raw.startswith(TOPUP_FACTION_PAYLOAD_PREFIX):
        dest = "faction"
        stars_part = raw.removeprefix(TOPUP_FACTION_PAYLOAD_PREFIX)
    elif raw.startswith(TOPUP_PAYLOAD_PREFIX):
        stars_part = raw.removeprefix(TOPUP_PAYLOAD_PREFIX)
    else:
        return None
    try:
        stars_amount = int(stars_part)
    except ValueError:
        return None
    if stars_amount < TOPUP_MIN_STARS or stars_amount > TOPUP_MAX_STARS:
        return None
    return stars_amount, dest


def parse_topup_stars_amount(payload: str) -> int | None:
    parsed = parse_topup_payload(payload)
    return None if parsed is None else parsed[0]


async def send_topup_invoice(
    bot: Bot,
    chat_id: int,
    stars_amount: int,
    *,
    dest: str = "self",
    faction: str | None = None,
) -> None:
    ru_amount = stars_amount * TOPUP_RATE_RU_PER_STAR
    if dest == "faction" and faction:
        payload = f"{TOPUP_FACTION_PAYLOAD_PREFIX}{stars_amount}"
        title = f"Донат в казну «{faction}»"
        description = f"{stars_amount}⭐ = {ru_amount} RU в казну группировки"
        label = f"{ru_amount} RU в казну"
    else:
        payload = f"{TOPUP_PAYLOAD_PREFIX}{stars_amount}"
        title = "Пополнение игровой валюты"
        description = f"{stars_amount}⭐ = {ru_amount} RU"
        label = f"{ru_amount} RU в игре"
    prices = [LabeledPrice(label=label, amount=stars_amount)]
    await bot.send_invoice(
        chat_id=chat_id,
        title=title,
        description=description,
        payload=payload,
        currency="XTR",
        prices=prices,
        provider_token="",
    )


async def _apply_and_announce_referral(
    *,
    message: Message,
    bot: Bot,
    invitee_id: int,
    referrer_id: int | None,
) -> str:
    """Применяет реферал-награду и возвращает текст для новичка (или пустую строку)."""
    if referrer_id is None:
        return ""
    storage = get_storage()
    result = apply_referral_rewards(storage, invitee_id, referrer_id)
    storage.clear_pending_referrer(invitee_id)
    if not result.ok:
        return ""
    try:
        referrer = storage.get_character(int(referrer_id), refresh_energy=False)
        invitee = storage.get_character(invitee_id, refresh_energy=False)
        invitee_name = invitee.nickname if invitee else str(invitee_id)
        await bot.send_message(
            int(referrer_id),
            f"👥 По твоей ссылке в Зону пришёл {h(invitee_name)}.\n"
            f"+{REFERRAL_INVITER_BONUS_RU} RU на баланс.",
        )
        if referrer is None:
            pass
    except Exception:
        logger.exception("Failed to notify referrer %s", referrer_id)
    return f"\n\n{result.text}"


@router.message(Command("start"), F.chat.type.in_(GROUP_CHAT_TYPES))
@router.message(Command("menu"), F.chat.type.in_(GROUP_CHAT_TYPES))
async def cmd_group_bot_link(message: Message, bot: Bot) -> None:
    await _send_group_bot_link(message, bot)


def _chat_member_status(member: Any) -> str:
    return str(getattr(member, "status", "") or "")


@router.my_chat_member()
async def on_bot_membership(event: ChatMemberUpdated, bot: Bot) -> None:
    if event.chat.type not in GROUP_CHAT_TYPES:
        return
    from app.chat_medals import (
        apply_resolved_chat_title,
        forget_group_chat,
        remember_group_chat,
        titled_player_ids,
    )

    storage = get_storage()
    new_status = _chat_member_status(event.new_chat_member)
    if new_status in {"member", "administrator"}:
        remember_group_chat(storage, event.chat.id)
        if new_status == "administrator":
            for tid in titled_player_ids(storage):
                await apply_resolved_chat_title(bot, storage, tid, chat_ids=[event.chat.id])
    elif new_status in {"left", "kicked"}:
        forget_group_chat(storage, event.chat.id)


@router.chat_member()
async def on_user_membership(event: ChatMemberUpdated, bot: Bot) -> None:
    if event.chat.type not in GROUP_CHAT_TYPES:
        return
    user = event.new_chat_member.user
    if user is None or user.is_bot:
        return
    from app.chat_medals import apply_resolved_chat_title, remember_group_chat

    storage = get_storage()
    remember_group_chat(storage, event.chat.id)
    old_status = _chat_member_status(event.old_chat_member)
    new_status = _chat_member_status(event.new_chat_member)
    present = {"member", "administrator", "creator", "restricted"}
    if new_status in present and old_status not in present:
        await apply_resolved_chat_title(bot, storage, user.id, chat_ids=[event.chat.id])


@router.message(Command("start"), F.chat.type == "private")
async def cmd_start(message: Message, state: FSMContext, command: CommandObject, bot: Bot) -> None:
    telegram_id = message.from_user.id
    db = get_storage()
    referrer_id = parse_referral_payload(command.args)
    if referrer_id is not None:
        db.set_pending_referrer(telegram_id, referrer_id)
        await state.update_data(referrer_id=referrer_id)

    player = db.get_character(telegram_id, refresh_energy=False)

    # Main guard: if ID already exists in DB, never restart registration flow.
    if player is not None:
        await state.clear()
        if not player_ready(player):
            await message.answer(
                "Персонаж найден по твоему ID. Выбери группировку:",
                reply_markup=faction_keyboard(),
            )
            return
        dead = resolve_dead_player(db, telegram_id)
        if dead is not None:
            await show_death_screen(message, dead, bot=bot)
            return
        args = str(command.args or "").strip()
        if args.startswith("lobby_"):
            await _open_lobby_from_payload(message, args)
            return
        hint = maybe_daily_login_hint(db, telegram_id)
        await message.answer(
            f"С возвращением, {h(player.nickname)}! Добро пожаловать в Зону.{hint}\n\n"
            f"📢 Новости и обновления: {UPDATE_CHANNEL}",
            reply_markup=main_menu_keyboard(),
        )
        return

    # No account for this Telegram ID yet -> normal registration flow.
    player = db.get_character(telegram_id)
    if player is None:
        pending = db.get_pending_registration(telegram_id)
        current_state = await state.get_state()
        if pending:
            nickname = pending["nickname"]
            gender = pending.get("gender")
            pending_ref = db.get_pending_referrer(telegram_id)
            await state.update_data(nickname=nickname, gender=gender, referrer_id=pending_ref)
            if gender:
                # Ник+пол уже сохранены — добиваем создание персонажа после редеплоя.
                try:
                    db.create_character(telegram_id, nickname=nickname, gender=gender)
                    saved = db.get_character(telegram_id, refresh_energy=False)
                    if saved is None:
                        raise RuntimeError("character missing after resume create")
                except NicknameTakenError:
                    await state.set_state(Registration.nickname)
                    await message.answer(
                        f"Черновик найден, но прозвище «{h(nickname)}» уже занято.\n"
                        "Введи другое прозвище:"
                    )
                    return
                except Exception:
                    logger.exception("Failed to resume character create for user %s", telegram_id)
                    await state.set_state(Registration.gender)
                    await message.answer(
                        f"Нашёл черновик: {h(nickname)} ({gender}).\n"
                        "Не удалось завершить создание автоматически. Нажми пол ещё раз:",
                        reply_markup=gender_keyboard(),
                    )
                    return
                referral_note = await _apply_and_announce_referral(
                    message=message,
                    bot=bot,
                    invitee_id=telegram_id,
                    referrer_id=pending_ref,
                )
                await state.clear()
                uid_line = f"\nТвой ID в Зоне: {saved.player_uid}"
                await message.answer(
                    f"Персонаж восстановлен: {h(nickname)} ({gender}).{uid_line}"
                    f"{referral_note}\nВыбери сторону:",
                    reply_markup=faction_keyboard(),
                )
                return
            await state.set_state(Registration.gender)
            await message.answer(
                f"Нашёл сохранённое прозвище: {h(nickname)}.\nВыбери пол персонажа:",
                reply_markup=gender_keyboard(),
            )
            return
        if current_state == Registration.nickname.state:
            await message.answer("Регистрация уже начата. Введи прозвище.")
            return
        if current_state == Registration.gender.state:
            await message.answer("Регистрация уже начата. Выбери пол персонажа:", reply_markup=gender_keyboard())
            return
        await state.set_state(Registration.nickname)
        referral_hello = ""
        if referrer_id is not None and db.character_exists(referrer_id):
            referral_hello = (
                "\n\nТы пришёл по приглашению сталкера. "
                "После регистрации получишь стартовый набор."
            )
        await message.answer(
            "Telegram-бот-игра в стиле S.T.A.L.K.E.R., где это не просто "
            "«нажал кнопку — получил ответ», а целый живой мир с прогрессом игрока.\n\n"
            "Что в нём есть:\n\n"
            "👥 Группировки: можно вступать, назначать лидеров, договариваться о союзе или объявлять войну.\n"
            "⚔️ Рейды и военные лобби: игроки собираются командой и вместе атакуют точки.\n"
            "🛒 Рынок между игроками: вещи можно выставлять лотами, а не только продавать боту.\n"
            "☢️ Выживание: радиация, голод и жажда влияют на персонажа, за этим нужно следить.\n"
            "🔫 Снаряжение с износом: оружие и броня теряют прочность, и это влияет на цену продажи.\n"
            "💎 Поиск артефактов: тактическая охота на сетке (нужен детектор в инвентаре).\n"
            "❤️ Смерть и респавн: если персонаж «падает», нужно восстанавливаться по правилам игры.\n\n"
            f"Если ты готов, то назови своё имя!{referral_hello}"
        )
        return
    # Defensive fallback (should be unreachable).
    await message.answer("Сбой проверки аккаунта. Попробуй /start ещё раз.")


@router.message(Command("menu"), F.chat.type == "private")
async def cmd_menu(message: Message) -> None:
    storage = get_storage()
    dead = resolve_dead_player(storage, message.from_user.id)
    if dead is not None:
        await show_death_screen(message, dead)
        return
    await message.answer("Главное меню открыто.", reply_markup=main_menu_keyboard())


@router.message(Command("respawn"), F.chat.type == "private")
@router.message(Command("респавн"), F.chat.type == "private")
async def cmd_respawn(message: Message) -> None:
    """Принудительный респавн / показ экрана смерти."""
    storage = get_storage()
    telegram_id = message.from_user.id
    player = storage.get_character(telegram_id, refresh_energy=False)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    from app.player_busy import recover_stuck_player

    is_dead, _hp = recover_stuck_player(storage, telegram_id, force_clear=True)
    player = storage.get_character(telegram_id, refresh_energy=False) or player
    if not is_dead and player.health > 0:
        await message.answer(
            f"Ты жив ({player.health} HP). Респавн не нужен.",
            reply_markup=main_menu_keyboard(),
        )
        return
    result = respawn_character(storage, telegram_id)
    if result.ok:
        player = storage.get_character(telegram_id, refresh_energy=False)
        await message.answer(result.text, reply_markup=main_menu_keyboard())
        if player is not None:
            await send_profile_snapshot(message, player)
        return
    await show_death_screen(message, player)


@router.message(Command("fixme"), F.chat.type == "private")
@router.message(Command("починить"), F.chat.type == "private")
async def cmd_fixme(message: Message) -> None:
    """Сброс зависших сессий (вылазка, бой) без респавна."""
    storage = get_storage()
    telegram_id = message.from_user.id
    player = storage.get_character(telegram_id, refresh_energy=False)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    from app.player_busy import recover_stuck_player

    is_dead, hp = recover_stuck_player(storage, telegram_id, force_clear=True)
    player = storage.get_character(telegram_id, refresh_energy=False) or player
    if is_dead or player.health <= 0:
        await show_death_screen(message, player)
        return
    await message.answer(
        f"Зависшие режимы сброшены. HP: {hp}. Можешь играть.",
        reply_markup=main_menu_keyboard(),
    )


@router.message(Command("deleteplayer"), F.chat.type == "private")
async def admin_delete_player(message: Message, bot: Bot, command: CommandObject) -> None:
    if not is_admin_user(message.from_user.id):
        await message.answer("Команда только для администратора.")
        return
    target = (command.args or "").strip()
    if not target:
        await message.answer(
            "Использование: /deleteplayer [telegram_id|прозвище]\n"
            "Пример: /deleteplayer 8053436007"
        )
        return
    storage = get_storage()
    if target.isdigit():
        telegram_id = int(target)
    else:
        telegram_id = storage.find_telegram_id_by_nickname(target)
        if telegram_id is None:
            await message.answer(f"Игрок «{h(target)}» не найден.")
            return
    from app.game_logic import admin_delete_player_account

    result = admin_delete_player_account(storage, telegram_id)
    if result.ok:
        try:
            await bot.send_message(
                telegram_id,
                "Твой аккаунт удалён администратором.\n"
                "Чтобы начать заново — /start и выбери новое прозвище.",
            )
        except Exception:
            logger.debug("Delete-player notify failed for %s", telegram_id, exc_info=True)
    await message.answer(result.text)


@router.message(Command("setfaction"), F.chat.type == "private")
async def admin_set_faction(message: Message, bot: Bot, command: CommandObject) -> None:
    if not is_admin_user(message.from_user.id):
        await message.answer("Команда только для администратора.")
        return
    raw = (command.args or "").strip()
    parts = raw.split(maxsplit=1)
    if len(parts) != 2:
        await message.answer(
            "Использование: /setfaction [telegram_id|прозвище] [группировка]\n"
            "Пример: /setfaction Воробей Нейтралы\n"
            "Группировки: Долг, Свобода, Нейтралы, Бандиты, Монолит"
        )
        return
    target, faction = parts[0].strip(), parts[1].strip()
    from app.game_logic import admin_set_player_faction

    storage = get_storage()
    result = admin_set_player_faction(storage, target=target, faction=faction)
    await message.answer(result.text)
    if not result.ok:
        return
    telegram_id = (
        int(target)
        if target.isdigit()
        else storage.find_telegram_id_by_nickname(target)
    )
    if telegram_id is None:
        return
    player = storage.get_character(telegram_id, refresh_energy=False)
    if player is None or player.faction is None:
        return
    try:
        await bot.send_message(
            telegram_id,
            f"🔄 Админ перевёл тебя в группировку «{h(player.faction)}».\n"
            f"Ты на базе: {h(player.location)}.",
            reply_markup=main_menu_keyboard(),
        )
    except Exception:
        logger.debug("Set-faction notify failed for %s", telegram_id, exc_info=True)


@router.message(Command("player"), F.chat.type == "private")
async def admin_player_summary(message: Message, command: CommandObject) -> None:
    if not is_admin_user(message.from_user.id):
        await message.answer("Команда только для администратора.")
        return
    target = (command.args or "").strip()
    if not target:
        await message.answer("Использование: /player [telegram_id|прозвище]")
        return
    from app.admin_tools import build_admin_player_summary

    await message.answer(build_admin_player_summary(get_storage(), target))


@router.message(Command("medal"), F.chat.type == "private")
async def admin_set_medal(message: Message, bot: Bot, command: CommandObject) -> None:
    if not is_admin_user(message.from_user.id):
        await message.answer("Команда только для администратора.")
        return
    raw = (command.args or "").strip()
    parts = raw.split(maxsplit=1)
    if len(parts) != 2:
        await message.answer(
            "Титул у ника во всех группах, где есть игрок и бот-админ (до 16 символов, без эмодзи).\n"
            "Пиши команду в личку боту — в чаты само синхронизируется.\n"
            "Использование: /medal [telegram_id|прозвище] [титул]\n"
            "Пример: /medal 123456 Ветеран\n"
            "Снять: /medaloff 123456"
        )
        return
    target, title = parts[0], parts[1]
    storage = get_storage()
    telegram_id = await resolve_player_id_async(bot, storage, target)
    if telegram_id is None:
        await message.answer(f"Игрок «{h(target)}» не найден (нужен id, игровой ник или @username).")
        return
    from app.chat_medals import apply_chat_medal, sanitize_medal_title

    clean = sanitize_medal_title(title)
    if not clean:
        await message.answer("Титул пустой после очистки. Telegram не принимает эмодзи в медальках.")
        return
    notes = await apply_chat_medal(bot, storage, telegram_id, clean)
    await message.answer(
        f"Титул «{clean}» для id {telegram_id} (во все группы, где есть игрок).\n"
        + "\n".join(f"• {n}" for n in notes)
    )


@router.message(Command("medaloff"), F.chat.type == "private")
async def admin_clear_medal(message: Message, bot: Bot, command: CommandObject) -> None:
    if not is_admin_user(message.from_user.id):
        await message.answer("Команда только для администратора.")
        return
    target = (command.args or "").strip()
    if not target:
        await message.answer("Использование: /medaloff [telegram_id|прозвище]")
        return
    storage = get_storage()
    telegram_id = await resolve_player_id_async(bot, storage, target)
    if telegram_id is None:
        await message.answer(f"Игрок «{h(target)}» не найден (нужен id, игровой ник или @username).")
        return
    from app.chat_medals import remove_chat_medal

    notes = await remove_chat_medal(bot, storage, telegram_id)
    await message.answer(
        f"Медаль снята с id {telegram_id}.\n" + "\n".join(f"• {n}" for n in notes)
    )


async def _send_badge_tops(message: Message, storage: Storage | None = None) -> None:
    from app.player_medals import format_rotating_tops

    db = storage or get_storage()
    try:
        text = format_rotating_tops(db)
    except Exception as exc:
        logger.exception("badge top failed")
        await message.answer(f"Не смог собрать топ: {exc}", parse_mode=None)
        return
    await message.answer(text, parse_mode=None)


@router.message(Command("badge"), F.chat.type == "private")
async def admin_set_badge(message: Message, bot: Bot, command: CommandObject) -> None:
    if not is_admin_user(message.from_user.id):
        await message.answer("Команда только для администратора.")
        return
    raw = (command.args or "").strip().split()
    if not raw:
        await message.answer(
            "Игровые медали (значки в профиле) и титул в группах:\n"
            "Пиши в личку боту — титул уйдёт во все чаты, где есть игрок.\n"
            "/badge top — кто богаче, кто больше артов нашёл, кто донатит\n"
            "/badge mentor [id|ник]\n"
            "/badge finder [id|ник] [сколько багов]\n"
            "/badge idea [id|ник] [сколько идей]\n"
            "/badge developer [id|ник]\n"
            "/badge sync — пересчитать медали и заново проставить титулы"
        )
        return
    kind = raw[0].strip().lower()
    storage = get_storage()
    from app.player_medals import BADGE_TOP_KINDS

    if kind in BADGE_TOP_KINDS:
        await _send_badge_tops(message, storage)
        return
    if kind == "sync":
        from app.chat_medals import sync_all_chat_titles
        from app.player_medals import refresh_exclusive_and_rotating_medals

        refresh_exclusive_and_rotating_medals(storage, force_rotating=True, sync_all=True)
        notes = await sync_all_chat_titles(bot, storage)
        extra = ""
        if notes:
            extra = "\n" + "\n".join(f"• {n}" for n in notes[:20])
            if len(notes) > 20:
                extra += f"\n• …ещё {len(notes) - 20}"
        await message.answer(f"Медали пересчитаны, титулы в группах синхронизированы.{extra}")
        return
    rest = raw[1:]
    amount = 1
    if kind in {"finder", "idea"} and len(rest) >= 2 and rest[-1].lstrip("-").isdigit():
        amount = max(1, int(rest[-1]))
        rest = rest[:-1]
    target = " ".join(rest).strip()
    if not target:
        await message.answer("Укажи telegram_id или прозвище.")
        return
    telegram_id = await resolve_player_id_async(bot, storage, target)
    if telegram_id is None:
        await message.answer(f"Игрок «{h(target)}» не найден (нужен id, игровой ник или @username).")
        return
    from app.player_medals import add_admin_medal_progress

    note = add_admin_medal_progress(storage, telegram_id, kind, amount)
    from app.chat_medals import apply_resolved_chat_title

    title_notes = await apply_resolved_chat_title(bot, storage, telegram_id)
    extra = ""
    if title_notes:
        extra = "\nТитул в группах:\n" + "\n".join(f"• {n}" for n in title_notes)
    await message.answer(f"id {telegram_id}: {note}{extra}")


@router.message(Command("top"))
async def admin_show_tops(message: Message) -> None:
    if not is_admin_user(message.from_user.id):
        if message.chat.type == "private":
            await message.answer("Команда только для администратора.")
        return
    await _send_badge_tops(message)


@router.message(Command("badge"))
async def admin_badge_group_top(message: Message, command: CommandObject) -> None:
    """В группах доходит не всякий /badge; топ можно смотреть и отсюда."""
    if message.chat.type == "private":
        return
    if not is_admin_user(message.from_user.id):
        return
    raw = (command.args or "").strip().split()
    if not raw:
        return
    kind = raw[0].strip().lower()
    from app.player_medals import BADGE_TOP_KINDS

    if kind not in BADGE_TOP_KINDS:
        await message.answer("Выдачу медалей пиши боту в личку. Здесь: /badge top или /top.")
        return
    await _send_badge_tops(message)


@router.message(Command("unstick"), F.chat.type == "private")
async def admin_unstick_player(message: Message, bot: Bot, command: CommandObject) -> None:
    if not is_admin_user(message.from_user.id):
        await message.answer("Команда только для администратора.")
        return
    nickname = (command.args or "").strip()
    if not nickname:
        await message.answer("Использование: /unstick [telegram_id|прозвище]\nПример: /unstick Сиплый")
        return
    storage = get_storage()
    telegram_id = resolve_player_id(storage, nickname)
    if telegram_id is None:
        await message.answer(f"Игрок «{h(nickname)}» не найден.")
        return
    from app.player_busy import recover_stuck_player

    is_dead, hp = recover_stuck_player(storage, telegram_id, force_clear=True)
    player = storage.get_character(telegram_id, refresh_energy=False)
    if player is None:
        await message.answer("Персонаж не найден после сброса.")
        return
    if is_dead or player.health <= 0:
        try:
            await bot.send_message(telegram_id, "🔧 Админ разблокировал аккаунт.")
            await _send_battle_death_notice(bot, telegram_id, player)
        except Exception:
            logger.exception("Failed unstick death notify to %s", telegram_id)
        await message.answer(
            f"«{h(player.nickname)}» (id {telegram_id}): мёртв (HP {hp}), сессии сброшены, отправлен экран смерти."
        )
        return
    try:
        await bot.send_message(
            telegram_id,
            "🔧 Админ сбросил зависшие режимы. Можешь продолжать игру.",
            reply_markup=main_menu_keyboard(),
        )
    except Exception:
        logger.exception("Failed unstick notify to %s", telegram_id)
    await message.answer(
        f"«{h(player.nickname)}» (id {telegram_id}): жив (HP {hp}), сессии сброшены."
    )


@router.message(F.text == "⭐ Пополнить")
async def show_topup(message: Message, state: FSMContext) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    await state.clear()
    has_faction = bool(player.faction)
    await message.answer(
        "Донат в Зону.\n"
        f"Курс: 1⭐ = {TOPUP_RATE_RU_PER_STAR} RU.\n\n"
        "⭐ Себе — деньги на карман сталкера.\n"
        "🏛 Казна группировки — в общий котёл ГП (и лор, зачем вы в Зоне).",
        reply_markup=topup_root_keyboard(has_faction=has_faction),
    )


def _normalize_info_trigger(value: str | None) -> str:
    normalized = (value or "").replace("\ufe0f", "").strip().lower()
    return " ".join(normalized.split())


FACTION_CHATS = {
    "Свобода": "https://t.me/+kAvQ4NyrKndlNmI6",
    "Долг": "https://t.me/+IbIz9zSoruY0OTMy",
    "Нейтралы": "https://t.me/+IHxjjCKSFJQwOTky",
    "Бандиты": "https://t.me/+cP-Eihx_QFo0MTAy",
}
COMMON_CHAT = "https://t.me/+R0mfqDJ_HCUyOTI6"
UPDATE_CHANNEL = "https://t.me/stalkerGreatWar"


def _build_pda_chats_text(player: Character) -> str:
    faction_chat = FACTION_CHATS.get(player.faction or "")
    lines = [
        "📟 КПК — связь",
        "",
        f"📢 Канал обновлений бота:\n{UPDATE_CHANNEL}",
        "",
        f"🌐 Общий чат Зоны:\n{COMMON_CHAT}",
    ]
    if faction_chat:
        lines.extend(
            [
                "",
                f"🛡️ Чат группировки «{player.faction}»:\n{faction_chat}",
            ]
        )
    elif player.faction == "Монолит":
        lines.extend(
            [
                "",
                "🛡️ «Монолит» — закрытая группировка: публичная ссылка на чат не публикуется.",
            ]
        )
    else:
        lines.extend(
            [
                "",
                "🛡️ Чат группировки появится после выбора группировки.",
            ]
        )
    return "\n".join(lines)


def _build_referral_system_text(*, referral_link: str | None = None) -> str:
    pack = ", ".join(
        f"{ITEM_LABELS.get(key, key)} x{amount}" for key, amount in REFERRAL_STARTER_PACK
    )
    if referral_link:
        link_line = f"• Твоя ссылка: {referral_link}"
    else:
        link_line = "• Ссылка появится после запуска бота с username."
    return (
        "🔗 Реферальная система\n\n"
        f"{link_line}\n"
        f"• За друга: +{REFERRAL_INVITER_BONUS_RU} RU тебе.\n"
        f"• Другу при вступлении: {pack}."
    )


def _build_info_text(player: Character) -> str:
    return (
        "ℹ️ Информация по игре\n\n"
        "Разделы меню:\n"
        "• 📟 КПК — профиль (там же эмодзи игровых медалей), чаты (канал обновлений + общий + фракция), "
        "рейтинг (общий + сезонный, внутри «Достижения и медали»), карта, игроки, рефералка, "
        "☠️ журнал смертей (последние 5), 💎 журнал находок артефактов.\n"
        "• 🏕 Вылазка — война, переходы, ⚔️ арена (тренировка 8×8 на базе), рейды и 👥 кооп-вылазка.\n"
        "  В коопе: до 3 игроков, −14 энергии, 1 аптечка/боец, «🏃 Свалить» возвращает энергию; "
        "эвакуация раненого (рядом + тащить на старт). "
        "В рейде: «💊 Поднять» союзника "
        "на соседней клетке (аптечка из инвентаря, ≈40% HP).\n"
        "• 👥 Группировка — склад/казна/гараж: сдать может любой; забрать склад/гараж с 5 ранга, "
        "ранги 1–4 — запрос на аренду авто. В гараже канистры и сданные Нивы/грузовики; "
        "техника из гаража — аренда 30 мин, перед сдачей грузовика — полный ремонт.\n"
        "• 🏦 Барахолка — биржа (расходники/артефакты/топливо, «свой лот», покупка с подтверждением), "
        f"рынок снаряжения (налог {BAZAAR_FACTION_TAX_PERCENT}% в казну ГП продавца), перевозка контрабанды.\n"
        "• 📋 Задания — контракты с переездом (есть 🗓 контракты дня и 📅 контракт недели "
        f"с бонусом +{DAILY_CONTRACT_BONUS_PERCENT}%/+{WEEKLY_CONTRACT_BONUS_PERCENT}% RU); "
        "контрабанда — рисковый курьерский рейс.\n\n"
        "Команды:\n"
        "• /start — создать персонажа или войти.\n"
        "• /menu — главное меню.\n"
        "• /cancel — отменить ввод суммы/количества.\n"
        "• /info — эта справка.\n"
        "• /season — когда закончится сезонный рейтинг (дата и время).\n"
        f"• /pay [id|ник] [сумма] — перевод (комиссия {TRANSFER_FEE_PERCENT}%).\n"
        "• /обмен [id|ник] [сумма] — отдать RU рядом стоящему.\n"
        "• /обмен [id|ник] [предмет] [кол-во] — отдать предмет (ключ или название).\n"
        "• /дуэль [id|ник] — вызвать на дуэль (ID в КПК → Игроки).\n"
        f"  Проигравший: HP опускается до {DUEL_LOSER_HP_REMAINING}, "
        f"−{DUEL_LOSER_MONEY_PERCENT}% денег (макс. {DUEL_LOSER_MONEY_CAP} RU).\n"
        "• /respawn — респавн, если мёртв.\n"
        "• /fixme — сброс зависшей вылазки/боя без респавна.\n"
        "• /сбор [текст] — оповестить бойцов (только лидер группировки).\n"
        "• /поддержка [текст] — написать разработчикам (@potych, @Andreyteacher1).\n\n"
        "Механики:\n"
        "• 🗺 Переходы: 1 игровая минута ≈ 10 сек реально;\n"
        f"  пешком ×1, велосипед ×{TRAVEL_SPEED_BICYCLE:g}, "
        f"Нива ×{TRAVEL_SPEED_NIVA:g} + бензин, грузовик ×{TRAVEL_SPEED_TRUCK:g} + дизель. "
        "Награда за контракт (если доехал на этом транспорте): "
        f"пешком ×{TRANSPORT_QUEST_REWARD_MULT['foot']:g}, "
        f"велосипед ×{TRANSPORT_QUEST_REWARD_MULT['bicycle']:g}, "
        f"Нива ×{TRANSPORT_QUEST_REWARD_MULT['niva']:g}, "
        f"грузовик ×{TRANSPORT_QUEST_REWARD_MULT['truck']:g}. "
        "На арендованной технике нельзя слезть и идти пешком.\n"
        "• 📋 Контракты: тактическая вылазка 6×6 — обходишь или побеждаешь аномалии, "
        "мутантов и НПС; лимит ходов ~28+ (зависит от локации); "
        "ресурсы списываются при «Выполнить работу», не при принятии контракта.\n"
        "• 🗓 Контракты дня/недели: ротация в «Заданиях», бонус RU и рейтинга сверху, "
        "1 раз за период на игрока.\n"
        "• ☢️ Выброс: предупреждения за 60 и 30 мин, затем волны убийства по зонам — "
        "сначала самые опасные локации, потом остальные; на базе всегда безопасно.\n"
        "• 🚚 Контрабанда: перевозка, ограбление в пути = провал; лут важнее чистого RU.\n"
        "• 🏚 Рейды (тактика 9×9, 2–5 бойцов, 15 мин / ход 12 сек): логово, склад/гараж врага; "
        f"−18 энергии (логово) / −{DEPOT_RAID_ENERGY_COST} (склад/гараж); "
        "1 аптечка/боец; «🏳 Сдаться» = провал для всех; HP после боя сохраняется в БД.\n"
        "  Успех рейда на логово: 1400 + 180×выживших RU в казну фракции.\n"
        "  Провал логова: −110 RU, −8 рейтинга каждому (включая погибших); "
        "склад/гараж: −90 RU, −6 рейтинга.\n"
        f"• 💰 Пассив казны: ресурсы {RESOURCE_POINT_INCOME_PER_HOUR} RU/ч, "
        f"база {BASE_POINT_INCOME_PER_HOUR} RU/ч.\n"
        f"• 🔗 Реферал: пригласившему +{REFERRAL_INVITER_BONUS_RU} RU.\n"
        "• 🛏 Спальник — ×2 реген энергии.\n"
        f"• 💎 Артефакты — «📡 Поиск артефактов» в «📋 Задания»: тактическая охота "
        f"(−{ARTIFACT_SEARCH_ENERGY_COST} энергии, до 24 ходов, нужен детектор).\n"
        f"• ⚔️ Война: нейтральные — группа от {NCAP_MIN_MEMBERS} на 6×6 (+{NCAP_SUCCESS_PAY_RU} RU, +{RATING_REWARD['war_success']} рейт., "
        f"−18 энергии) или лобби от 5 на ту же точку (9×9, суммарно выгоднее команде); "
        f"занятые — только лобби (−{WAR_LOBBY_ENERGY_COST} энергии, 1 аптечка/боец, "
        f"хост +{WAR_SUCCESS_PAY_RU}/+{RATING_REWARD['war_success']} рейт., "
        f"союзники +{WAR_ALLY_SUCCESS_PAY_RU}/+{WAR_ALLY_SUCCESS_RATING} рейт.).\n"
        "• ⚔️ Арена: на домашней базе, поле 8×8, бесконечные волны; 3 аптечки арены (+45 HP); "
        "тренировка без штрафов смерти (HP/ресурсы как при входе); награда как лёгкое задание "
        f"({QUESTS['easy'].reward_min}–{QUESTS['easy'].reward_max} RU, +{QUEST_RATING_BY_DIFFICULTY['easy'][0]} рейтинга), "
        "если зачистил ≥1 волну — даже при падении.\n"
        "• 🎖 Скины по рейтингу: 0 / 500 / 2000 / 5000.\n"
        "• 📅 Сезон рейтинга: раз в 14 дней топ-3 получает эксклюзивную снарягу "
        "(🥇 пушка+броня, 🥈 пушка, 🥉 броня; у торговца не продаётся); "
        "топ-3 ГП получают RU в казну.\n\n"
        "Чаты и рефералка: 📟 КПК → 💬 Чаты.\n"
        f"Канал обновлений: {UPDATE_CHANNEL}"
    )


@router.message(Command("info"), F.chat.type == "private")
@router.message(F.text == "ℹ️ Информация")
async def show_info(message: Message, state: FSMContext, bot: Bot) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    await state.clear()
    await message.answer(_build_info_text(player))


@router.message(F.text == "📖 Справочник")
async def show_encyclopedia(message: Message, state: FSMContext) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    await state.clear()
    from aiogram.types import InlineKeyboardButton
    rows = [[InlineKeyboardButton(text=label, callback_data=f"encyclopedia:{key}")] for label, key in [("🔫 Оружие", "weapons"), ("🦺 Броня", "armor"), ("💎 Артефакты", "artifacts")]]
    await message.answer("📖 Справочник Зоны — выбери раздел:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.message(Command("season"), F.chat.type == "private")
async def cmd_season(message: Message) -> None:
    await message.answer(build_season_schedule_text(get_storage()), parse_mode=None)


@router.message(Command("setseason"), F.chat.type == "private")
async def cmd_set_season(message: Message, command: CommandObject) -> None:
    if not is_admin_user(message.from_user.id):
        await message.answer("Команда только для администратора.")
        return
    raw = (command.args or "").strip()
    if not raw:
        await message.answer(
            "Укажи дату окончания сезона (МСК).\n"
            "Формат: /setseason ДД.ММ.ГГГГ ЧЧ:ММ\n"
            "Пример: /setseason 22.08.2026 00:00",
            parse_mode=None,
        )
        return
    from datetime import datetime as _dt

    for fmt in ("%d.%m.%Y %H:%M", "%Y-%m-%d %H:%M", "%d.%m.%Y"):
        try:
            parsed = _dt.strptime(raw, fmt)
            break
        except ValueError:
            continue
    else:
        await message.answer(
            "Не могу разобрать дату. Формат: ДД.ММ.ГГГГ ЧЧ:ММ\nПример: /setseason 22.08.2026 00:00",
            parse_mode=None,
        )
        return
    ends_msk = parsed.replace(tzinfo=MSK_TZ)
    season = set_season_end(get_storage(), ends_msk)
    text = (
        f"Сезон #{season.get('id')} теперь закончится:\n"
        f"{build_season_schedule_text(get_storage())}"
    )
    await message.answer(text, parse_mode=None)


@router.callback_query(F.data.startswith("encyclopedia:"))
async def handle_encyclopedia(callback: CallbackQuery) -> None:
    from app.encyclopedia import encyclopedia_text
    from aiogram.types import InlineKeyboardButton
    section = (callback.data or "").split(":", 1)[-1]
    if section == "menu":
        rows = [[InlineKeyboardButton(text=label, callback_data=f"encyclopedia:{key}")] for label, key in [("🔫 Оружие", "weapons"), ("🦺 Броня", "armor"), ("💎 Артефакты", "artifacts")]]
        await callback.message.answer("📖 Справочник Зоны — выбери раздел:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        await callback.answer()
        return
    text = encyclopedia_text(section)
    rows = [[InlineKeyboardButton(text="⬅️ К разделам", callback_data="encyclopedia:menu")]]
    await callback.message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await callback.answer()


@router.callback_query(F.data.startswith("topup:"))
async def handle_topup(callback: CallbackQuery, bot: Bot, state: FSMContext) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return

    parts = (callback.data or "").split(":")
    if len(parts) < 2:
        await callback.answer("Некорректный пакет пополнения.", show_alert=True)
        return

    # topup:menu:root | topup:menu:self | topup:menu:faction
    # topup:self:1 | topup:faction:custom
    if parts[1] == "menu":
        kind = parts[2] if len(parts) > 2 else "root"
        if kind == "root":
            await callback.message.answer(
                "Донат в Зону.\n"
                f"Курс: 1⭐ = {TOPUP_RATE_RU_PER_STAR} RU.",
                reply_markup=topup_root_keyboard(has_faction=bool(player.faction)),
            )
            await callback.answer()
            return
        if kind == "faction":
            if not player.faction:
                await callback.answer("Сначала вступи в группировку.", show_alert=True)
                return
            lore = format_faction_lore(player.faction)
            await callback.message.answer(
                f"{lore}\n\n"
                f"Донат в казну «{player.faction}».\n"
                f"Курс: 1⭐ = {TOPUP_RATE_RU_PER_STAR} RU — всё уходит в общий котёл.",
                reply_markup=topup_keyboard(dest="faction"),
            )
            await callback.answer()
            return
        if kind == "perks":
            await callback.message.answer(
                "🏴 Премиум-предложения (вне автоматической оплаты в боте, договаривается лично):\n\n"
                "🏴 «Своя группировка» — создание своей группировки в игре:\n"
                "• 1000 ₽ — разовое создание\n"
                "• 300 ₽/мес — ежемесячная поддержка\n\n"
                "Курс доната: 1 ₽ ≈ 50 RU.\n\n"
                "Для оформления пиши автору проекта:\n"
                "• Telegram: https://t.me/Andreyteacher1\n"
                "• VK: vk.com/id210913516",
                reply_markup=topup_root_keyboard(has_faction=bool(player.faction)),
            )
            await callback.answer()
            return
        await callback.message.answer(
            f"Пополнение себе.\nКурс: 1⭐ = {TOPUP_RATE_RU_PER_STAR} RU.",
            reply_markup=topup_keyboard(dest="self"),
        )
        await callback.answer()
        return

    dest = parts[1]
    option = parts[2] if len(parts) > 2 else ""
    if dest not in {"self", "faction"}:
        await callback.answer("Некорректный пакет пополнения.", show_alert=True)
        return
    if dest == "faction" and not player.faction:
        await callback.answer("Сначала вступи в группировку.", show_alert=True)
        return
    if option == "custom":
        await state.update_data(topup_dest=dest)
        await state.set_state(Registration.topup_custom_stars)
        await callback.message.answer(
            f"Введи количество звёзд (от {TOPUP_MIN_STARS} до {TOPUP_MAX_STARS}).\n"
            "Отмена: /cancel или «⬅️ В меню»."
        )
        await callback.answer()
        return

    try:
        stars_amount = int(option)
    except ValueError:
        await callback.answer("Некорректный пакет пополнения.", show_alert=True)
        return
    if stars_amount not in TOPUP_ALLOWED_AMOUNTS:
        await callback.answer("Пакет пополнения недоступен.", show_alert=True)
        return

    await state.clear()
    await send_topup_invoice(
        bot=bot,
        chat_id=callback.from_user.id,
        stars_amount=stars_amount,
        dest=dest,
        faction=player.faction,
    )
    await callback.answer()


@router.message(Registration.topup_custom_stars)
async def process_custom_topup_stars(message: Message, state: FSMContext, bot: Bot) -> None:
    if await abort_fsm_if_nav(message, state):
        return
    player = ensure_character(message)
    if player is None:
        await state.clear()
        await message.answer("Сначала создай персонажа через /start.")
        return

    raw_value = (message.text or "").strip()
    try:
        stars_amount = int(raw_value)
    except ValueError:
        await message.answer("Нужно ввести целое число звёзд, например: 7")
        return
    if stars_amount < TOPUP_MIN_STARS or stars_amount > TOPUP_MAX_STARS:
        await message.answer(
            f"Некорректное количество. Допустимо от {TOPUP_MIN_STARS} до {TOPUP_MAX_STARS} звёзд."
        )
        return

    data = await state.get_data()
    dest = str(data.get("topup_dest") or "self")
    if dest == "faction" and not player.faction:
        await state.clear()
        await message.answer("Сначала вступи в группировку.")
        return
    await state.clear()
    await send_topup_invoice(
        bot=bot,
        chat_id=message.from_user.id,
        stars_amount=stars_amount,
        dest=dest,
        faction=player.faction,
    )


@router.pre_checkout_query()
async def pre_checkout_handler(pre_checkout_query: PreCheckoutQuery) -> None:
    payload = pre_checkout_query.invoice_payload or ""
    stars_amount = parse_topup_stars_amount(payload)
    if stars_amount is None:
        await pre_checkout_query.answer(ok=False, error_message="Некорректный платеж.")
        return
    if pre_checkout_query.currency != "XTR":
        await pre_checkout_query.answer(ok=False, error_message="Поддерживается только оплата звездами.")
        return
    if pre_checkout_query.total_amount != stars_amount:
        await pre_checkout_query.answer(ok=False, error_message="Сумма платежа не совпадает с пакетом.")
        return
    await pre_checkout_query.answer(ok=True)


@router.message(F.successful_payment)
async def successful_payment_handler(message: Message) -> None:
    payment = message.successful_payment
    if payment is None:
        return
    payload = payment.invoice_payload or ""
    parsed = parse_topup_payload(payload)
    if parsed is None:
        return
    stars_amount, dest = parsed
    if payment.currency != "XTR":
        await message.answer("Платеж получен в неподдерживаемой валюте.")
        return
    if payment.total_amount != stars_amount:
        await message.answer("Платеж получен, но сумма не совпадает с пакетом пополнения.")
        return

    ru_amount = stars_amount * TOPUP_RATE_RU_PER_STAR
    db = get_storage()
    player = db.get_character(message.from_user.id, refresh_energy=False)
    faction = player.faction if dest == "faction" and player is not None else None
    if dest == "faction" and not faction:
        dest = "self"
        faction = None
    applied, already_applied = db.apply_topup_payment(
        telegram_id=message.from_user.id,
        payment_charge_id=payment.telegram_payment_charge_id,
        stars_amount=stars_amount,
        ru_amount=ru_amount,
        to_faction=faction,
    )
    if already_applied:
        await message.answer("Этот платеж уже был зачислен ранее.")
        return
    if not applied:
        await message.answer("Платеж успешен, но начисление не выполнено. Обратись к администратору.")
        return
    try:
        from app.player_medals import sync_player_medals

        sync_player_medals(db, message.from_user.id)
    except Exception:
        logger.exception("Medal sync after topup failed")
    player = db.get_character(message.from_user.id, refresh_energy=False)
    if dest == "faction" and faction:
        treasury = 0
        for row in db.get_factions():
            if row.get("name") == faction:
                treasury = int(row.get("treasury") or 0)
                break
        await message.answer(
            f"Оплата прошла: {stars_amount}⭐.\n"
            f"В казну «{faction}» зачислено {ru_amount} RU.\n"
            f"Казна сейчас: {treasury} RU."
        )
        return
    balance = player.money if player is not None else "неизвестно"
    await message.answer(
        f"Оплата прошла успешно: {stars_amount}⭐.\n"
        f"Зачислено: {ru_amount} RU.\n"
        f"Баланс: {balance} RU."
    )


ADMIN_GIVE_MAX_RU = 500_000
ADMIN_GIVE_MAX_MATERIALS = 100_000


@router.message(Command("givematerials"), F.chat.type == "private")
async def cmd_give_materials(message: Message, command: CommandObject) -> None:
    """Выдать стройматериалы (inventory: materials) — команда для администратора."""
    sender_id = message.from_user.id
    if not is_admin_user(sender_id):
        await message.answer("Команда доступна только администратору.")
        return

    target_token, amount = parse_target_and_int(command.args)
    if target_token is None or amount is None:
        await message.answer("Использование: /givematerials [telegram_id|прозвище] [количество]")
        return
    if amount <= 0:
        await message.answer("Количество должно быть положительным числом.")
        return
    if amount > ADMIN_GIVE_MAX_MATERIALS:
        await message.answer(f"Максимум за одну выдачу: {ADMIN_GIVE_MAX_MATERIALS} стройматериалов.")
        return

    db = get_storage()
    target_telegram_id = resolve_player_id(db, target_token)
    if target_telegram_id is None:
        await message.answer(f"Игрок «{h(target_token)}» не найден.")
        return
    target = db.get_character(target_telegram_id, refresh_energy=False)
    if target is None:
        await message.answer("Игрок не найден.")
        return

    db.add_item(target_telegram_id, "materials", amount)
    updated = db.get_character(target_telegram_id, refresh_energy=False) or target
    new_count = int((updated.inventory or {}).get("materials", 0))
    await message.answer(
        f"Выдано {amount} стройматериалов игроку {h(target.nickname)} ({target_telegram_id}).\n"
        f"В инвентаре теперь: {new_count} стройматериалов."
    )


@router.message(Command("give"), F.chat.type == "private")
async def cmd_give(message: Message, command: CommandObject) -> None:
    sender_id = message.from_user.id
    if not is_admin_user(sender_id):
        await message.answer("Команда доступна только администратору.")
        return

    target_token, amount = parse_target_and_int(command.args)
    if target_token is None or amount is None:
        await message.answer("Использование: /give [telegram_id|прозвище] [сумма]")
        return

    if amount <= 0:
        await message.answer("Сумма должна быть положительным числом.")
        return
    if amount > ADMIN_GIVE_MAX_RU:
        await message.answer(f"Максимум за одну выдачу: {ADMIN_GIVE_MAX_RU} RU.")
        return

    db = get_storage()
    target_telegram_id = resolve_player_id(db, target_token)
    if target_telegram_id is None:
        await message.answer(f"Игрок «{h(target_token)}» не найден.")
        return
    target = db.get_character(target_telegram_id, refresh_energy=False)
    if target is None:
        await message.answer("Игрок не найден.")
        return

    if not db.change_money(target_telegram_id, amount):
        await message.answer("Не удалось зачислить валюту.")
        return

    updated_target = db.get_character(target_telegram_id, refresh_energy=False)
    updated_balance = updated_target.money if updated_target else target.money
    await message.answer(
        f"Выдано {amount} RU игроку {h(target.nickname)} ({target_telegram_id}).\n"
        f"Новый баланс: {updated_balance} RU."
    )


@router.message(Command("settravel"), F.chat.type == "private")
async def admin_set_travel_eta(message: Message, bot: Bot, command: CommandObject) -> None:
    if not is_admin_user(message.from_user.id):
        await message.answer("Команда доступна только администратору.")
        return

    target_token, seconds = parse_target_and_int(command.args)
    if target_token is None or seconds is None:
        await message.answer("Использование: /settravel [telegram_id|прозвище] [секунды]")
        return

    if seconds < 0:
        await message.answer("Секунды не могут быть отрицательными.")
        return

    storage = get_storage()
    target_telegram_id = resolve_player_id(storage, target_token)
    if target_telegram_id is None:
        await message.answer(f"Игрок «{h(target_token)}» не найден.")
        return
    target = storage.get_character(target_telegram_id, refresh_energy=False)
    if target is None:
        await message.answer("Игрок не найден.")
        return
    if not is_traveling(target):
        await message.answer(
            f"«{h(target.nickname)}» сейчас не в пути "
            f"(локация: {target.location})."
        )
        return

    from datetime import timedelta

    from app.storage import utc_now

    arrives_at = utc_now() + timedelta(seconds=seconds)
    if not storage.set_travel_arrives_at(target_telegram_id, arrives_at):
        await message.answer("Не удалось обновить время в пути.")
        return

    await message.answer(
        f"Время в пути для {h(target.nickname)} ({target_telegram_id}): {seconds} сек.\n"
        f"Маршрут → «{target.travel_destination}»."
    )
    await publish_travel_live_eta(bot, target_telegram_id)


@router.message(Command("leader"), F.chat.type == "private")
@router.message(Command("commander"), F.chat.type == "private")
async def cmd_set_leader(message: Message, bot: Bot, command: CommandObject) -> None:
    sender_id = message.from_user.id
    if not is_admin_user(sender_id):
        await message.answer("Команда доступна только администратору.")
        return

    parts = (command.args or "").strip().split(maxsplit=1)
    if len(parts) != 2:
        await message.answer(
            "Назначение командира группировки:\n"
            "• /commander [группировка] [telegram_id|прозвище]\n"
            "• /leader [группировка] [telegram_id|прозвище]\n"
            "Пример: /commander Долг 123456789"
        )
        return

    faction_name = parts[0].strip()
    target_token = parts[1].strip()
    db = get_storage()
    leader_id = resolve_player_id(db, target_token)
    if leader_id is None:
        await message.answer(f"Игрок «{h(target_token)}» не найден.")
        return

    old_leader = db.get_faction_leader_id(faction_name)
    if not db.set_faction_leader(faction_name, leader_id):
        await message.answer(
            "Не удалось назначить командира. Проверь, что группировка существует, "
            "а игрок состоит в этой группировке."
        )
        return

    try:
        from app.player_medals import sync_player_medals

        sync_player_medals(db, leader_id)
        if old_leader and old_leader != leader_id:
            sync_player_medals(db, old_leader)
    except Exception:
        logger.exception("Medal sync after leader change failed")

    leader = db.get_character(leader_id, refresh_energy=False)
    leader_name = leader.nickname if leader is not None else str(leader_id)
    await message.answer(
        f"Командир группировки «{h(faction_name)}» назначен: {h(leader_name)} ({leader_id})."
    )
    try:
        await bot.send_message(
            leader_id,
            f"⭐ Тебя назначили командиром группировки «{h(faction_name)}».\n"
            "Доступна кнопка «📣 Сбор» и команда /сбор для оповещения бойцов.",
        )
    except Exception:
        logger.exception("Failed to notify new faction commander %s", leader_id)


@router.message(Command("export_players"), F.chat.type == "private")
async def cmd_export_players(message: Message) -> None:
    sender_id = message.from_user.id
    if not is_admin_user(sender_id):
        await message.answer("Команда доступна только администратору.")
        return

    source = "unknown"
    try:
        payload, source = load_legacy_payload()
    except FileNotFoundError:
        payload, source = load_current_payload(get_storage())

    files, count = build_players_export_files(
        payload.get("characters") or [],
        payload.get("player_stats") or [],
        Path("/tmp/stalker_export"),
    )
    await message.answer(f"Выгрузка игроков: {count}\nИсточник: {source}")
    for key in ("txt", "csv", "json"):
        path = files[key]
        data = path.read_bytes()
        await message.answer_document(
            BufferedInputFile(data, filename=path.name),
            caption=f"{path.name} ({len(data)} bytes)",
        )


@router.message(Command("migrate_db"), F.chat.type == "private")
async def cmd_migrate_db(message: Message) -> None:
    sender_id = message.from_user.id
    if not is_admin_user(sender_id):
        await message.answer("Команда доступна только администратору.")
        return

    settings_url = (os.getenv("DATABASE_URL") or "").strip()
    if not settings_url:
        await message.answer("DATABASE_URL не задан в окружении Railway.")
        return

    try:
        payload, source = load_legacy_payload()
    except FileNotFoundError as exc:
        await message.answer(str(exc))
        return

    from app.db import normalize_database_url

    database_url = normalize_database_url(settings_url)
    export_dir = Path("/tmp/stalker_export")
    files, count = build_players_export_files(
        payload.get("characters") or [],
        payload.get("player_stats") or [],
        export_dir,
    )
    full_dump = export_dir / "full_source_dump.json"
    full_dump.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    target = Storage(
        db_path=database_url,
        snapshot_path=str(export_dir / "migration.backup.json"),
        database_url=database_url,
    )
    target.init_db()
    pg_count = migrate_payload_to_storage(target, payload)

    await message.answer(
        f"Миграция завершена.\nИсточник: {source}\n"
        f"Игроков в выгрузке: {count}\nИгроков в Postgres: {pg_count}"
    )
    await message.answer_document(
        BufferedInputFile(files["txt"].read_bytes(), filename="old_players.txt"),
        caption="Список старых игроков",
    )


@router.message(Command("dbstatus"), F.chat.type == "private")
async def cmd_dbstatus(message: Message) -> None:
    if not is_admin_user(message.from_user.id):
        await message.answer("Команда доступна только администратору.")
        return
    db = get_storage()
    status = db.get_db_status()
    me = db.get_character(message.from_user.id, refresh_energy=False)
    me_block = "Твой персонаж в БД: нет"
    if me is not None:
        nick = h(str(me.nickname or ""))
        faction = h(str(me.faction or "без гп"))
        weapon = h(str(me.equipment.get("weapon") or "—"))
        armor = h(str(me.equipment.get("armor") or "—"))
        me_block = (
            f"Твой персонаж в БД:\n"
            f"• {nick} | {me.gender} | {faction}\n"
            f"• Локация: {format_location_display(me)}\n"
            f"• HP {me.health} | энергия {me.energy}/{me.max_energy} | сила {me.gear_power}\n"
            f"• RU {me.money} | дизель {me.diesel} | бензин {me.gasoline}\n"
            f"• Нива: {'да' if me.niva_owned else 'нет'} | "
            f"Велосипед: {'да' if me.bicycle_owned else 'нет'} | "
            f"Грузовик: {'да' if me.truck_owned else 'нет'} ({me.truck_durability}%) | "
            f"Спальник: {'да' if me.sleeping_bag_owned else 'нет'}\n"
            f"• Оружие: {weapon} ({me.equipment.get('weapon_durability')}%)\n"
            f"• Броня: {armor} ({me.equipment.get('armor_durability')}%)\n"
            f"• Рад {me.radiation}/100 | голод {me.hunger}/100 | жажда {me.thirst}/100"
        )
    await message.answer(
        "Статус БД:\n"
        f"• backend: {status['backend']}\n"
        f"• source: {status['db_path']}\n"
        f"• telegram_id type: {status.get('telegram_id_type') or 'n/a (sqlite)'}\n"
        f"• персонажей: {status['characters']}\n"
        f"• черновиков регистрации: {status['pending_registrations']}\n"
        f"• snapshot: {status['snapshot_path']}\n\n"
        f"{me_block}"
    )


@router.message(Command("dbsave"), F.chat.type == "private")
async def cmd_dbsave(message: Message) -> None:
    if not is_admin_user(message.from_user.id):
        await message.answer("Команда доступна только администратору.")
        return
    db = get_storage()
    ok = db.persist_character_state(message.from_user.id)
    db.save_snapshot(force=True)
    synced = db.backfill_all_gear_power()
    if not ok:
        await message.answer(
            f"Твоего персонажа нет в БД.\nSnapshot сохранён. Синхронизировано gear_power: {synced}."
        )
        return
    player = db.get_character(message.from_user.id, refresh_energy=False)
    await message.answer(
        "Полное состояние записано в БД + snapshot.\n"
        f"Локация: {player.location if player else '?'}\n"
        f"Синхронизировано gear_power у игроков: {synced}."
    )


@router.message(Registration.nickname)
async def process_nickname(message: Message, state: FSMContext) -> None:
    existing = get_storage().get_character(message.from_user.id, refresh_energy=False)
    if existing is not None:
        await state.clear()
        if player_ready(existing):
            await message.answer(
                f"Персонаж уже зарегистрирован: {h(existing.nickname)}. Открываю меню.",
                reply_markup=main_menu_keyboard(),
            )
        else:
            await message.answer(
                "Персонаж уже создан. Осталось выбрать группировку:",
                reply_markup=faction_keyboard(),
            )
        return

    nickname = (message.text or "").strip()
    nick_err = nickname_validation_error(nickname)
    if nick_err:
        await message.answer(nick_err)
        return

    db = get_storage()
    if db.is_nickname_taken(nickname, exclude_telegram_id=message.from_user.id):
        await message.answer("Это прозвище уже занято. Выбери другое.")
        return

    data = await state.get_data()
    referrer_id = data.get("referrer_id")
    if referrer_id is None:
        referrer_id = db.get_pending_referrer(message.from_user.id)
    try:
        referrer_id_int = int(referrer_id) if referrer_id is not None else None
    except (TypeError, ValueError):
        referrer_id_int = None

    try:
        db.save_pending_registration(
            message.from_user.id,
            nickname,
            step="gender",
            referrer_id=referrer_id_int,
        )
    except Exception:
        # Не блокируем регистрацию: ник всё равно в FSM, персонаж создастся на шаге пола.
        logger.exception(
            "Failed to persist pending nickname for user %s; continuing with FSM only",
            message.from_user.id,
        )

    await state.update_data(nickname=nickname, referrer_id=referrer_id_int)
    await state.set_state(Registration.gender)
    await message.answer("Отлично. Выбери пол персонажа:", reply_markup=gender_keyboard())


@router.callback_query(F.data.startswith("gender:"))
async def process_gender(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    payload = (callback.data or "").split(":", maxsplit=1)
    if len(payload) != 2:
        await safe_callback_answer(callback, "Некорректный выбор", show_alert=True)
        return

    gender_code = payload[1]
    if gender_code not in {"male", "female"}:
        await safe_callback_answer(callback, "Некорректный пол", show_alert=True)
        return
    gender = "Мужской" if gender_code == "male" else "Женский"

    # Ник/пол: FSM → черновик в БД (переживает редеплой).
    db = get_storage()
    data = await state.get_data()
    nickname = str(data.get("nickname") or "").strip()
    pending = db.get_pending_registration(callback.from_user.id)
    if not nickname and pending:
        nickname = pending.get("nickname", "")
    if not nickname:
        await state.set_state(Registration.nickname)
        await callback.message.answer(
            "Сессия регистрации сбросилась, и сохранённого прозвища нет.\n"
            "Введи прозвище заново:"
        )
        await safe_callback_answer(callback)
        return

    referrer_raw = data.get("referrer_id")
    if referrer_raw is None:
        referrer_raw = db.get_pending_referrer(callback.from_user.id)
    try:
        referrer_id = int(referrer_raw) if referrer_raw is not None else None
    except (TypeError, ValueError):
        referrer_id = None

    # Сразу пишем пол в черновик — даже если create_character упадёт, /start добьёт аккаунт.
    try:
        db.save_pending_registration(
            callback.from_user.id,
            nickname=nickname,
            gender=gender,
            step="faction",
            referrer_id=referrer_id,
        )
    except Exception:
        logger.exception(
            "Failed to persist pending gender for user %s; continuing",
            callback.from_user.id,
        )

    await state.update_data(nickname=nickname, gender=gender, referrer_id=referrer_id)

    if db.is_nickname_taken(nickname, exclude_telegram_id=callback.from_user.id):
        await state.set_state(Registration.nickname)
        await callback.message.answer(
            "Это прозвище уже занято. Введи другое прозвище:"
        )
        await safe_callback_answer(callback, "Прозвище занято", show_alert=True)
        return

    existing = db.get_character(callback.from_user.id, refresh_energy=False)
    if existing is not None:
        await state.clear()
        try:
            db.create_character(callback.from_user.id, nickname=nickname, gender=gender)
        except NicknameTakenError:
            await state.set_state(Registration.nickname)
            await callback.message.answer(
                "Это прозвище уже занято. Введи другое прозвище:"
            )
            await safe_callback_answer(callback, "Прозвище занято", show_alert=True)
            return
        except Exception:
            logger.exception("Failed to update existing character gender for %s", callback.from_user.id)
        db.clear_pending_registration(callback.from_user.id)
        if player_ready(existing):
            await callback.message.answer(
                f"Персонаж уже есть: {h(existing.nickname)}.",
                reply_markup=main_menu_keyboard(),
            )
        else:
            await callback.message.answer(
                "Персонаж уже создан. Выбери группировку:",
                reply_markup=faction_keyboard(),
            )
        await safe_callback_answer(callback)
        return

    try:
        db.create_character(callback.from_user.id, nickname=nickname, gender=gender)
        saved = db.get_character(callback.from_user.id, refresh_energy=False)
        if saved is None:
            raise RuntimeError("character row missing after create_character")
    except NicknameTakenError:
        await state.set_state(Registration.nickname)
        await callback.message.answer(
            "Это прозвище уже занято. Введи другое прозвище:"
        )
        await safe_callback_answer(callback, "Прозвище занято", show_alert=True)
        return
    except Exception as exc:
        logger.exception("Failed to create character for user %s", callback.from_user.id)
        await state.set_state(Registration.gender)
        await callback.message.answer(
            "Не удалось создать персонажа в базе (часто из‑за старого типа ID в Postgres).\n"
            "Черновик сохранён. После обновления бота нажми /start — аккаунт дособерётся сам.\n"
            f"Технически: {type(exc).__name__}"
        )
        await safe_callback_answer(callback, "Ошибка БД, черновик сохранён", show_alert=True)
        return

    referral_note = await _apply_and_announce_referral(
        message=callback.message,
        bot=bot,
        invitee_id=callback.from_user.id,
        referrer_id=referrer_id,
    )
    await state.clear()
    uid_line = f"\nТвой ID в Зоне: {saved.player_uid}" if saved else ""
    await callback.message.answer(
        f"Персонаж создан: {h(nickname)} ({gender}).{uid_line}{referral_note}\nВыбери сторону:",
        reply_markup=faction_keyboard(),
    )
    await safe_callback_answer(callback)


@router.callback_query(
    F.data.in_(
        {
            "faction:Долг",
            "faction:Свобода",
            "faction:Нейтралы",
            "faction:Бандиты",
        }
    )
)
async def process_faction(callback: CallbackQuery, state: FSMContext) -> None:
    faction = (callback.data or "").split(":", maxsplit=1)[1]
    db = get_storage()
    player = db.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала введи /start", show_alert=True)
        return

    if player.faction is not None:
        await callback.answer(
            f"Ты уже в группировке «{player.faction}». Смена недоступна.",
            show_alert=True,
        )
        return

    db.set_faction(callback.from_user.id, faction)
    await state.clear()
    home = faction_home_base(faction)
    if not has_seen_tutorial(db, callback.from_user.id):
        text, page, total = build_tutorial_page(0)
        await callback.message.answer(text, reply_markup=tutorial_keyboard(page, total))
    await callback.message.answer(
        f"Принято. Теперь ты в группировке «{faction}».\n"
        f"Тебя перебросили на домашнюю базу «{home}».\n\n"
        "С чего начать:\n"
        "1) 📋 Задания → 1–2 лёгких контракта на базе\n"
        "2) 🛒 Торговец → «Отклик» (1000) или еда/аптечки\n"
        "3) Накопи на велосипед (3500) — ускорит переходы\n\n"
        f"📢 Канал обновлений: {UPDATE_CHANNEL}\n"
        "💬 Чаты группировки и общий — в КПК → 💬 Чаты\n\n"
        "Открываю меню.",
        reply_markup=main_menu_keyboard(),
    )
    await callback.answer()


def ensure_character(message: Message) -> Character | None:
    storage = get_storage()
    player = storage.get_character(message.from_user.id)
    if player is None:
        return None
    touch_player_activity(storage, message.from_user.id)
    return player


def _trader_text(telegram_id: int, body: str) -> str:
    return trader_screen_text(get_storage(), telegram_id, body)


async def reject_if_busy(
    message_or_callback: Message | CallbackQuery,
    telegram_id: int,
    *,
    skip: str | None = None,
) -> bool:
    from app.player_busy import player_busy_reason

    busy = player_busy_reason(get_storage(), telegram_id, skip=skip)
    if busy is None:
        return False
    if isinstance(message_or_callback, CallbackQuery):
        await safe_callback_answer(message_or_callback, busy, show_alert=True)
    else:
        await message_or_callback.answer(busy)
    return True


def _session_hp_for_player(session: Any, pid: int) -> int | None:
    hp_attr = getattr(session, "hp", None)
    if isinstance(hp_attr, dict):
        if str(pid) not in hp_attr:
            return None
        return int(hp_attr[str(pid)])
    if hasattr(session, "telegram_id") and int(session.telegram_id) == pid:
        return int(hp_attr) if hp_attr is not None else None
    return None


def _active_tactical_field_hp(storage: Storage, telegram_id: int) -> int | None:
    """HP на тактическом поле, если игрок в незавершённой сессии."""
    session_refs: list[Any] = []
    coop = get_coop_session_by_player(storage, telegram_id)
    if coop is not None and not coop.finished:
        session_refs.append(coop)
    raid = get_raid_grid_session_by_player(storage, telegram_id)
    if raid is not None and not raid.finished:
        session_refs.append(raid)
    ncap = get_ncap_session(storage, telegram_id)
    if ncap is not None and not ncap.finished:
        session_refs.append(ncap)
    cwar = get_cwar_session_by_player(storage, telegram_id)
    if cwar is not None and not cwar.finished:
        session_refs.append(cwar)
    duel = get_duel_session_by_player(storage, telegram_id)
    if duel is not None and not duel.finished:
        session_refs.append(duel)
    arena = get_arena_session(storage, telegram_id)
    if arena is not None and not getattr(arena, "finished", False):
        session_refs.append(arena)
    for session in session_refs:
        field_hp = _session_hp_for_player(session, telegram_id)
        if field_hp is not None and field_hp > 0:
            return field_hp
    return None


def _raid_grid_downed(storage: Storage, telegram_id: int) -> bool:
    session = get_raid_grid_session_by_player(storage, telegram_id)
    if session is None or getattr(session, "finished", False):
        return False
    from app.tactical_roster import is_downed_in_group_session

    return is_downed_in_group_session(session, telegram_id)


def _tactical_downed_message(storage: Storage, telegram_id: int) -> str | None:
    """Сообщение для игрока с HP=0 на поле в активной group-сессии."""
    from app.tactical_roster import is_downed_in_group_session

    player = storage.get_character(telegram_id, refresh_energy=False)
    if player is not None and player.health <= 0:
        return None

    coop = get_coop_session_by_player(storage, telegram_id)
    if coop is not None and is_downed_in_group_session(coop, telegram_id):
        return (
            "☠️ Ты без сознания на вылазке.\n"
            "Жди эвакуации напарником или конца боя."
        )
    ncap = get_ncap_session(storage, telegram_id)
    if ncap is not None and is_downed_in_group_session(ncap, telegram_id):
        return (
            "☠️ Ты выведен из строя на захвате.\n"
            "Жди, пока союзники закончат бой."
        )
    cwar = get_cwar_session_by_player(storage, telegram_id)
    if cwar is not None and is_downed_in_group_session(cwar, telegram_id):
        return (
            "☠️ Ты без сознания на штурме.\n"
            "Жди, пока отряд закончит бой."
        )
    if _raid_grid_downed(storage, telegram_id):
        return (
            "☠️ Ты без сознания на рейде.\n"
            "Жди, пока союзник поднимет аптечкой, или пока рейд не закончится."
        )
    return None


def resolve_dead_player(
    storage: Storage,
    telegram_id: int,
    *,
    refresh_survival: bool = True,
) -> Character | None:
    """Мёртв для UI: HP=0 в БД (с учётом голода/жажды) или выведен из строя в тактике."""
    player = storage.get_character(telegram_id, refresh_energy=refresh_survival)
    if player is None:
        return None
    if player.health <= 0:
        if _active_tactical_field_hp(storage, telegram_id) is not None:
            return None
        from app.player_busy import _clear_solo_activity

        _clear_solo_activity(storage, telegram_id)
        return storage.get_character(telegram_id, refresh_energy=False)

    from app.tactical_hp import commit_tactical_death

    session_checks: list[tuple[Any, str]] = []
    raid = get_raid_grid_session_by_player(storage, telegram_id)
    if raid is not None and not raid.finished:
        session_checks.append((raid, "raid"))
    coop = get_coop_session_by_player(storage, telegram_id)
    if coop is not None and not coop.finished:
        session_checks.append((coop, "coop"))
    ncap = get_ncap_session(storage, telegram_id)
    if ncap is not None and not ncap.finished:
        session_checks.append((ncap, "combat"))
    cwar = get_cwar_session_by_player(storage, telegram_id)
    if cwar is not None and not cwar.finished:
        session_checks.append((cwar, "combat"))
    duel = get_duel_session_by_player(storage, telegram_id)
    if duel is not None and not duel.finished:
        session_checks.append((duel, "duel"))
    arena = get_arena_session(storage, telegram_id)
    if arena is not None and not getattr(arena, "finished", False):
        session_checks.append((arena, "arena"))

    for session, default_cause in session_checks:
        session_hp = _session_hp_for_player(session, telegram_id)
        if session_hp is None or session_hp > 0:
            continue
        from app.tactical_roster import is_downed_in_group_session

        if is_downed_in_group_session(session, telegram_id):
            continue
        if isinstance(getattr(session, "hp", None), int) and int(
            getattr(session, "telegram_id", 0) or 0
        ) == int(telegram_id):
            continue
        death_causes = getattr(session, "death_causes", {}) or {}
        death_killers = getattr(session, "death_killers", {}) or {}
        cause = str(death_causes.get(str(telegram_id)) or default_cause)
        killer = death_killers.get(str(telegram_id))
        commit_tactical_death(
            storage,
            telegram_id,
            0,
            cause=cause,
            killer_name=str(killer) if killer else None,
        )
        return storage.get_character(telegram_id, refresh_energy=False)

    return None


DEAD_PLAYER_CALLBACKS = frozenset({"respawn:base", "death:log"})

# Режимы с картой: смерть/урон обрабатывает свой хендлер, middleware не перехватывает.
DEATH_MIDDLEWARE_BYPASS_PREFIXES = (
    "qmission:",
    "smission:",
    "hunt:",
    "dgrid:",
    "cwar:",
    "rgrid:",
    "agrid:",
    "ncap:",
    "coop:",
)

# Команды, которые middleware не перехватывает у мёртвого (обрабатываются хендлерами).
DEAD_BYPASS_MESSAGE_COMMANDS = frozenset({
    "/respawn",
    "/респавн",
    "/fixme",
    "/починить",
    "/cancel",
    "/badge",
    "/top",
    "/season",
    "/setseason",
    "/deleteplayer",
    "/give",
    "/givematerials",
    "/setfaction",
    "/monolith_attack",
    "/unstick",
    "/dbstatus",
    "/dbsave",
    "/export_players",
    "/migrate_db",
    "/medal",
    "/settravel",
    "/broadcast",
    "/support",
    "/podderzhka",
    "/поддержка",
})


def _build_death_text(
    player: Character,
    storage: Storage,
    *,
    where: str | None = None,
    cause: str | None = None,
    killer_name: str | None = None,
) -> str:
    if where is not None or cause is not None:
        return build_battle_death_text(
            player,
            where=where or player.location,
            cause=cause or "combat",
            storage=storage,
            killer_name=killer_name,
        )
    return build_dead_character_text(player, storage=storage)


async def show_death_screen(
    message_or_callback: Message | CallbackQuery,
    player: Character,
    *,
    bot: Bot | None = None,
    where: str | None = None,
    cause: str | None = None,
) -> None:
    storage = get_storage()
    callback: CallbackQuery | None = None
    send_bot = bot
    if isinstance(message_or_callback, CallbackQuery):
        callback = message_or_callback
        await safe_callback_answer(message_or_callback)
        send_bot = send_bot or message_or_callback.bot
    elif hasattr(message_or_callback, "bot"):
        send_bot = send_bot or message_or_callback.bot  # type: ignore[attr-defined]

    if send_bot is not None:
        msg = message_or_callback if isinstance(message_or_callback, Message) else None
        await _send_battle_death_notice(
            send_bot,
            player.telegram_id,
            player,
            callback=callback,
            message=msg,
            where=where,
            cause=cause,
        )
        return

    text = _build_death_text(player, storage, where=where, cause=cause)
    append_death_log_once(storage, player.telegram_id, text)
    plain = _plain_death_text(text)
    sent_msg: Message | None = None
    if isinstance(message_or_callback, CallbackQuery) and message_or_callback.message is not None:
        sent_msg = await message_or_callback.message.answer(
            plain, reply_markup=dead_character_keyboard(), parse_mode=None
        )
    elif isinstance(message_or_callback, Message):
        sent_msg = await message_or_callback.answer(
            plain, reply_markup=dead_character_keyboard(), parse_mode=None
        )
    await _finalize_death_delivery(storage, player.telegram_id, sent_msg is not None)


class GroupChatMiddleware(BaseMiddleware):
    """В групповых чатах не обрабатываем игровое меню — только /start и /menu со ссылкой на бота."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        chat = None
        if isinstance(event, Message):
            chat = event.chat
        elif isinstance(event, CallbackQuery) and event.message:
            chat = event.message.chat

        if chat is None or chat.type not in GROUP_CHAT_TYPES:
            return await handler(event, data)

        try:
            from app.chat_medals import remember_group_chat

            remember_group_chat(get_storage(), chat.id)
        except Exception:
            logger.debug("Failed to remember group chat %s", getattr(chat, "id", None), exc_info=True)

        if isinstance(event, CallbackQuery):
            await safe_callback_answer(
                event,
                "Игра доступна в личке с ботом.",
                show_alert=True,
            )
            return None

        text = (event.text or "").strip()
        if text == GROUP_CHAT_LINK_BUTTON_TEXT:
            await _send_group_bot_link(event, event.bot)
            return None
        if text:
            cmd = text.split(maxsplit=1)[0].split("@")[0].casefold()
            if cmd in GROUP_CHAT_ALLOWED_COMMANDS:
                return await handler(event, data)
        return None


class PlayerActivityMiddleware(BaseMiddleware):
    """Отмечает активность игрока для индикатора «в сети» в списке игроков."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if user is not None:
            storage = get_storage()
            if storage.get_character(user.id, refresh_energy=False) is not None:
                touch_player_activity(storage, user.id)
        return await handler(event, data)


class DeadPlayerMenuMiddleware(BaseMiddleware):
    """Любое сообщение при HP=0 — экран смерти (кроме /respawn и /fixme)."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if not isinstance(event, Message):
            return await handler(event, data)
        text = (event.text or "").strip()
        if text:
            cmd = text.split(maxsplit=1)[0].split("@")[0].casefold()
            if cmd in DEAD_BYPASS_MESSAGE_COMMANDS:
                return await handler(event, data)
        storage = get_storage()
        telegram_id = event.from_user.id
        downed_msg = _tactical_downed_message(storage, telegram_id)
        if downed_msg is not None:
            await event.answer(downed_msg)
            return None
        player = resolve_dead_player(storage, telegram_id)
        if player is not None:
            await _send_battle_death_notice(
                event.bot,
                telegram_id,
                player,
                message=event,
            )
            return None
        return await handler(event, data)


class DeadPlayerCallbackMiddleware(BaseMiddleware):
    """Inline-кнопки при смерти: только респавн/журнал; остальное — экран смерти."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if not isinstance(event, CallbackQuery):
            return await handler(event, data)
        callback_data = (event.data or "").strip()
        if callback_data in DEAD_PLAYER_CALLBACKS:
            return await handler(event, data)
        if callback_data.startswith(DEATH_MIDDLEWARE_BYPASS_PREFIXES):
            return await handler(event, data)
        storage = get_storage()
        telegram_id = event.from_user.id
        downed_msg = _tactical_downed_message(storage, telegram_id)
        if downed_msg is not None:
            await safe_callback_answer(event, downed_msg, show_alert=True)
            return None
        player = resolve_dead_player(storage, telegram_id, refresh_survival=False)
        if player is None:
            return await handler(event, data)
        await _ensure_death_keyboard(event, telegram_id)
        return None


async def reject_if_dead(message_or_callback: Message | CallbackQuery, player: Character) -> bool:
    """Если персонаж мёртв — показать историю смерти + клавиатуру спасения и вернуть True.

    Используй сразу после ensure_character/ensure_ready:
        player = ensure_character(message)
        if player is None: ...
        if await reject_if_dead(message, player): return
    """
    dead = resolve_dead_player(get_storage(), player.telegram_id)
    if dead is None:
        return False
    await show_death_screen(message_or_callback, dead)
    return True


async def _reject_tactical_callback_if_dead(callback: CallbackQuery) -> bool:
    """Если HP=0 в БД — кнопка респавна и True."""
    storage = get_storage()
    telegram_id = callback.from_user.id
    player = storage.get_character(telegram_id, refresh_energy=False)
    if player is not None and player.health <= 0:
        if _active_tactical_field_hp(storage, telegram_id) is not None:
            return False
        await _ensure_death_keyboard(callback, telegram_id)
        return True
    return False


def action_result_text(telegram_id: int, text: str) -> str:
    storage = get_storage()
    arrival = storage.pop_arrival_notice(telegram_id)
    encounter = roll_arrival_encounter(storage, telegram_id, arrival) if arrival else None
    smuggle_text = resolve_smuggling_if_pending(storage, telegram_id)
    # Отчёт по контракту сдаётся сам при прибытии на базу.
    auto_turnin = try_auto_turn_in_contract(storage, telegram_id) if arrival else None
    body = (text or "").strip()
    parts: list[str] = []
    if arrival:
        parts.append(f"🚐 Прибыл в «{h(arrival)}».")
    if encounter:
        parts.append(encounter)
    if smuggle_text:
        parts.append(smuggle_text.strip())
    if auto_turnin:
        parts.append(auto_turnin)
    if body:
        parts.append(body)
    combined = "\n\n".join(parts)
    return append_survival_craving_notice(storage, telegram_id, combined)


async def send_profile_snapshot(
    message: Message | None,
    player: Character,
    *,
    bot: Bot | None = None,
    chat_id: int | None = None,
    reply_markup: ReplyKeyboardMarkup | InlineKeyboardMarkup | None = None,
) -> None:
    storage = get_storage()
    rank = character_rank_title(storage, player)
    rank_line = f"\nЗвание: {rank}" if rank else ""
    medal_suffix = ""
    try:
        from app.player_medals import medals_nick_suffix, sync_player_medals

        sync_player_medals(storage, player.telegram_id)
        medal_suffix = medals_nick_suffix(storage, player.telegram_id)
    except Exception:
        medal_suffix = ""
    caption = (
        f"Профиль сталкера {h(player.nickname)}{medal_suffix}\n"
        f"ID: {player.player_uid}\n"
        f"Фракция: {h(player.faction or 'не выбрана')}{rank_line}"
    )
    stats = storage.get_player_stats(player.telegram_id)
    rating = int(stats.get("rating_points", 0))
    try:
        image_bytes = build_character_card(player, rating_points=rating, storage=storage)
    except Exception:
        logger.exception("Failed to build profile card for %s", player.telegram_id)
        if message is not None:
            await message.answer(caption, reply_markup=reply_markup)
            return
        target_bot = bot
        target_chat = chat_id
        if target_bot is None or target_chat is None:
            return
        await target_bot.send_message(
            chat_id=target_chat,
            text=caption,
            reply_markup=reply_markup,
        )
        return
    image = BufferedInputFile(image_bytes, filename=f"{player.player_uid}.png")
    if message is not None:
        await message.answer_photo(photo=image, caption=caption, reply_markup=reply_markup)
        return
    target_bot = bot
    target_chat = chat_id
    if target_bot is None or target_chat is None:
        return
    await target_bot.send_photo(
        chat_id=target_chat,
        photo=image,
        caption=caption,
        reply_markup=reply_markup,
    )


@router.message(F.text == "🎒 Инвентарь")
async def show_inventory(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if player.health <= 0:
        await show_death_screen(message, player)
        return
    if await reject_if_busy(message, player.telegram_id):
        return
    await message.answer(
        action_result_text(
            player.telegram_id,
            format_inventory(
                player,
                rating_points=int(get_storage().get_player_stats(player.telegram_id).get("rating_points", 0)),
                storage=get_storage(),
            ),
        ),
        reply_markup=inventory_equipment_keyboard(money=player.money),
    )


@router.callback_query(F.data == "inventory:open")
async def open_inventory_callback(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    if player.health <= 0:
        await show_death_screen(callback, player, bot=callback.bot)
        return
    await edit_menu_message(
        callback,
        format_inventory(
            player,
            rating_points=int(get_storage().get_player_stats(player.telegram_id).get("rating_points", 0)),
            storage=get_storage(),
        ),
        inventory_equipment_keyboard(money=player.money),
    )


@router.callback_query(F.data == "inventory:consumables")
async def open_inventory_consumables_callback(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    if player.health <= 0:
        await show_death_screen(callback, player, bot=callback.bot)
        return
    await edit_menu_message(
        callback,
        "🧰 Расходники\nВыбери предмет для использования:",
        inventory_consumables_keyboard(),
    )


def _stash_menu_payload(storage, player) -> tuple[str, object]:
    home = faction_home_base(player.faction)
    at_home = player.location == home and not bool(player.travel_destination)
    text = format_personal_stash(storage, player.telegram_id)
    if at_home:
        text += (
            f"\n\nТы на базе «{home}».\n"
            "Схрон сохраняет вещи при смерти (мутанты берут только рюкзак)."
        )
    else:
        text += (
            f"\n\nСхрон открывается только на домашней базе «{home}».\n"
            f"Сейчас ты в «{player.location}»."
        )
    return text, personal_stash_menu_keyboard(at_home=at_home)


@router.callback_query(F.data == "stash:menu")
async def stash_menu_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    if player.health <= 0:
        await show_death_screen(callback, player, bot=callback.bot)
        return
    text, keyboard = _stash_menu_payload(storage, player)
    await edit_menu_message(callback, text, keyboard)


@router.callback_query(F.data.startswith("stash:putlist:"))
async def stash_put_list_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    try:
        page = int((callback.data or "").rsplit(":", 1)[1])
    except ValueError:
        page = 0
    buttons, safe_page, total_pages = list_stash_deposit_buttons(player, page=page)
    if not buttons:
        await callback.answer("Инвентарь пуст.", show_alert=True)
        return
    await edit_menu_message(
        callback,
        "📥 Что положить в хабар?\nВыбери предмет, затем количество.",
        personal_stash_items_keyboard(
            buttons,
            page=safe_page,
            total_pages=total_pages,
            page_prefix="stash:putlist",
        ),
    )


@router.callback_query(F.data.startswith("stash:takelist:"))
async def stash_take_list_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    try:
        page = int((callback.data or "").rsplit(":", 1)[1])
    except ValueError:
        page = 0
    buttons, safe_page, total_pages = list_stash_withdraw_buttons(
        storage, player.telegram_id, page=page
    )
    if not buttons:
        await callback.answer("Схрон пуст.", show_alert=True)
        return
    await edit_menu_message(
        callback,
        "📤 Что забрать из хабара?\nВыбери предмет, затем количество.",
        personal_stash_items_keyboard(
            buttons,
            page=safe_page,
            total_pages=total_pages,
            page_prefix="stash:takelist",
        ),
    )


@router.callback_query(F.data.startswith("stash:put:"))
async def stash_put_pick_callback(callback: CallbackQuery) -> None:
    # stash:put:<item_key>
    item_key = (callback.data or "").removeprefix("stash:put:").strip()
    if not item_key or item_key.startswith("list:"):
        return
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    have = int(player.inventory.get(item_key, 0))
    if have <= 0:
        await callback.answer("Этого предмета уже нет.", show_alert=True)
        return
    from app.game_logic import ITEM_LABELS

    await edit_menu_message(
        callback,
        f"📥 В хабар: {ITEM_LABELS.get(item_key, item_key)}\nСколько положить? (есть {have})",
        personal_stash_amount_keyboard("put", item_key, have),
    )


@router.callback_query(F.data.startswith("stash:take:"))
async def stash_take_pick_callback(callback: CallbackQuery) -> None:
    item_key = (callback.data or "").removeprefix("stash:take:").strip()
    if not item_key or item_key.startswith("list:"):
        return
    storage = get_storage()
    have = int(storage.get_personal_stash(callback.from_user.id).get(item_key, 0))
    if have <= 0:
        await callback.answer("Этого предмета уже нет в хабаре.", show_alert=True)
        return
    from app.game_logic import ITEM_LABELS

    await edit_menu_message(
        callback,
        f"📤 Из хабара: {ITEM_LABELS.get(item_key, item_key)}\nСколько забрать? (есть {have})",
        personal_stash_amount_keyboard("take", item_key, have),
    )


@router.callback_query(F.data.startswith("stash:putqty:"))
async def stash_put_qty_callback(callback: CallbackQuery) -> None:
    # stash:putqty:<item_key>:<qty>
    parts = (callback.data or "").split(":")
    if len(parts) < 4:
        await callback.answer("Некорректное количество.", show_alert=True)
        return
    item_key = parts[2]
    try:
        qty = int(parts[3])
    except ValueError:
        await callback.answer("Некорректное количество.", show_alert=True)
        return
    result = deposit_to_personal_stash(get_storage(), callback.from_user.id, item_key, qty)
    await reply_action_result(callback, result.text)
    if result.ok:
        storage = get_storage()
        player = storage.get_character(callback.from_user.id, refresh_energy=False)
        if player is not None:
            text, keyboard = _stash_menu_payload(storage, player)
            await edit_menu_message(callback, text, keyboard, answer_callback=False)


@router.callback_query(F.data.startswith("stash:takeqty:"))
async def stash_take_qty_callback(callback: CallbackQuery) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) < 4:
        await callback.answer("Некорректное количество.", show_alert=True)
        return
    item_key = parts[2]
    try:
        qty = int(parts[3])
    except ValueError:
        await callback.answer("Некорректное количество.", show_alert=True)
        return
    result = withdraw_from_personal_stash(get_storage(), callback.from_user.id, item_key, qty)
    await reply_action_result(callback, result.text)
    if result.ok:
        storage = get_storage()
        player = storage.get_character(callback.from_user.id, refresh_energy=False)
        if player is not None:
            text, keyboard = _stash_menu_payload(storage, player)
            await edit_menu_message(callback, text, keyboard, answer_callback=False)


@router.callback_query(F.data == "respawn:base")
async def respawn_base_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    from app.player_busy import recover_stuck_player

    recover_stuck_player(storage, callback.from_user.id, force_clear=True)
    result = respawn_character(storage, callback.from_user.id)
    await reply_action_result(callback, result.text)
    if result.ok:
        player = storage.get_character(callback.from_user.id, refresh_energy=False)
        if player is not None:
            if callback.message is not None:
                await callback.message.answer(
                    "С возвращением в Зону.",
                    reply_markup=main_menu_keyboard(),
                )
                await send_profile_snapshot(callback.message, player)
            elif callback.bot is not None:
                await callback.bot.send_message(
                    callback.from_user.id,
                    "С возвращением в Зону.",
                    reply_markup=main_menu_keyboard(),
                )
                await send_profile_snapshot(
                    None,
                    player,
                    bot=callback.bot,
                    chat_id=callback.from_user.id,
                )



@router.message(F.text == "🧾 Профиль")
async def show_profile(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if player.health <= 0:
        await show_death_screen(message, player)
        return
    await send_profile_snapshot(message, player, reply_markup=_pda_keyboard_for(player))


@router.message(F.text == "✏️ Сменить ник")
async def start_nick_rename(message: Message, state: FSMContext) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if player.health <= 0:
        await show_death_screen(message, player)
        return
    import app.game_logic as gl

    used = gl._nick_rename_used(get_storage(), message.from_user.id)
    if used:
        hint = (
            f"Смена прозвища стоит {gl.NICK_RENAME_COST} RU. У тебя {int(player.money or 0)} RU.\n"
            "Введи новое прозвище текстом (отмена — /cancel)."
        )
    else:
        hint = (
            "Первая смена прозвища — бесплатно.\n"
            "Введи новое прозвище текстом (отмена — /cancel)."
        )
    await state.set_state(Registration.nick_rename)
    await message.answer(hint)


@router.message(Registration.nick_rename)
async def process_nick_rename(message: Message, state: FSMContext) -> None:
    from app.game_logic import change_nickname

    if (message.text or "").strip().lower() in ("/cancel", "cancel", "отмена"):
        await state.clear()
        await message.answer("Смена ника отменена.")
        return
    result = change_nickname(get_storage(), message.from_user.id, message.text or "")
    if result.ok:
        await state.clear()
        await message.answer(result.text, reply_markup=_pda_keyboard_for(get_storage().get_character(message.from_user.id, refresh_energy=False)))
    else:
        await message.answer(result.text)


def _enemy_base_block(storage, player) -> str | None:
    """Запрет покупать на территории вражеской группировки: текст или None."""
    if player is None or not player.faction:
        return None
    loc = storage.get_location(str(player.location))
    owner = str((loc or {}).get("controlled_by") or "")
    if not owner or owner == player.faction:
        return None
    try:
        if storage.are_factions_allied(player.faction, owner):
            return None
    except Exception:
        pass
    return f"⛔ Это территория группировки «{owner}» — чужим здесь не торгуют."


@router.message(F.text == "🛒 Торговец")
async def show_trader(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if player.health <= 0:
        await show_death_screen(message, player)
        return
    if await reject_if_busy(message, player.telegram_id):
        return
    block = _enemy_base_block(get_storage(), player)
    if block:
        await message.answer(block)
        return
    await message.answer(
        _trader_text(message.from_user.id, "Торговая зона. Выбери специалиста:"),
        reply_markup=trader_keyboard(player.faction),
    )


@router.callback_query(F.data == "trade:menu:buy")
async def show_buy_menu(callback: CallbackQuery) -> None:
    # Совместимость со старой кнопкой «Покупка» → бармен.
    storage = get_storage()
    await edit_menu_message(
        callback,
        _trader_text(
            callback.from_user.id,
            _vendor_intro(storage, callback.from_user.id, "barkeep"),
        ),
        barkeep_menu_keyboard(_errand_row_for(storage, callback.from_user.id, "barkeep")),
    )


@router.callback_query(F.data == "trade:vendor:barkeep")
async def show_barkeep(callback: CallbackQuery) -> None:
    storage = get_storage()
    await edit_menu_message(
        callback,
        _trader_text(
            callback.from_user.id,
            _vendor_intro(storage, callback.from_user.id, "barkeep"),
        ),
        barkeep_menu_keyboard(_errand_row_for(storage, callback.from_user.id, "barkeep")),
    )


@router.callback_query(F.data == "trade:vendor:medic")
async def show_medic(callback: CallbackQuery) -> None:
    storage = get_storage()
    await edit_menu_message(
        callback,
        _trader_text(
            callback.from_user.id,
            _vendor_intro(storage, callback.from_user.id, "medic"),
        ),
        medic_menu_keyboard(_errand_row_for(storage, callback.from_user.id, "medic")),
    )


@router.callback_query(F.data == "trade:medic:heal")
async def medic_heal_callback(callback: CallbackQuery) -> None:
    from app.vendors import medic_heal

    result = medic_heal(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data.startswith("errand:open:"))
async def errand_open_callback(callback: CallbackQuery) -> None:
    vendor = (callback.data or "").split(":")[-1]
    from app.vendor_errands import get_active_errand, errand_cooldown_ready_at, errand_summary, _item_label
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    active = get_active_errand(storage, callback.from_user.id)
    lines = []
    if active and str(active.get("vendor")) == vendor:
        item_key = str(active.get("item_key"))
        need = int(active.get("need") or 1)
        have = int((getattr(player, "inventory", None) or {}).get(item_key, 0))
        lines.append("📋 Активное поручение:")
        lines.append(errand_summary(active))
        lines.append(f"У тебя: {_item_label(item_key)} ×{have} из {need}.")
        can_turnin = have >= need
        has_active = True
    elif active:
        lines.append("📋 У тебя уже есть поручение у другого торговца. Сначала закрой его.")
        has_active = False
        can_turnin = False
    else:
        ready = errand_cooldown_ready_at(storage, callback.from_user.id, vendor)
        if ready is not None:
            from datetime import datetime, timezone
            left = max(1, int((ready - datetime.now(timezone.utc)).total_seconds()))
            hrs = left // 3600
            mins = (left % 3600) // 60
            lines.append(f"⏳ Этот торговец выдаст новое поручение через {hrs} ч {mins} мин.")
            has_active = False
            can_turnin = False
        else:
            lines.append("📋 Торговец готов дать поручение: принеси нужные предметы и получи награду.")
            has_active = False
            can_turnin = False
    await edit_menu_message(callback, chr(10).join(lines), errand_menu_keyboard(vendor, has_active=has_active, can_turnin=can_turnin))


@router.callback_query(F.data.startswith("errand:take:"))
async def errand_take_callback(callback: CallbackQuery) -> None:
    vendor = (callback.data or "").split(":")[-1]
    from app.vendor_errands import take_errand
    result = take_errand(get_storage(), callback.from_user.id, vendor)
    await reply_action_result(callback, result.text, ephemeral=not result.ok)
    if result.ok:
        await errand_open_callback(callback)


@router.callback_query(F.data.startswith("errand:turnin:"))
async def errand_turnin_callback(callback: CallbackQuery) -> None:
    vendor = (callback.data or "").split(":")[-1]
    from app.vendor_errands import turn_in_errand
    result = turn_in_errand(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)
    await errand_open_callback(callback)


@router.callback_query(F.data.startswith("errand:cancel:"))
async def errand_cancel_callback(callback: CallbackQuery) -> None:
    vendor = (callback.data or "").split(":")[-1]
    from app.vendor_errands import cancel_errand
    result = cancel_errand(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)
    await errand_open_callback(callback)


def _tech_gear_hint(storage, telegram_id: int) -> str:
    try:
        player = storage.get_character(telegram_id, refresh_energy=False)
        if player is None:
            return ""
        from app.gear_constructor import gear_constructor_hint
        hint = gear_constructor_hint(player)
        if not hint:
            return ""
        return chr(10) + chr(10) + hint
    except Exception:
        return ""


@router.callback_query(F.data == "trade:vendor:tech")
async def show_tech(callback: CallbackQuery) -> None:
    storage = get_storage()
    from app.vendors import vendor_item_is_unlocked
    from app.game_logic import artifact_slot_upgrade_level, MAX_ARTIFACT_SLOT_UPGRADE_LEVELS

    can_upgrade = vendor_item_is_unlocked(storage, callback.from_user.id, "armor_upgrade")
    can_slot = vendor_item_is_unlocked(storage, callback.from_user.id, "artifact_slot")
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    slots_maxed = (artifact_slot_upgrade_level(player) >= MAX_ARTIFACT_SLOT_UPGRADE_LEVELS) if player is not None else False
    await edit_menu_message(
        callback,
        _trader_text(
            callback.from_user.id,
            _vendor_intro(storage, callback.from_user.id, "tech"),
        )
        + _tech_gear_hint(storage, callback.from_user.id),
        tech_menu_keyboard(can_buy_upgrade=can_upgrade, can_buy_artifact_slot=can_slot and not slots_maxed, errand_row=_errand_row_for(storage, callback.from_user.id, "tech")),
    )


def _errand_row_for(storage, telegram_id: int, vendor: str):
    from app.vendor_errands import get_active_errand, errand_cooldown_ready_at
    from app.keyboards import vendor_errand_row
    active = get_active_errand(storage, telegram_id)
    active_vendor = str(active.get("vendor")) if active else None
    ready = errand_cooldown_ready_at(storage, telegram_id, vendor)
    return vendor_errand_row(vendor, active_vendor=active_vendor, cooldown_ready_at=ready)


def _vendor_intro(storage, telegram_id: int, vendor: str) -> str:
    from app.vendors import vendor_assortment_blurb, VENDOR_TITLES

    title = VENDOR_TITLES.get(vendor, vendor)
    return f"«{title}».\n{vendor_assortment_blurb(storage, telegram_id, vendor)}"


@router.callback_query(F.data == "trade:menu:sell")
async def show_sell_menu(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    categories = trader_sell_categories_with_stock(player) if player is not None else []
    body = (
        "Продажа: выбери категорию.\nПоказаны только вещи, которые у тебя есть."
        if categories
        else "Продажа: нечего продавать торговцу."
    )
    await edit_menu_message(
        callback,
        _trader_text(callback.from_user.id, body),
        trader_sell_categories_keyboard(categories),
    )


@router.callback_query(F.data == "trade:menu:root")
async def show_trade_root(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    await edit_menu_message(
        callback,
        _trader_text(callback.from_user.id, "Торговая зона. Выбери специалиста:"),
        trader_keyboard(player.faction if player else None),
    )


def _trade_category_page(data: str | None, *, prefix: str) -> int:
    raw = data or ""
    if not raw.startswith(prefix):
        return 0
    tail = raw[len(prefix) :]
    if not tail:
        return 0
    if tail.startswith(":"):
        tail = tail[1:]
    try:
        return max(0, int(tail))
    except ValueError:
        return 0


def _sell_category_keyboard(player, category: str, page: int):
    items = list_owned_trader_sell_buttons(player, category) if player is not None else []
    if category == "consumables":
        return trader_sell_consumables_keyboard(items, page=page)
    if category == "trophies":
        return trader_sell_trophies_keyboard(items, page=page)
    if category == "gear":
        return trader_sell_gear_keyboard(items, page=page)
    if category == "armor":
        return trader_sell_armor_keyboard(items, page=page)
    if category == "weapons":
        return trader_sell_weapons_keyboard(items, page=page)
    return trader_sell_categories_keyboard()


def _barkeep_unlocked(storage, telegram_id: int):
    from app.vendors import get_vendor_tier, unlocked_vendor_item_keys

    return unlocked_vendor_item_keys("barkeep", get_vendor_tier(storage, telegram_id, "barkeep"))


@router.callback_query(
    F.data.startswith("trade:barkeep:food") | F.data.startswith("trade:buy:consumables")
)
async def show_barkeep_food(callback: CallbackQuery) -> None:
    storage = get_storage()
    page = _trade_category_page(callback.data, prefix="trade:barkeep:food")
    if (callback.data or "").startswith("trade:buy:consumables"):
        page = _trade_category_page(callback.data, prefix="trade:buy:consumables")
    await edit_menu_message(
        callback,
        _trader_text(
            callback.from_user.id,
            "Бармен — еда, вода и бытовые расходники.\nВыбери товар, затем количество.",
        ),
        barkeep_food_keyboard(page=page, unlocked_keys=_barkeep_unlocked(storage, callback.from_user.id)),
    )


@router.callback_query(
    F.data.startswith("trade:barkeep:gear") | F.data.startswith("trade:buy:gear")
)
async def show_barkeep_gear(callback: CallbackQuery) -> None:
    storage = get_storage()
    page = _trade_category_page(callback.data, prefix="trade:barkeep:gear")
    if (callback.data or "").startswith("trade:buy:gear"):
        page = _trade_category_page(callback.data, prefix="trade:buy:gear")
    await edit_menu_message(
        callback,
        _trader_text(
            callback.from_user.id,
            "Бармен — детекторы, транспорт, спальник, тайник.\n"
            "На кнопке: арт.% / скорость× / нагр.× / цена.",
        ),
        trader_buy_gear_keyboard(page=page, unlocked_keys=_barkeep_unlocked(storage, callback.from_user.id)),
    )


@router.callback_query(
    F.data.startswith("trade:barkeep:armor") | F.data.startswith("trade:buy:armor")
)
async def show_barkeep_armor(callback: CallbackQuery) -> None:
    storage = get_storage()
    page = _trade_category_page(callback.data, prefix="trade:barkeep:armor")
    if (callback.data or "").startswith("trade:buy:armor"):
        page = _trade_category_page(callback.data, prefix="trade:buy:armor")
    await edit_menu_message(
        callback,
        _trader_text(
            callback.from_user.id,
            "Бармен — броня и костюмы.\n"
            "На кнопке: сила · −N HP (всегда) · блок N% · цена.\n"
            "После покупки предмет в инвентаре.",
        ),
        trader_buy_armor_keyboard(page=page, unlocked_keys=_barkeep_unlocked(storage, callback.from_user.id)),
    )


@router.callback_query(
    F.data.startswith("trade:barkeep:weapons") | F.data.startswith("trade:buy:weapons")
)
async def show_barkeep_weapons(callback: CallbackQuery) -> None:
    storage = get_storage()
    page = _trade_category_page(callback.data, prefix="trade:barkeep:weapons")
    if (callback.data or "").startswith("trade:buy:weapons"):
        page = _trade_category_page(callback.data, prefix="trade:buy:weapons")
    await edit_menu_message(
        callback,
        _trader_text(
            callback.from_user.id,
            "Бармен — оружие.\n"
            "На кнопке: сила · д.N (дальность клеток) · цена.\n"
            "После покупки предмет в инвентаре.",
        ),
        trader_buy_weapons_keyboard(page=page, unlocked_keys=_barkeep_unlocked(storage, callback.from_user.id)),
    )


@router.callback_query(F.data.startswith("trade:medic:buy"))
async def show_medic_buy(callback: CallbackQuery) -> None:
    storage = get_storage()
    from app.vendors import get_vendor_tier, unlocked_vendor_item_keys

    page = _trade_category_page(callback.data, prefix="trade:medic:buy")
    unlocked = unlocked_vendor_item_keys("medic", get_vendor_tier(storage, callback.from_user.id, "medic"))
    await edit_menu_message(
        callback,
        _trader_text(
            callback.from_user.id,
            "Медик — аптечки и антирад.\nВыбери товар, затем количество.",
        ),
        medic_buy_keyboard(page=page, unlocked_keys=unlocked),
    )


@router.callback_query(F.data.startswith("trade:tech:buy"))
async def show_tech_buy(callback: CallbackQuery) -> None:
    storage = get_storage()
    from app.vendors import get_vendor_tier, unlocked_vendor_item_keys

    page = _trade_category_page(callback.data, prefix="trade:tech:buy")
    unlocked = unlocked_vendor_item_keys("tech", get_vendor_tier(storage, callback.from_user.id, "tech"))
    await edit_menu_message(
        callback,
        _trader_text(
            callback.from_user.id,
            "Техник — закись азота (N2O): ÷2 время перехода.\nВыбери товар, затем количество.",
        ),
        tech_supplies_keyboard(page=page, unlocked_keys=unlocked),
    )


@router.callback_query(F.data.startswith("trade:upgrade:"))
async def vendor_upgrade_callback(callback: CallbackQuery) -> None:
    from app.vendors import (
        VENDOR_KEYS,
        VENDOR_TIER_MAX,
        VENDOR_STAGE_LABELS,
        current_rep_need,
        get_vendor_tier,
        vendor_assortment_blurb,
    )

    raw = callback.data or ""
    parts = raw.split(":")
    vendor = parts[2] if len(parts) >= 3 else ""
    if vendor not in VENDOR_KEYS:
        await safe_callback_answer(callback, "Неизвестный специалист.", show_alert=True)
        return
    storage = get_storage()
    tid = callback.from_user.id
    tier = get_vendor_tier(storage, tid, vendor)
    body = vendor_assortment_blurb(storage, tid, vendor)
    if tier < VENDOR_TIER_MAX:
        nxt = tier + 1
        nxt_label = VENDOR_STAGE_LABELS.get(vendor, {}).get(nxt, f"этап {nxt}")
        need = current_rep_need(tier)
        body += (
            f"\n\nЭтап {nxt}/{VENDOR_TIER_MAX} ({nxt_label}) открывается сам "
            f"при {need} авторитета за задания у этого торговца. Покупать этап не нужно."
        )
    await edit_menu_message(
        callback,
        _trader_text(tid, body),
        vendor_upgrade_keyboard(vendor),
    )


@router.callback_query(F.data == "trade:buy:repair")
async def show_buy_repair(callback: CallbackQuery) -> None:
    # Совместимость → техник.
    storage = get_storage()
    from app.vendors import vendor_item_is_unlocked

    can_upgrade = vendor_item_is_unlocked(storage, callback.from_user.id, "armor_upgrade")
    can_slot = vendor_item_is_unlocked(storage, callback.from_user.id, "artifact_slot")
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    from app.game_logic import artifact_slot_upgrade_level, MAX_ARTIFACT_SLOT_UPGRADE_LEVELS

    slots_maxed = (artifact_slot_upgrade_level(player) >= MAX_ARTIFACT_SLOT_UPGRADE_LEVELS) if player is not None else False
    await edit_menu_message(
        callback,
        _trader_text(
            callback.from_user.id,
            _vendor_intro(storage, callback.from_user.id, "tech"),
        )
        + _tech_gear_hint(storage, callback.from_user.id),
        tech_menu_keyboard(can_buy_upgrade=can_upgrade, can_buy_artifact_slot=can_slot and not slots_maxed, errand_row=_errand_row_for(storage, callback.from_user.id, "tech")),
    )


@router.callback_query(F.data.startswith("trade:sell:consumables"))
async def show_sell_consumables(callback: CallbackQuery) -> None:
    page = _trade_category_page(callback.data, prefix="trade:sell:consumables")
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    await edit_menu_message(
        callback,
        _trader_text(callback.from_user.id, "Продажа расходников (только то, что есть):"),
        _sell_category_keyboard(player, "consumables", page),
    )


@router.callback_query(F.data.startswith("trade:sell:trophies"))
async def show_sell_trophies(callback: CallbackQuery) -> None:
    page = _trade_category_page(callback.data, prefix="trade:sell:trophies")
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    await edit_menu_message(
        callback,
        _trader_text(callback.from_user.id, "Продажа трофеев (только то, что есть):"),
        _sell_category_keyboard(player, "trophies", page),
    )


@router.callback_query(F.data.startswith("trade:sell:gear"))
async def show_sell_gear(callback: CallbackQuery) -> None:
    # Keep old nested armor alias working: trade:sell:gear:armor
    raw = callback.data or ""
    if raw == "trade:sell:gear:armor" or raw.startswith("trade:sell:gear:armor:"):
        page = _trade_category_page(raw, prefix="trade:sell:gear:armor")
        player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
        await edit_menu_message(
            callback,
            _trader_text(callback.from_user.id, "Продажа брони и костюмов (только то, что есть):"),
            _sell_category_keyboard(player, "armor", page),
        )
        return
    page = _trade_category_page(callback.data, prefix="trade:sell:gear")
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    await edit_menu_message(
        callback,
        _trader_text(callback.from_user.id, "Продажа снаряжения (только то, что есть):"),
        _sell_category_keyboard(player, "gear", page),
    )


@router.callback_query(F.data.startswith("trade:sell:armor"))
async def show_sell_armor_alias_callback(callback: CallbackQuery) -> None:
    page = _trade_category_page(callback.data, prefix="trade:sell:armor")
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    await edit_menu_message(
        callback,
        _trader_text(callback.from_user.id, "Продажа брони и костюмов (только то, что есть):"),
        _sell_category_keyboard(player, "armor", page),
    )


@router.callback_query(F.data.startswith("trade:sell:weapons"))
async def show_sell_weapons(callback: CallbackQuery) -> None:
    page = _trade_category_page(callback.data, prefix="trade:sell:weapons")
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    await edit_menu_message(
        callback,
        _trader_text(callback.from_user.id, "Продажа оружия (только то, что есть):"),
        _sell_category_keyboard(player, "weapons", page),
    )


@router.callback_query(F.data.startswith("buyqty:"))
async def show_buy_consumable_qty(callback: CallbackQuery) -> None:
    item_key = (callback.data or "").split(":", maxsplit=1)[1]
    item = SHOP_ITEMS.get(item_key)
    if item is None or item_key not in BULK_BUY_ITEM_KEYS or int(item.get("buy_price", 0)) <= 0:
        await reply_action_result(callback, "Такого товара нельзя купить пачкой.")
        return
    title = str(item["name"])
    unit_price = int(item["buy_price"])
    if item_key == "stash_case":
        qty_keyboard = buy_item_qty_keyboard(
            item_key,
            unit_price=unit_price,
            back_callback="trade:buy:gear:0",
            back_text="⬅️ Назад",
        )
    else:
        qty_keyboard = trader_buy_consumable_qty_keyboard(item_key, unit_price=unit_price, title=title)
    await edit_menu_message(
        callback,
        _trader_text(callback.from_user.id, f"Покупка: {title}\nЦена за 1 шт.: {unit_price} RU\nВыбери количество:"),
        qty_keyboard,
    )


@router.callback_query(F.data.startswith("invbuyqty:"))
async def show_inventory_buy_qty(callback: CallbackQuery) -> None:
    item_key = (callback.data or "").split(":", maxsplit=1)[1]
    item = SHOP_ITEMS.get(item_key)
    if item is None or item_key not in BULK_BUY_ITEM_KEYS or int(item.get("buy_price", 0)) <= 0:
        await reply_action_result(callback, "Этот предмет нельзя купить пачкой из инвентаря.")
        return
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    title = str(item["name"])
    unit_price = int(item["buy_price"])
    text = (
        f"Покупка: {title}\n"
        f"Цена за 1 шт.: {unit_price} RU\n"
        f"Баланс: {player.money:,} RU\n"
        f"Выбери количество:"
    )
    await edit_menu_message(
        callback,
        text,
        buy_item_qty_keyboard(
            item_key,
            unit_price=unit_price,
            back_callback="inventory:open",
            back_text="⬅️ Назад в инвентарь",
            buy_prefix="invbuy",
        ),
    )


@router.callback_query(F.data.startswith("invbuy:"))
async def handle_inventory_bulk_buy(callback: CallbackQuery) -> None:
    raw = (callback.data or "").split(":")
    # invbuy:<item>:<amount>
    if len(raw) < 3 or not raw[1]:
        await reply_action_result(callback, "Некорректная покупка.")
        return
    item_key = raw[1]
    try:
        amount = max(1, int(raw[2]))
    except ValueError:
        await reply_action_result(callback, "Некорректное количество.")
        return
    db = get_storage()
    result = buy_item(db, callback.from_user.id, item_key, amount=amount)
    await reply_action_result(callback, result.text)
    if result.ok:
        player = db.get_character(callback.from_user.id, refresh_energy=False)
        if player is not None:
            try:
                await edit_menu_message(
                    callback,
                    format_inventory(
                        player,
                        rating_points=int(db.get_player_stats(player.telegram_id).get("rating_points", 0)),
                        storage=db,
                    ),
                    inventory_equipment_keyboard(money=player.money),
                    answer_callback=False,
                )
            except TelegramBadRequest:
                pass


@router.callback_query(F.data.startswith("buy:"))
async def handle_buy(callback: CallbackQuery) -> None:
    raw = (callback.data or "").split(":")
    # buy:<item> или buy:<item>:<amount>
    if len(raw) < 2 or not raw[1]:
        await reply_action_result(callback, "Некорректная покупка.")
        return
    item_key = raw[1]
    amount = 1
    if len(raw) >= 3:
        try:
            amount = max(1, int(raw[2]))
        except ValueError:
            await reply_action_result(callback, "Некорректное количество.")
            return
    db = get_storage()
    result = buy_item(db, callback.from_user.id, item_key, amount=amount)
    payload = result.payload or {}
    if result.ok and item_key == "stash_coordinates":
        image = payload.get("stash_image")
        if image and payload.get("stash_active"):
            await _send_or_edit_stash_frame(
                callback,
                image_bytes=image,
                caption=str(payload.get("caption") or result.text),
                note=result.text if payload.get("stash_started") else None,
            )
            return
    await reply_action_result(callback, result.text)
    if result.ok and item_key == "truck":
        player = db.get_character(callback.from_user.id, refresh_energy=False)
        if player is not None:
            await send_profile_snapshot(callback.message, player)


@router.callback_query(F.data.startswith("sell:"))
async def handle_sell(callback: CallbackQuery) -> None:
    item_key = (callback.data or "").split(":", maxsplit=1)[1]
    result = sell_item(get_storage(), callback.from_user.id, item_key)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "repair:weapon")
async def repair_weapon_callback(callback: CallbackQuery) -> None:
    result = repair_gear(get_storage(), callback.from_user.id, "weapon")
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "repair:armor")
async def repair_armor_callback(callback: CallbackQuery) -> None:
    result = repair_gear(get_storage(), callback.from_user.id, "armor")
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "upgrade:armor")
async def upgrade_armor_callback(callback: CallbackQuery) -> None:
    result = upgrade_armor(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "upgrade:artifact_slot")
async def upgrade_artifact_slot_callback(callback: CallbackQuery) -> None:
    result = buy_item(get_storage(), callback.from_user.id, "artifact_slot")
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "repair:truck")
async def repair_truck_callback(callback: CallbackQuery) -> None:
    result = repair_truck(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "repair:niva")
async def repair_niva_callback(callback: CallbackQuery) -> None:
    result = repair_niva(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "tech:repair:artifacts")
async def tech_repair_artifacts_callback(callback: CallbackQuery) -> None:
    from app.artifact_features import repair_equipped_artifacts

    result = repair_equipped_artifacts(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "tech:insurance:buy")
async def tech_insurance_callback(callback: CallbackQuery) -> None:
    from app.artifact_features import buy_artifact_insurance

    result = buy_artifact_insurance(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "tech:craft:menu")
async def tech_craft_menu_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    from app.game_logic import ARTIFACT_JUNK_KEYS, ITEM_LABELS

    junk_items = [
        (key, ITEM_LABELS.get(key, key), int(player.inventory.get(key, 0)))
        for key in ARTIFACT_JUNK_KEYS
        if int(player.inventory.get(key, 0)) > 0
    ]
    if len(junk_items) < 2:
        await callback.answer("Нужно минимум 2 разных типа мусора.", show_alert=True)
        return
    await edit_menu_message(
        callback,
        "🔬 Крафт артефакта\nВыбери первый мусорный артефакт (750 RU, шанс 15%):",
        tech_craft_junk_keyboard(junk_items, stage="a"),
    )


@router.callback_query(F.data.startswith("tech:craft:a:"))
async def tech_craft_first_callback(callback: CallbackQuery) -> None:
    first_key = (callback.data or "").split(":", maxsplit=3)[3]
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    from app.game_logic import ARTIFACT_JUNK_KEYS, ITEM_LABELS

    junk_items = [
        (key, ITEM_LABELS.get(key, key), int(player.inventory.get(key, 0)))
        for key in ARTIFACT_JUNK_KEYS
        if int(player.inventory.get(key, 0)) > 0 and key != first_key
    ]
    if not junk_items:
        await callback.answer("Нужен второй тип мусора.", show_alert=True)
        return
    await edit_menu_message(
        callback,
        f"Первый: {ITEM_LABELS.get(first_key, first_key)}\nВыбери второй мусор:",
        tech_craft_junk_keyboard(junk_items, stage="b", first_key=first_key),
    )


@router.callback_query(F.data.startswith("tech:craft:b:"))
async def tech_craft_second_callback(callback: CallbackQuery) -> None:
    parts_raw = (callback.data or "").split(":")
    if len(parts_raw) < 4:
        await safe_callback_answer(callback, "Некорректный предмет.", show_alert=True)
        return
    first_key = parts_raw[3]
    second_key = parts_raw[4]
    from app.artifact_features import craft_artifact_from_junk

    result = craft_artifact_from_junk(get_storage(), callback.from_user.id, first_key, second_key)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "tech:craft:predel")
async def tech_craft_predel_callback(callback: CallbackQuery) -> None:
    from app.artifact_features import combine_predel_artifact

    result = combine_predel_artifact(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)
@router.callback_query(F.data == "tech:gear:menu")
async def tech_gear_menu_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    from app.gear_constructor import GEAR_BLUEPRINTS, blueprint_label, can_assemble_blueprint, GEAR_PART_KEYS
    from app.game_logic import ITEM_LABELS
    from app.keyboards import gear_constructor_keyboard
    sep = ", "
    mult = chr(215)
    parts_line = sep.join(ITEM_LABELS.get(k, k) + " " + mult + str(int(player.inventory.get(k, 0))) for k in GEAR_PART_KEYS if int(player.inventory.get(k, 0)) > 0)
    if not parts_line:
        parts_line = "нет деталей"
    blueprints = [(bp, blueprint_label(bp), can_assemble_blueprint(player, bp)) for bp in GEAR_BLUEPRINTS]
    from app.gear_constructor import blueprint_requirements_lines

    req_lines = blueprint_requirements_lines()
    head = chr(129513) + " Конструктор снаряжения"
    body1 = "Собери оружие или броню из деталей. Детали падают с врагов (в бою и руинах)."
    body2 = "Твои детали: " + parts_line
    body3 = "Нужно для чертежей:"
    text = "\n".join([head, body1, "", body2, "", body3] + req_lines + ["", "Выбери чертёж:"])
    await edit_menu_message(callback, text, gear_constructor_keyboard(blueprints))


@router.callback_query(F.data.startswith("tech:gear:build:"))
async def tech_gear_build_callback(callback: CallbackQuery) -> None:
    bp_key = (callback.data or "").split(":", maxsplit=3)[3]
    from app.gear_constructor import assemble_gear
    result = assemble_gear(get_storage(), callback.from_user.id, bp_key)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "equip:root")
async def equip_root_callback(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    if player.health <= 0:
        await show_death_screen(callback, player, bot=callback.bot)
        return
    text, items = build_equip_root_text(player)
    inv_upgrades = int(player.inventory.get("armor_upgrade", 0))
    installed = 0
    try:
        installed = max(0, int(player.equipment.get("armor_upgrade_level", 0)))
    except (TypeError, ValueError):
        installed = 0
    await edit_menu_message(
        callback,
        text,
        equip_root_keyboard(
            items,
            can_install_upgrade=inv_upgrades > 0,
            can_remove_upgrade=installed > 0,
        ),
    )


@router.callback_query(F.data == "equip:upgrade:install")
async def equip_upgrade_install_callback(callback: CallbackQuery) -> None:
    db = get_storage()
    result = install_armor_upgrade(db, callback.from_user.id)
    await reply_action_result(callback, result.text)
    player = db.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or callback.message is None:
        return
    text, items = build_equip_root_text(player)
    inv_upgrades = int(player.inventory.get("armor_upgrade", 0))
    try:
        installed = max(0, int(player.equipment.get("armor_upgrade_level", 0)))
    except (TypeError, ValueError):
        installed = 0
    try:
        await callback.message.edit_text(
            text,
            reply_markup=equip_root_keyboard(
                items,
                can_install_upgrade=inv_upgrades > 0,
                can_remove_upgrade=installed > 0,
            ),
        )
    except TelegramBadRequest:
        pass


@router.callback_query(F.data == "equip:upgrade:remove")
async def equip_upgrade_remove_callback(callback: CallbackQuery) -> None:
    db = get_storage()
    result = unequip_armor_upgrade(db, callback.from_user.id)
    await reply_action_result(callback, result.text)
    player = db.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or callback.message is None:
        return
    text, items = build_equip_root_text(player)
    inv_upgrades = int(player.inventory.get("armor_upgrade", 0))
    try:
        installed = max(0, int(player.equipment.get("armor_upgrade_level", 0)))
    except (TypeError, ValueError):
        installed = 0
    try:
        await callback.message.edit_text(
            text,
            reply_markup=equip_root_keyboard(
                items,
                can_install_upgrade=inv_upgrades > 0,
                can_remove_upgrade=installed > 0,
            ),
        )
    except TelegramBadRequest:
        pass


@router.callback_query(F.data.startswith("equip:slot:"))
async def equip_slot_page_callback(callback: CallbackQuery) -> None:
    parts = (callback.data or "").split(":")
    # equip:slot:<slot>:<page>
    if len(parts) < 4:
        await callback.answer("Некорректная категория.", show_alert=True)
        return
    slot = parts[2]
    try:
        page = int(parts[3])
    except ValueError:
        page = 0
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    text, safe_slot, safe_page, total_pages, options = build_equip_slot_page(player, slot, page)
    from app.game_logic import has_any_equipped_artifact

    await edit_menu_message(
        callback,
        text,
        equip_slot_page_keyboard(
            safe_slot,
            page=safe_page,
            total_pages=total_pages,
            options=options,
            can_unequip_artifact=safe_slot == "artifact" and has_any_equipped_artifact(player),
        ),
    )


@router.callback_query(F.data.startswith("equip:put:"))
async def equip_put_callback(callback: CallbackQuery) -> None:
    parts = (callback.data or "").split(":")
    # equip:put:<slot>:<item_key>
    if len(parts) < 4:
        await callback.answer("Некорректный предмет.", show_alert=True)
        return
    slot = parts[2]
    item_key = parts[3]
    db = get_storage()
    player = db.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    if slot == "weapon":
        result = equip_weapon(db, callback.from_user.id, item_key)
    elif slot == "armor":
        result = equip_armor(db, callback.from_user.id, item_key)
    elif slot == "artifact":
        from app.game_logic import ARTIFACT_EQUIP_SLOT_KEYS, max_artifact_slots

        cap = max_artifact_slots(player)
        if cap > 1:
            await edit_menu_message(
                callback,
                f"Куда надеть {ITEM_LABELS.get(item_key, item_key)}?",
                equip_artifact_slot_picker_keyboard(item_key, cap),
            )
            return
        result = equip_artifact(db, callback.from_user.id, item_key)
    else:
        await callback.answer("Неизвестная категория.", show_alert=True)
        return

    await reply_action_result(callback, result.text)
    player = db.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        return
    text, safe_slot, safe_page, total_pages, options = build_equip_slot_page(player, slot, 0)
    from app.game_logic import has_any_equipped_artifact

    if callback.message is not None:
        try:
            await callback.message.edit_text(
                text,
                reply_markup=equip_slot_page_keyboard(
                    safe_slot,
                    page=safe_page,
                    total_pages=total_pages,
                    options=options,
                    can_unequip_artifact=safe_slot == "artifact" and has_any_equipped_artifact(player),
                ),
            )
        except TelegramBadRequest:
            pass
    if result.ok:
        await send_profile_snapshot(callback.message, player)


@router.callback_query(F.data.startswith("equip:pick:artifact:"))
async def equip_artifact_pick_callback(callback: CallbackQuery) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) < 5:
        await callback.answer("Некорректный слот.", show_alert=True)
        return
    try:
        slot_idx = int(parts[3])
    except ValueError:
        await callback.answer("Некорректный слот.", show_alert=True)
        return
    item_key = parts[4]
    from app.game_logic import ARTIFACT_EQUIP_SLOT_KEYS

    if slot_idx < 1 or slot_idx > len(ARTIFACT_EQUIP_SLOT_KEYS):
        await callback.answer("Некорректный слот.", show_alert=True)
        return
    target_slot = ARTIFACT_EQUIP_SLOT_KEYS[slot_idx - 1]
    db = get_storage()
    result = equip_artifact(db, callback.from_user.id, item_key, target_slot=target_slot)
    await reply_action_result(callback, result.text)
    player = db.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        return
    text, safe_slot, safe_page, total_pages, options = build_equip_slot_page(player, "artifact", 0)
    from app.game_logic import has_any_equipped_artifact

    await edit_menu_message(
        callback,
        text,
        equip_slot_page_keyboard(
            safe_slot,
            page=safe_page,
            total_pages=total_pages,
            options=options,
            can_unequip_artifact=has_any_equipped_artifact(player),
        ),
    )
    if result.ok:
        await send_profile_snapshot(callback.message, player)


@router.callback_query(F.data == "equip:menu:artifact")
async def equip_artifact_menu_callback(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    text, safe_slot, safe_page, total_pages, options = build_equip_slot_page(player, "artifact", 0)
    from app.game_logic import has_any_equipped_artifact

    await edit_menu_message(
        callback,
        text,
        equip_slot_page_keyboard(
            safe_slot,
            page=safe_page,
            total_pages=total_pages,
            options=options,
            can_unequip_artifact=has_any_equipped_artifact(player),
        ),
    )


@router.callback_query(F.data == "equip:unequip:artifact")
async def unequip_artifact_callback(callback: CallbackQuery) -> None:
    db = get_storage()
    result = unequip_artifact(db, callback.from_user.id)
    await reply_action_result(callback, result.text)
    player = db.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        return
    text, safe_slot, safe_page, total_pages, options = build_equip_slot_page(player, "artifact", 0)
    from app.game_logic import has_any_equipped_artifact

    if callback.message is not None:
        try:
            await callback.message.edit_text(
                text,
                reply_markup=equip_slot_page_keyboard(
                    safe_slot,
                    page=safe_page,
                    total_pages=total_pages,
                    options=options,
                    can_unequip_artifact=has_any_equipped_artifact(player),
                ),
            )
        except TelegramBadRequest:
            pass


@router.callback_query(F.data == "equip:artifact")
async def equip_artifact_legacy_callback(callback: CallbackQuery) -> None:
    # Старый callback → меню выбора артефактов.
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    text, safe_slot, safe_page, total_pages, options = build_equip_slot_page(player, "artifact", 0)
    from app.game_logic import has_any_equipped_artifact

    await edit_menu_message(
        callback,
        text,
        equip_slot_page_keyboard(
            safe_slot,
            page=safe_page,
            total_pages=total_pages,
            options=options,
            can_unequip_artifact=has_any_equipped_artifact(player),
        ),
    )


@router.callback_query(F.data == "equip:menu:weapon")
async def equip_weapon_menu_callback(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    text, safe_slot, safe_page, total_pages, options = build_equip_slot_page(player, "weapon", 0)
    await edit_menu_message(
        callback,
        text,
        equip_slot_page_keyboard(
            safe_slot,
            page=safe_page,
            total_pages=total_pages,
            options=options,
        ),
    )


@router.callback_query(F.data == "equip:menu:armor")
async def equip_armor_menu_callback(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    text, safe_slot, safe_page, total_pages, options = build_equip_slot_page(player, "armor", 0)
    await edit_menu_message(
        callback,
        text,
        equip_slot_page_keyboard(
            safe_slot,
            page=safe_page,
            total_pages=total_pages,
            options=options,
        ),
    )


@router.callback_query(F.data.startswith("equip:weapon:"))
async def equip_weapon_callback(callback: CallbackQuery) -> None:
    item_key = (callback.data or "").split(":", maxsplit=2)[2]
    db = get_storage()
    result = equip_weapon(db, callback.from_user.id, item_key)
    await reply_action_result(callback, result.text)
    player = db.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        return
    text, safe_slot, safe_page, total_pages, options = build_equip_slot_page(player, "weapon", 0)
    if callback.message is not None:
        try:
            await callback.message.edit_text(
                text,
                reply_markup=equip_slot_page_keyboard(
                    safe_slot,
                    page=safe_page,
                    total_pages=total_pages,
                    options=options,
                ),
            )
        except TelegramBadRequest:
            pass
    if result.ok:
        await send_profile_snapshot(callback.message, player)


@router.callback_query(F.data.startswith("equip:armor:"))
async def equip_armor_callback(callback: CallbackQuery) -> None:
    item_key = (callback.data or "").split(":", maxsplit=2)[2]
    db = get_storage()
    result = equip_armor(db, callback.from_user.id, item_key)
    await reply_action_result(callback, result.text)
    player = db.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        return
    text, safe_slot, safe_page, total_pages, options = build_equip_slot_page(player, "armor", 0)
    if callback.message is not None:
        try:
            await callback.message.edit_text(
                text,
                reply_markup=equip_slot_page_keyboard(
                    safe_slot,
                    page=safe_page,
                    total_pages=total_pages,
                    options=options,
                ),
            )
        except TelegramBadRequest:
            pass
    if result.ok:
        await send_profile_snapshot(callback.message, player)


QUEST_DIFFICULTY_EMOJI = {
    "easy": "🟢",
    "hard": "🟡",
    "heavy": "🟠",
    "impossible": "🔴",
}


def _quests_rules_text() -> str:
    return (
        "Контракты с переходами: прими на базе, доберись до точки, нажми «Выполнить задание» "
        "(ресурсы спишутся при старте вылазки).\n"
        "Поле 6×6, лимит ходов ~28+ (зависит от локации).\n"
        "Угрозы: 🟢 — аномалии; 🟡 — аномалии+мутанты; "
        "🟠/🔴 — аномалии+мутанты+НПС (сложнее = больше угроз и награда).\n"
        "НПС с тир-2 стволами могут стрелять на 2 клетки после твоего хода.\n"
        "На 🟠/🔴 мутанты каждый ход идут к тебе (на твою клетку не встают); "
        "на 🟡 — случайный сдвиг. НПС с шансом 50% сдвигаются случайно.\n"
        "🛡 Сопровождение: доведи NPC от A до B (он идёт за тобой). "
        "Аномалии всегда; вокруг — мутанты или НПС с T1-стволами. "
        "Если подопечного схватят — контракт сорван.\n"
        "📡 Поиск артефактов — тактическая охота на сетке (нужен детектор). "
        "Первый ценный арт за сутки даёт +1000 RU к цене.\n"
        "🆘 Мини-ивенты по рации в общем чате: кнопка «Помочь» — зачистка мутантов "
        "на указанной локации (награда как за среднее задание).\n"
        "🚚 Контрабанда — отдельный рейс с риском.\n"
        "Торговцы группировки выдают старые 🟢🟡🟠🔴. Авторитет: 🟢+2 🟡+3 🟠+4 🔴+5, "
        "пороги этапов 200/1000/5000/20000 (не покупается за RU)."
    )


def _quests_compact_status(storage, player) -> str:
    """Короткий статус для меню кнопок — без простыни правил."""
    from app.game_logic import DAILY_ARTIFACT_HUNT_BONUS_RU, daily_artifact_hunt_done_today
    from app.mini_events import get_active_help_event

    lines = ["📋 Задания"]
    active = storage.get_active_contract(player.telegram_id)
    if active:
        template = QUEST_CONTRACTS.get(str(active.get("template_key", "")))
        stage = str(active.get("stage", "work"))
        title = template.title if template else "контракт"
        lines.append(f"📌 {title} · этап: {stage}")
        if template and stage == "work":
            lines.append(f"Точка: «{template.work_location}»")
            if player.location == template.work_location and not is_traveling(player):
                lines.append("На месте — жми «⚙️ Выполнить задание».")
            elif not is_traveling(player):
                lines.append("Доберись до точки или жми «🗺 Ехать».")
    else:
        lines.append("Выбери торговца: у каждого 🟢🟡🟠🔴 из старых заданий.")
    if daily_artifact_hunt_done_today(storage, player.telegram_id):
        lines.append("🗓 Ежедневный поиск арта: выполнен сегодня.")
    else:
        lines.append(
            f"🗓 Ежедневный поиск арта: найди ценный арт (+{DAILY_ARTIFACT_HUNT_BONUS_RU} RU к цене)."
        )
    event = get_active_help_event(storage)
    if event:
        from app.faction_buildings import faction_building_active

        if faction_building_active(storage, player.faction, "antenna"):
            lines.append(
                f"📡 Рация: {event.get('speaker')} на «{event.get('location')}» — 15 мин."
            )
    from app.special_events import get_active_special_event, special_events_status_line

    if get_active_special_event(storage) is not None:
        lines.append(f"⚠ {special_events_status_line(storage)}")
    if is_traveling(player):
        lines.append("⏱ Ты в пути — таймер в отдельном сообщении.")
    return "\n".join(lines)


def _quests_menu_payload(storage, player):
    from app.faction_buildings import faction_building_active
    from app.mini_events import help_event_is_joinable
    from app.special_events import (
        special_event_button_label,
        special_event_is_joinable,
    )

    active = storage.get_active_contract(player.telegram_id)
    home = faction_home_base(player.faction)
    traveling = is_traveling(player)
    at_home = (player.location == home or faction_building_active(storage, player.faction, "antenna")) and not traveling

    contract_buttons: list[tuple[str, str]] = []
    vendor_buttons: list[tuple[str, str]] = []
    show_work = False
    show_go_work = False
    work_location = ""
    show_go_home = False
    show_cancel = bool(active)

    if active:
        stage = str(active.get("stage", "work"))
        template = QUEST_CONTRACTS.get(str(active.get("template_key", "")))
        if stage == "work" and template:
            show_work = player.location == template.work_location and not traveling
            if not show_work and not traveling:
                show_go_work = True
                work_location = template.work_location
        if stage == "return":
            show_go_home = player.location != home and not traveling
    elif at_home:
        from app.vendors import VENDOR_KEYS, vendor_quest_label

        for vendor in VENDOR_KEYS:
            vendor_buttons.append(
                (vendor_quest_label(player.faction, vendor), f"quests:vendor:{vendor}")
            )

    show_special = special_event_is_joinable(storage, player.telegram_id)
    keyboard = quests_keyboard(
        contract_buttons=contract_buttons,
        vendor_buttons=vendor_buttons,
        show_work=show_work,
        show_go_work=show_go_work,
        work_location=work_location,
        show_go_home=show_go_home,
        show_cancel=show_cancel,
        show_help=(
            not traveling
            and faction_building_active(storage, player.faction, "antenna")
            and help_event_is_joinable(storage, player.telegram_id)
        ),
        show_special=show_special,
        special_label=special_event_button_label(storage) if show_special else None,
    )
    return _quests_compact_status(storage, player), keyboard


QUESTS_INFO_PAGE_LIMIT = 3500


def _split_text_pages(text: str, limit: int = QUESTS_INFO_PAGE_LIMIT) -> list[str]:
    """Режет длинный текст по строкам, чтобы каждая страница влезала в лимит Telegram."""
    pages: list[str] = []
    current: list[str] = []
    length = 0
    for raw_line in text.split("\n"):
        parts = [raw_line[i : i + limit] for i in range(0, len(raw_line), limit)] or [""]
        for line in parts:
            if current and length + len(line) + 1 > limit:
                pages.append("\n".join(current))
                current = []
                length = 0
            current.append(line)
            length += len(line) + 1
    if current:
        pages.append("\n".join(current))
    return pages or [""]


def _quests_info_payload(storage, player, page: int = 0) -> tuple[str, object]:
    overview = build_quest_overview(storage, player)
    pages = _split_text_pages(f"{_quests_rules_text()}\n\n{overview}")
    total_pages = len(pages)
    safe_page = max(0, min(page, total_pages - 1))
    text = pages[safe_page]
    if total_pages > 1:
        text = f"{text}\n\nСтраница {safe_page + 1}/{total_pages}"
    return text, quests_info_keyboard(page=safe_page, total_pages=total_pages)


def _quests_vendor_payload(storage, player, vendor: str):
    from app.game_logic import _has_transport, list_vendor_contracts_for_character
    from app.vendors import (
        VENDOR_KEYS,
        VENDOR_REP_BY_DIFFICULTY,
        VENDOR_TIER_MAX,
        get_vendor_reputation,
        get_vendor_tier,
        reputation_progress_label,
        vendor_quest_label,
    )

    if vendor not in VENDOR_KEYS:
        return _quests_menu_payload(storage, player)
    label = vendor_quest_label(player.faction, vendor)
    rep = get_vendor_reputation(storage, player.telegram_id, vendor)
    tier = get_vendor_tier(storage, player.telegram_id, vendor)
    lines = [
        f"📋 {label}",
        f"Авторитет: {reputation_progress_label(rep)} · этап ассортимента {tier}/{VENDOR_TIER_MAX}.",
        "🟢+2 · 🟡+3 · 🟠+4 · 🔴+5. Этапы за авторитет, не за RU.",
        "",
    ]
    home = faction_home_base(player.faction)
    traveling = is_traveling(player)
    from app.faction_buildings import faction_building_active

    at_home = (player.location == home or faction_building_active(storage, player.faction, "antenna")) and not traveling
    contract_buttons: list[tuple[str, str]] = []
    if at_home and not storage.get_active_contract(player.telegram_id):
        for template in list_vendor_contracts_for_character(player, vendor):
            if not _has_transport(player, template.min_transport):
                continue
            emoji = QUEST_DIFFICULTY_EMOJI.get(template.difficulty, "📋")
            gained = VENDOR_REP_BY_DIFFICULTY.get(template.difficulty, 0)
            contract_buttons.append(
                (
                    f"{emoji} {template.title} (+{gained} авт.)",
                    f"contract:accept:{vendor}:{template.key}",
                )
            )
            lines.append(f"{emoji} {template.title}")
    elif not at_home:
        lines.append("Контракты выдают только на домашней базе.")
    keyboard = quests_keyboard(
        contract_buttons=contract_buttons,
        vendor_buttons=[("⬅️ К торговцам", "contract:refresh")],
        show_help=False,
    )
    return "\n".join(lines), keyboard


@router.message(F.text == "📋 Задания")
async def show_quests(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    if await reject_if_busy(message, player.telegram_id, skip="travel"):
        return
    if not player_ready(player):
        await message.answer("Сначала выбери группировку.")
        return

    storage = get_storage()
    auto = try_auto_turn_in_contract(storage, player.telegram_id)
    player = storage.get_character(player.telegram_id, refresh_energy=False) or player
    text, keyboard = _quests_menu_payload(storage, player)
    if auto:
        text = f"{auto}\n\n{text}"
    await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data == "contract:refresh")
async def refresh_quests_menu(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id)
    if player is None or not player_ready(player):
        await callback.answer("Сначала создай персонажа и выбери группировку.", show_alert=True)
        return
    auto = try_auto_turn_in_contract(storage, player.telegram_id)
    player = storage.get_character(player.telegram_id, refresh_energy=False) or player
    text, keyboard = _quests_menu_payload(storage, player)
    if auto:
        text = f"{auto}\n\n{text}"
    await edit_menu_message(callback, text, keyboard)


@router.callback_query(F.data == "quests:info")
@router.callback_query(F.data.startswith("quests:info:"))
async def quests_info_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or not player_ready(player):
        await callback.answer("Сначала создай персонажа и выбери группировку.", show_alert=True)
        return
    raw_page = (callback.data or "").split(":")[2:3]
    page = int(raw_page[0]) if raw_page and raw_page[0].isdigit() else 0
    text, keyboard = _quests_info_payload(storage, player, page)
    await edit_menu_message(callback, text, keyboard)


@router.callback_query(F.data.startswith("quests:vendor:"))
async def quests_vendor_callback(callback: CallbackQuery) -> None:
    vendor = (callback.data or "").split(":")[-1]
    storage = get_storage()
    player = storage.get_character(callback.from_user.id)
    if player is None or not player_ready(player):
        await callback.answer("Сначала создай персонажа и выбери группировку.", show_alert=True)
        return
    text, keyboard = _quests_vendor_payload(storage, player, vendor)
    await edit_menu_message(callback, text, keyboard)


@router.callback_query(F.data.startswith("contract:accept:"))
async def accept_contract_callback(callback: CallbackQuery) -> None:
    parts = (callback.data or "").split(":")
    vendor = None
    contract_key = ""
    if len(parts) >= 4 and parts[2] in {"barkeep", "medic", "tech"}:
        vendor = parts[2]
        contract_key = parts[3]
    elif len(parts) >= 3:
        contract_key = parts[2]
    result = accept_quest_contract(
        get_storage(), callback.from_user.id, contract_key, vendor=vendor
    )
    await reply_action_result(callback, result.text)
    if result.ok:
        storage = get_storage()
        player = storage.get_character(callback.from_user.id, refresh_energy=False)
        if player is not None:
            text, keyboard = _quests_menu_payload(storage, player)
            await edit_menu_message(callback, text, keyboard, answer_callback=False)


@router.callback_query(F.data == "contract:work")
async def contract_work_callback(callback: CallbackQuery) -> None:
    result = run_contract_work(get_storage(), callback.from_user.id)
    payload = result.payload or {}
    image = payload.get("mission_image")
    if image and payload.get("mission_active"):
        await _send_or_edit_quest_mission_frame(
            callback,
            image_bytes=image,
            caption=str(payload.get("caption") or result.text),
            note=result.text if payload.get("mission_started") else None,
        )
        return
    await reply_action_result(callback, result.text)
    if not result.ok:
        return
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is not None:
        text, keyboard = _quests_menu_payload(storage, player)
        try:
            await edit_menu_message(callback, text, keyboard, answer_callback=False)
        except TelegramBadRequest:
            pass


async def _dismiss_battle_map(callback: CallbackQuery) -> None:
    """Убрать карту боя (фото с кнопками) из чата."""
    message = callback.message
    if message is None:
        return
    try:
        await message.delete()
    except TelegramBadRequest:
        try:
            await message.edit_reply_markup(reply_markup=None)
        except TelegramBadRequest:
            pass


_DEATH_FALLBACK_TEXT = (
    "☠️ Ты погиб.\n"
    "Нажми ♻️ «Спасение на базе» ниже."
)


def _plain_death_text(text: str) -> str:
    """Текст смерти без HTML — бот по умолчанию шлёт parse_mode=HTML."""
    return unescape(text or "")


async def _send_death_text_reply(
    callback: CallbackQuery,
    plain: str,
    keyboard: InlineKeyboardMarkup | None,
) -> bool:
    """Новое текстовое сообщение со смертью; карту-фото убираем."""
    message = callback.message
    if message is None:
        return False
    is_map = bool(message.photo)
    try:
        await message.answer(plain, reply_markup=keyboard, parse_mode=None)
        if is_map:
            await _dismiss_battle_map(callback)
        return True
    except Exception:
        logger.exception("Death reply failed for %s", callback.from_user.id)
    return False


async def _send_death_message_safe(
    bot: Bot,
    chat_id: int,
    text: str,
    keyboard: InlineKeyboardMarkup | None,
) -> bool:
    """Отправить экран смерти в личку (plain text + inline-кнопки)."""
    plain = _plain_death_text(text)
    if len(plain) > 4096:
        plain = plain[:4090].rstrip() + "…"
    try:
        await bot.send_message(
            chat_id,
            plain,
            reply_markup=keyboard,
            parse_mode=None,
        )
        return True
    except Exception:
        logger.exception("Death message send failed for %s", chat_id)
    try:
        await bot.send_message(
            chat_id,
            _DEATH_FALLBACK_TEXT,
            reply_markup=keyboard,
            parse_mode=None,
        )
        return True
    except Exception:
        logger.exception("Death fallback message failed for %s", chat_id)
    return False


async def _deliver_death_screen(
    bot: Bot,
    user_id: int,
    text: str,
    keyboard: InlineKeyboardMarkup | None,
    *,
    callback: CallbackQuery | None = None,
) -> bool:
    """Доставить текст смерти + кнопку респавна. Карту-фото убираем."""
    plain = _plain_death_text(text)
    if len(plain) > 4096:
        plain = plain[:4090].rstrip() + "…"

    if callback is not None and callback.message is not None:
        if await _send_death_text_reply(callback, plain, keyboard):
            return True
        if await _send_death_text_reply(callback, _DEATH_FALLBACK_TEXT, keyboard):
            return True

    if await _send_death_message_safe(bot, user_id, text, keyboard):
        if (
            callback is not None
            and callback.message is not None
            and callback.message.photo
        ):
            await _dismiss_battle_map(callback)
        return True

    return False


async def _finalize_death_delivery(storage: Storage, telegram_id: int, sent: bool) -> None:
    if not sent:
        return
    from app.player_busy import clear_stale_activity_for_dead_player

    clear_stale_activity_for_dead_player(storage, telegram_id)


async def _force_death_keyboard_delivery(
    bot: Bot,
    user_id: int,
    *,
    callback: CallbackQuery | None = None,
    text: str | None = None,
) -> bool:
    """Аварийная доставка: текст смерти + кнопка, карту убрать."""
    keyboard = dead_character_keyboard()
    plain = _plain_death_text(text) if text else _DEATH_FALLBACK_TEXT
    if len(plain) > 4096:
        plain = plain[:4090].rstrip() + "…"
    if callback is not None:
        if await _send_death_text_reply(callback, plain, keyboard):
            return True
    try:
        await bot.send_message(user_id, plain, reply_markup=keyboard, parse_mode=None)
        if (
            callback is not None
            and callback.message is not None
            and callback.message.photo
        ):
            await _dismiss_battle_map(callback)
        return True
    except Exception:
        logger.exception("Emergency death send failed for %s", user_id)
    return False


async def _ensure_death_keyboard(callback: CallbackQuery, telegram_id: int) -> None:
    """Игрок уже мёртв — история смерти и автоспасение на базе."""
    storage = get_storage()
    player = storage.get_character(telegram_id, refresh_energy=False)
    await safe_callback_answer(callback)
    if player is None or player.health > 0:
        return
    await _send_battle_death_notice(
        callback.bot,
        telegram_id,
        player,
        callback=callback,
    )


async def _handle_quest_mission_death_callback(
    callback: CallbackQuery,
    telegram_id: int,
    payload: dict[str, Any],
    *,
    fallback_text: str | None = None,
) -> None:
    storage = get_storage()
    player = storage.get_character(telegram_id, refresh_energy=False)
    if player is None:
        await safe_callback_answer(callback, "Персонаж не найден.", show_alert=True)
        return
    try:
        sent = await _send_battle_death_notice(
            callback.bot,
            telegram_id,
            player,
            callback=callback,
            where=str(payload.get("death_location") or player.location),
            cause=str(payload.get("death_cause") or "combat"),
        )
        if not sent and fallback_text and callback.message is not None:
            await callback.message.answer(
                _plain_death_text(fallback_text),
                parse_mode=None,
            )
    except Exception:
        logger.exception("Quest mission death delivery failed for %s", telegram_id)
        if fallback_text and callback.message is not None:
            try:
                await callback.message.answer(
                    _plain_death_text(fallback_text),
                    parse_mode=None,
                )
            except Exception:
                logger.exception("Quest mission death fallback failed for %s", telegram_id)
    finally:
        await safe_callback_answer(callback, "☠️ Погиб на вылазке")
        if callback.message is not None and callback.message.photo:
            await _dismiss_battle_map(callback)


SURVIVAL_DEATH_CHECK_EVERY_TICKS = 5  # ~раз в 5 мин при POINTS_INCOME_TICK_SECONDS=60
SURVIVAL_DEATH_CHECK_YIELD_EVERY = 50
OWNER_DAILY_RATING_EVERY_TICKS = 10  # проверка бонуса владельца ~раз в 10 мин


async def _push_offline_survival_deaths(bot: Bot, storage: Storage) -> None:
    """Прогнать refresh_survival по всем игрокам и толкнуть тем, кто умер оффлайн от голода/жажды/радиации."""
    for index, telegram_id in enumerate(storage.list_player_ids(), start=1):
        try:
            before = storage.get_character(telegram_id, refresh_energy=False)
            if before is None or before.health <= 0:
                continue
            after = storage.get_character(telegram_id, refresh_energy=True)
        except Exception:
            logger.exception("Survival refresh failed for %s", telegram_id)
            continue
        if after is not None and after.health <= 0:
            if _active_tactical_field_hp(storage, telegram_id) is not None:
                continue
            try:
                await _send_battle_death_notice(bot, telegram_id, after)
            except Exception:
                logger.debug("Failed offline survival death push to %s", telegram_id)
        if index % SURVIVAL_DEATH_CHECK_YIELD_EVERY == 0:
            await asyncio.sleep(0)


async def _auto_respawn_after_death(
    bot: Bot,
    telegram_id: int,
    *,
    callback: CallbackQuery | None = None,
    message: Message | None = None,
) -> bool:
    """Сразу после смерти — спасение на базе без /respawn и кнопки."""
    storage = get_storage()
    player = storage.get_character(telegram_id, refresh_energy=False)
    if player is None or player.health > 0:
        return False
    result = respawn_character(storage, telegram_id)
    if not result.ok:
        logger.warning("Auto respawn failed for %s: %s", telegram_id, result.text)
        return False
    text = action_result_text(telegram_id, result.text)
    reply_markup = main_menu_keyboard()
    sent_msg: Message | None = None
    try:
        if callback is not None and callback.message is not None:
            sent_msg = await callback.message.answer(text, reply_markup=reply_markup)
        elif message is not None:
            sent_msg = await message.answer(text, reply_markup=reply_markup)
        else:
            sent_msg = await bot.send_message(telegram_id, text, reply_markup=reply_markup)
    except Exception:
        logger.exception("Auto respawn delivery failed for %s", telegram_id)
        return False
    player = storage.get_character(telegram_id, refresh_energy=False)
    if player is not None and sent_msg is not None:
        try:
            await send_profile_snapshot(sent_msg, player)
        except Exception:
            logger.debug(
                "Profile snapshot after auto respawn failed for %s",
                telegram_id,
                exc_info=True,
            )
    return True


async def _send_battle_death_notice(
    bot: Bot,
    user_id: int,
    player: Character,
    *,
    callback: CallbackQuery | None = None,
    message: Message | None = None,
    where: str | None = None,
    cause: str | None = None,
    killer_name: str | None = None,
) -> bool:
    storage = get_storage()
    text = _build_death_text(
        player,
        storage,
        where=where,
        cause=cause,
        killer_name=killer_name,
    )
    append_death_log_once(storage, user_id, text)
    sent = await _deliver_death_screen(bot, user_id, text, dead_character_keyboard(), callback=callback)
    if not sent:
        sent = await _force_death_keyboard_delivery(
            bot,
            user_id,
            callback=callback,
            text=text,
        )
    await _finalize_death_delivery(storage, user_id, sent)
    return sent


async def _deliver_player_message_or_death(
    bot: Bot,
    telegram_id: int,
    result_text: str,
    *,
    cause: str | None = None,
    where: str | None = None,
    killer_name: str | None = None,
    dead_player_ids: set[int] | None = None,
    death_causes: dict[str, str] | None = None,
    death_killers: dict[str, str] | None = None,
) -> None:
    storage = get_storage()
    player = storage.get_character(telegram_id, refresh_energy=False)
    dead_ids = dead_player_ids or set()
    causes_map = death_causes or {}
    killers_map = death_killers or {}
    is_dead = player is not None and (player.health <= 0 or telegram_id in dead_ids)
    if is_dead and player is not None:
        await _send_battle_death_notice(
            bot,
            telegram_id,
            player,
            where=where or player.location,
            cause=causes_map.get(str(telegram_id)) or cause or "combat",
            killer_name=killers_map.get(str(telegram_id)) or killer_name,
        )
        return
    sent = await bot.send_message(telegram_id, action_result_text(telegram_id, result_text))
    from app.ephemeral_messages import schedule_battle_message_deletion

    schedule_battle_message_deletion(storage, telegram_id, sent.message_id)


async def _push_fresh_tactical_deaths(
    bot: Bot,
    storage: Storage,
    session: Any,
    player_ids: list[int],
    *,
    cause_default: str = "combat",
) -> None:
    """Сразу после тактического хода: если HP на поле = 0, а в БД ещё жив — экран смерти."""
    from app.tactical_hp import commit_tactical_death
    from app.tactical_roster import is_downed_in_group_session

    death_causes = getattr(session, "death_causes", {}) or {}
    death_killers = getattr(session, "death_killers", {}) or {}
    for pid in player_ids:
        session_hp = _session_hp_for_player(session, pid)
        if session_hp is None or session_hp > 0:
            continue
        if is_downed_in_group_session(session, pid):
            continue
        player = storage.get_character(pid, refresh_energy=False)
        if player is None or player.health <= 0:
            continue
        cause = str(death_causes.get(str(pid)) or cause_default)
        killer = death_killers.get(str(pid))
        commit_tactical_death(
            storage,
            pid,
            0,
            cause=cause,
            killer_name=str(killer) if killer else None,
        )
        player = storage.get_character(pid, refresh_energy=False)
        if player is not None:
            await _send_battle_death_notice(
                bot,
                pid,
                player,
                where=player.location,
                cause=cause,
            )


async def _send_or_edit_quest_mission_frame(
    callback: CallbackQuery,
    *,
    image_bytes: bytes,
    caption: str,
    note: str | None = None,
) -> None:
    storage = get_storage()
    telegram_id = callback.from_user.id
    player = storage.get_character(telegram_id, refresh_energy=False)
    meds = 0
    if player is not None:
        meds = sum(int(player.inventory.get(k, 0)) for k in ("medkit", "medkit_army", "medkit_science"))
    session = get_mission_session(storage, telegram_id)
    shoot_available = mission_shoot_available(session) if session is not None else False
    media = BufferedInputFile(image_bytes, filename="quest_mission.png")
    text = caption if not note else f"{caption}\n\n{note}"
    markup = quest_mission_keyboard(medkits=meds, shoot_available=shoot_available)
    try:
        if callback.message and callback.message.photo:
            await callback.message.edit_media(
                media=InputMediaPhoto(media=media, caption=text),
                reply_markup=markup,
            )
        elif callback.message:
            await callback.message.answer_photo(photo=media, caption=text, reply_markup=markup)
            try:
                await callback.message.delete()
            except TelegramBadRequest:
                pass
        else:
            await callback.bot.send_photo(
                callback.from_user.id,
                photo=media,
                caption=text,
                reply_markup=markup,
            )
    except TelegramBadRequest:
        await callback.bot.send_photo(
            callback.from_user.id,
            photo=media,
            caption=text,
            reply_markup=markup,
        )
    finally:
        await safe_callback_answer(callback)


async def _send_or_edit_smuggle_frame(
    callback: CallbackQuery,
    *,
    image_bytes: bytes,
    caption: str,
    note: str | None = None,
) -> None:
    media = BufferedInputFile(image_bytes, filename="smuggle_mission.png")
    text = caption if not note else f"{caption}\n\n{note}"
    markup = smuggle_mission_keyboard()
    try:
        if callback.message and callback.message.photo:
            await callback.message.edit_media(
                media=InputMediaPhoto(media=media, caption=text),
                reply_markup=markup,
            )
        elif callback.message:
            await callback.message.answer_photo(photo=media, caption=text, reply_markup=markup)
            try:
                await callback.message.delete()
            except TelegramBadRequest:
                pass
        else:
            await callback.bot.send_photo(
                callback.from_user.id,
                photo=media,
                caption=text,
                reply_markup=markup,
            )
    except TelegramBadRequest:
        await callback.bot.send_photo(
            callback.from_user.id,
            photo=media,
            caption=text,
            reply_markup=markup,
        )
    finally:
        await safe_callback_answer(callback)


def _player_has_medkit(player: Character | None) -> bool:
    if player is None:
        return False
    return any(int(player.inventory.get(k, 0)) > 0 for k in ("medkit", "medkit_army", "medkit_science"))


def _duel_status_caption(storage: Storage, session: Any, viewer_id: int) -> str:
    from app.tactical_roster import format_player_name

    active_pid = session.active_player()
    active_name = format_player_name(storage, active_pid, html=True)
    lines = [f"⚔️ Тактическая дуэль · ход {active_name} (10 сек)"]
    for pid in (session.challenger_id, session.target_id):
        ch = storage.get_character(pid, refresh_energy=False)
        name = h(ch.nickname) if ch else str(pid)
        hp = session.hp.get(str(pid), 0)
        mark = " ◀" if pid == active_pid else ""
        if pid == viewer_id:
            mark += " (ты)"
        weapon = str(ch.equipment.get("weapon", "Нож")) if ch else "Нож"
        from app.tactical_combat import weapon_shoot_range

        rng = weapon_shoot_range(weapon)
        lines.append(f"{name}{mark}: HP {hp} · дальность {rng}")
    deadline_raw = getattr(session, "match_deadline", None)
    if getattr(session, "wave_mode", False):
        lines.append("🌊 Волна мутантов!")
    elif deadline_raw:
        from app.duel_grid import _parse_deadline, _utc_now

        dl = _parse_deadline(deadline_raw)
        if dl:
            secs = max(0, int((dl - _utc_now()).total_seconds()))
            lines.append(f"⏱ До волны: {secs // 60}:{secs % 60:02d}")
    lines.append("🔷 синяя клетка на карте = вы")
    if session.log:
        lines.append(session.log[-1][:80])
    return "\n".join(lines)


def _tactical_photo_file(image_bytes: bytes) -> BufferedInputFile:
    return BufferedInputFile(image_bytes, filename="tactical.png")


async def _upsert_tactical_photo(
    bot: Bot,
    *,
    chat_id: int,
    message_id: int | None,
    image_bytes: bytes,
    caption: str,
    markup: InlineKeyboardMarkup | None,
    callback_message: Message | None = None,
    parse_mode: ParseMode | None | str = ParseMode.HTML,
) -> int:
    photo_kwargs: dict[str, Any] = {
        "caption": caption,
        "reply_markup": markup,
    }
    if parse_mode is not None:
        photo_kwargs["parse_mode"] = parse_mode

    if message_id is not None:
        try:
            await bot.edit_message_media(
                chat_id=chat_id,
                message_id=message_id,
                media=InputMediaPhoto(
                    media=_tactical_photo_file(image_bytes),
                    caption=caption,
                    parse_mode=parse_mode,
                ),
                reply_markup=markup,
            )
            return message_id
        except TelegramBadRequest:
            pass

    if callback_message is not None:
        try:
            if callback_message.photo:
                await callback_message.edit_media(
                    media=InputMediaPhoto(
                        media=_tactical_photo_file(image_bytes),
                        caption=caption,
                        parse_mode=parse_mode,
                    ),
                    reply_markup=markup,
                )
                return callback_message.message_id
            sent = await callback_message.answer_photo(
                photo=_tactical_photo_file(image_bytes),
                **photo_kwargs,
            )
            try:
                await callback_message.delete()
            except TelegramBadRequest:
                pass
            return sent.message_id
        except TelegramBadRequest:
            pass

    sent = await bot.send_photo(
        chat_id,
        photo=_tactical_photo_file(image_bytes),
        **photo_kwargs,
    )
    return sent.message_id


async def _clear_tactical_keyboards(bot: Bot, message_ids: dict[str, int]) -> None:
    for pid_raw, msg_id in message_ids.items():
        try:
            await bot.edit_message_reply_markup(chat_id=int(pid_raw), message_id=int(msg_id), reply_markup=None)
        except TelegramBadRequest:
            pass
        except Exception:
            logger.debug("Failed to clear tactical keyboard for %s", pid_raw, exc_info=True)


async def _finalize_tactical_battle(bot: Bot, storage: Storage, message_ids: dict[str, int]) -> None:
    """Снять клавиатуру с тактической карты и запланировать удаление через час."""
    await _clear_tactical_keyboards(bot, message_ids)
    from app.ephemeral_messages import schedule_messages_deletion

    schedule_messages_deletion(storage, message_ids)


def _schedule_callback_battle_photo(storage: Storage, callback: CallbackQuery | None) -> None:
    if callback is None or callback.message is None or not callback.message.photo:
        return
    from app.ephemeral_messages import schedule_battle_message_deletion

    schedule_battle_message_deletion(storage, callback.from_user.id, callback.message.message_id)


def _patch_duel_message_ids(storage: Storage, session: Any) -> None:
    from app.duel_grid import DuelGridSession, _session_key, save_duel_session
    from app.tactical_turn import patch_session_message_ids

    patch_session_message_ids(
        storage,
        meta_key=_session_key(session.duel_id),
        message_ids=session.message_ids,
        from_dict=DuelGridSession.from_dict,
        save_fn=save_duel_session,
    )


def _patch_cwar_message_ids(storage: Storage, session: Any) -> None:
    from app.clan_war_grid import ClanWarGridSession, _session_key, save_cwar_session
    from app.tactical_turn import patch_session_message_ids

    patch_session_message_ids(
        storage,
        meta_key=_session_key(session.session_id),
        message_ids=session.message_ids,
        from_dict=ClanWarGridSession.from_dict,
        save_fn=save_cwar_session,
    )


def _patch_rgrid_message_ids(storage: Storage, session: Any) -> None:
    from app.raid_grid import RaidGridSession, _session_key, save_raid_grid_session
    from app.tactical_turn import patch_session_message_ids

    patch_session_message_ids(
        storage,
        meta_key=_session_key(session.session_id),
        message_ids=session.message_ids,
        from_dict=RaidGridSession.from_dict,
        save_fn=save_raid_grid_session,
    )


def _patch_ncap_message_ids(storage: Storage, session: Any) -> None:
    from app.neutral_capture import NeutralCaptureSession, _session_key, save_ncap_session
    from app.tactical_turn import patch_session_message_ids

    patch_session_message_ids(
        storage,
        meta_key=_session_key(session.session_id),
        message_ids=session.message_ids,
        from_dict=NeutralCaptureSession.from_dict,
        save_fn=save_ncap_session,
    )


def _patch_coop_message_ids(storage: Storage, session: Any) -> None:
    from app.coop_mission import CoopMissionSession, _session_key, save_coop_session
    from app.tactical_turn import patch_session_message_ids

    patch_session_message_ids(
        storage,
        meta_key=_session_key(session.session_id),
        message_ids=session.message_ids,
        from_dict=CoopMissionSession.from_dict,
        save_fn=save_coop_session,
    )


async def _broadcast_duel_session(
    bot: Bot,
    storage: Storage,
    session: Any,
    *,
    note: str | None = None,
    notes: dict[int, str] | None = None,
) -> None:
    active_pid = session.active_player()
    for pid in (session.challenger_id, session.target_id):
        ch = storage.get_character(pid, refresh_energy=False)
        is_active = active_pid == pid
        medkit = not session.medkits_used.get(str(pid), False) and _player_has_medkit(ch)
        markup = duel_grid_keyboard(is_active_turn=is_active, medkit_available=medkit)
        caption = _duel_status_caption(storage, session, pid)
        action_note = (notes or {}).get(pid) or note
        if action_note:
            caption = f"{caption}\n\n{action_note}" if pid == active_pid else f"{caption}\n\n↪ {action_note}"
        frame = render_duel_frame(storage, session, pid)
        msg_id = session.message_ids.get(str(pid))
        new_id = await _upsert_tactical_photo(
            bot,
            chat_id=pid,
            message_id=msg_id,
            image_bytes=frame,
            caption=caption,
            markup=markup,
        )
        session.message_ids[str(pid)] = new_id
    _patch_duel_message_ids(storage, session)
    await _push_fresh_tactical_deaths(
        bot,
        storage,
        session,
        [session.challenger_id, session.target_id],
        cause_default="duel",
    )


async def _notify_duel_finished(bot: Bot, result: Any) -> None:
    payload = result.payload or {}
    if not payload.get("duel_done"):
        return
    storage = get_storage()
    await _finalize_tactical_battle(bot, storage, payload.get("message_ids") or {})
    winner_id = int(payload.get("winner_id") or 0)
    loser_id = int(payload.get("loser_id") or 0)
    for pid, key in ((winner_id, "winner_text"), (loser_id, "loser_text")):
        text = str(payload.get(key) or result.text)
        try:
            await _deliver_player_message_or_death(bot, pid, text, cause="duel")
        except Exception:
            logger.exception("Failed duel result notify to %s", pid)


async def _handle_duel_action(bot: Bot, callback: CallbackQuery, result: Any) -> None:
    storage = get_storage()
    payload = result.payload or {}
    if payload.get("duel_done"):
        await _notify_duel_finished(bot, result)
        await safe_callback_answer(callback, "Дуэль завершена")
        return
    if not result.ok:
        await reply_action_result(callback, result.text)
        return
    session = get_duel_session_by_player(storage, callback.from_user.id)
    if session is None:
        await reply_action_result(callback, result.text)
        return
    await _broadcast_duel_session(bot, storage, session, note=result.text)
    await safe_callback_answer(callback, result.text[:CALLBACK_ALERT_MAX_LEN] if len(result.text) <= CALLBACK_ALERT_MAX_LEN else "Готово")


async def _broadcast_cwar_session(
    bot: Bot,
    storage: Storage,
    session: Any,
    *,
    note: str | None = None,
) -> None:
    active_pid = session.active_player()
    for pid in session.player_ids:
        ch = storage.get_character(pid, refresh_energy=False)
        is_active = active_pid == pid
        medkit = not session.medkits_used.get(str(pid), False) and _player_has_medkit(ch)
        markup = cwar_grid_keyboard(is_active_turn=is_active, medkit_available=medkit)
        caption = cwar_status_caption(storage, session, pid)
        if note:
            caption = f"{caption}\n\n{note}" if pid == active_pid else f"{caption}\n\n↪ {note}"
        frame = render_cwar_frame(storage, session, pid)
        msg_id = session.message_ids.get(str(pid))
        new_id = await _upsert_tactical_photo(
            bot,
            chat_id=pid,
            message_id=msg_id,
            image_bytes=frame,
            caption=caption,
            markup=markup,
        )
        session.message_ids[str(pid)] = new_id
    _patch_cwar_message_ids(storage, session)


async def _notify_cwar_finished(bot: Bot, result: Any) -> None:
    payload = result.payload or {}
    if not payload.get("cwar_done"):
        return
    storage = get_storage()
    await _finalize_tactical_battle(bot, storage, payload.get("message_ids") or {})
    member_ids = payload.get("member_ids") or []
    dead_player_ids = {int(x) for x in (payload.get("dead_players") or [])}
    death_causes = {str(k): str(v) for k, v in (payload.get("death_causes") or {}).items()}
    death_killers = {str(k): str(v) for k, v in (payload.get("death_killers") or {}).items()}
    for pid in member_ids:
        try:
            await _deliver_player_message_or_death(
                bot,
                int(pid),
                result.text,
                cause="cwar",
                dead_player_ids=dead_player_ids,
                death_causes=death_causes,
                death_killers=death_killers,
            )
        except Exception:
            logger.exception("Failed cwar result notify to %s", pid)


async def _handle_cwar_action(bot: Bot, callback: CallbackQuery, result: Any) -> None:
    storage = get_storage()
    payload = result.payload or {}
    if payload.get("cwar_done"):
        await _notify_cwar_finished(bot, result)
        await safe_callback_answer(callback, "Штурм завершён")
        return
    if not result.ok:
        await reply_action_result(callback, result.text)
        return
    session = get_cwar_session_by_player(storage, callback.from_user.id)
    if session is None:
        await reply_action_result(callback, result.text)
        return
    await _broadcast_cwar_session(bot, storage, session, note=result.text)
    await safe_callback_answer(callback, result.text[:CALLBACK_ALERT_MAX_LEN] if len(result.text) <= CALLBACK_ALERT_MAX_LEN else "Готово")


async def _broadcast_rgrid_session(
    bot: Bot,
    storage: Storage,
    session: Any,
    *,
    note: str | None = None,
    callback: CallbackQuery | None = None,
) -> None:
    active_pid = session.active_player()
    for pid in session.participant_ids():
        ch = storage.get_character(pid, refresh_energy=False)
        is_active = active_pid == pid
        medkit = not session.medkits_used.get(str(pid), False) and _player_has_medkit(ch)
        revive_targets: list[tuple[int, str]] = []
        if is_active:
            from app.raid_grid import _adjacent_down_allies

            for ally_id in _adjacent_down_allies(session, pid):
                ally = storage.get_character(ally_id, refresh_energy=False)
                if ally is not None and _player_has_medkit(ch):
                    revive_targets.append((ally_id, ally.nickname[:16]))
        markup = rgrid_keyboard(
            is_active_turn=is_active,
            medkit_available=medkit,
            revive_targets=revive_targets or None,
        )
        caption = rgrid_status_caption(storage, session, pid)
        if note:
            caption = f"{caption}\n\n{note}" if pid == active_pid else f"{caption}\n\n↪ {note}"
        frame = render_rgrid_frame(storage, session, pid)
        msg_id = session.message_ids.get(str(pid))
        callback_message = callback.message if callback is not None and pid == callback.from_user.id else None
        new_id = await _upsert_tactical_photo(
            bot,
            chat_id=pid,
            message_id=msg_id,
            image_bytes=frame,
            caption=caption,
            markup=markup,
            callback_message=callback_message,
            parse_mode=None,
        )
        session.message_ids[str(pid)] = new_id
    _patch_rgrid_message_ids(storage, session)


async def _notify_rgrid_finished(bot: Bot, result: Any) -> None:
    payload = result.payload or {}
    if not payload.get("rgrid_done"):
        return
    storage = get_storage()
    await _finalize_tactical_battle(bot, storage, payload.get("message_ids") or {})
    member_ids = payload.get("member_ids") or []
    defender_leader_id = payload.get("defender_leader_id")
    dead_player_ids = {int(x) for x in (payload.get("dead_players") or [])}
    death_causes = {str(k): str(v) for k, v in (payload.get("death_causes") or {}).items()}
    death_killers = {str(k): str(v) for k, v in (payload.get("death_killers") or {}).items()}
    notify_set = set(int(x) for x in member_ids)
    if defender_leader_id is not None:
        notify_set.add(int(defender_leader_id))
    for pid in notify_set:
        try:
            await _deliver_player_message_or_death(
                bot,
                int(pid),
                result.text,
                cause="raid",
                dead_player_ids=dead_player_ids,
                death_causes=death_causes,
                death_killers=death_killers,
            )
        except Exception:
            logger.exception("Failed rgrid result notify to %s", pid)


async def _handle_rgrid_action(bot: Bot, callback: CallbackQuery, result: Any) -> None:
    storage = get_storage()
    payload = result.payload or {}
    if payload.get("rgrid_done"):
        await _notify_rgrid_finished(bot, result)
        await safe_callback_answer(callback, "Рейд завершён")
        return
    if not result.ok:
        await reply_action_result(callback, result.text)
        return
    session = get_raid_grid_session_by_player(storage, callback.from_user.id)
    if session is None:
        await reply_action_result(callback, result.text)
        return
    await _broadcast_rgrid_session(bot, storage, session, note=result.text, callback=callback)
    await safe_callback_answer(callback, result.text[:CALLBACK_ALERT_MAX_LEN] if len(result.text) <= CALLBACK_ALERT_MAX_LEN else "Готово")


async def _broadcast_ncap_session(
    bot: Bot,
    storage: Storage,
    session: Any,
    *,
    note: str | None = None,
) -> None:
    active_pid = session.active_player()
    for pid in session.player_ids:
        player = storage.get_character(pid, refresh_energy=False)
        is_active = active_pid == pid
        medkit = not session.medkits_used.get(str(pid), False) and _player_has_medkit(player)
        markup = ncap_grid_keyboard(is_active_turn=is_active, medkit_available=medkit)
        caption = ncap_status_caption(session, player, pid)
        if note:
            caption = f"{caption}\n\n{note}" if pid == active_pid else f"{caption}\n\n↪ {note}"
        frame = render_ncap_frame(storage, session, pid)
        msg_id = session.message_ids.get(str(pid))
        new_id = await _upsert_tactical_photo(
            bot,
            chat_id=pid,
            message_id=msg_id,
            image_bytes=frame,
            caption=caption,
            markup=markup,
        )
        session.message_ids[str(pid)] = new_id
    _patch_ncap_message_ids(storage, session)


async def _notify_ncap_finished(bot: Bot, result: Any) -> None:
    payload = result.payload or {}
    if not payload.get("ncap_done"):
        return
    storage = get_storage()
    await _finalize_tactical_battle(bot, storage, payload.get("message_ids") or {})
    notify_ids = [int(x) for x in (payload.get("notify_all") or [])]
    dead_player_ids = {int(x) for x in (payload.get("dead_players") or [])}
    death_causes = {str(k): str(v) for k, v in (payload.get("death_causes") or {}).items()}
    death_killers = {str(k): str(v) for k, v in (payload.get("death_killers") or {}).items()}
    for notify_pid in notify_ids:
        await _deliver_player_message_or_death(
            bot,
            notify_pid,
            result.text,
            cause="ncap",
            dead_player_ids=dead_player_ids,
            death_causes=death_causes,
            death_killers=death_killers,
        )


async def _show_ncap_lobby_menu(callback: CallbackQuery, telegram_id: int) -> None:
    storage = get_storage()
    lobby = get_ncap_lobby_by_player(storage, telegram_id)
    await edit_menu_message(
        callback,
        ncap_lobby_menu_text(storage, telegram_id),
        ncap_lobby_keyboard(
            in_lobby=lobby is not None,
            is_host=lobby.host_id == telegram_id if lobby else False,
            lobby_id=lobby.lobby_id if lobby else None,
        ),
    )


async def _handle_ncap_action(bot: Bot, callback: CallbackQuery, result: Any) -> None:
    storage = get_storage()
    payload = result.payload or {}
    if payload.get("ncap_done"):
        await _notify_ncap_finished(bot, result)
        await safe_callback_answer(callback, "Захват завершён")
        return
    if not result.ok:
        await reply_action_result(callback, result.text)
        return
    session = get_ncap_session(storage, callback.from_user.id)
    if session is None:
        await reply_action_result(callback, result.text)
        return
    await _broadcast_ncap_session(bot, storage, session, note=result.text)
    await safe_callback_answer(callback, result.text[:CALLBACK_ALERT_MAX_LEN] if len(result.text) <= CALLBACK_ALERT_MAX_LEN else "Готово")


async def _broadcast_arena_session(
    bot: Bot,
    storage: Storage,
    session: Any,
    *,
    note: str | None = None,
    callback: CallbackQuery | None = None,
) -> None:
    medkit = session.arena_medkits > 0 and session.hp < session.max_hp
    markup = arena_grid_keyboard(medkit_available=medkit)
    caption = arena_status_caption(session)
    if note:
        caption = f"{caption}\n\n{note}"
    frame = render_arena_frame(storage, session)
    callback_message = callback.message if callback is not None else None
    new_id = await _upsert_tactical_photo(
        bot,
        chat_id=session.telegram_id,
        message_id=session.message_id,
        image_bytes=frame,
        caption=caption,
        markup=markup,
        callback_message=callback_message,
        parse_mode=None,
    )
    session.message_id = new_id
    from app.arena_grid import patch_arena_message_id

    patch_arena_message_id(storage, session.session_id, new_id)


async def _handle_arena_action(bot: Bot, callback: CallbackQuery, result: Any) -> None:
    storage = get_storage()
    payload = result.payload or {}
    if payload.get("arena_done"):
        msg_id = payload.get("message_id")
        tid = int(payload.get("telegram_id") or callback.from_user.id)
        if msg_id:
            await _finalize_tactical_battle(bot, storage, {str(tid): int(msg_id)})
        sent = await bot.send_message(tid, action_result_text(tid, result.text))
        from app.ephemeral_messages import schedule_battle_message_deletion

        schedule_battle_message_deletion(storage, tid, sent.message_id)
        await safe_callback_answer(callback, "Арена завершена")
        return
    if not result.ok:
        await reply_action_result(callback, result.text)
        return
    session = get_arena_session(storage, callback.from_user.id)
    if session is None:
        await reply_action_result(callback, result.text)
        return
    await _broadcast_arena_session(bot, storage, session, note=result.text, callback=callback)
    await safe_callback_answer(callback, result.text[:CALLBACK_ALERT_MAX_LEN] if len(result.text) <= CALLBACK_ALERT_MAX_LEN else "Готово")


async def _broadcast_coop_session(
    bot: Bot,
    storage: Storage,
    session: Any,
    *,
    note: str | None = None,
) -> None:
    active_pid = session.active_player()
    for pid in session.player_ids:
        ch = storage.get_character(pid, refresh_energy=False)
        is_active = active_pid == pid
        medkit = not session.medkits_used.get(str(pid), False) and _player_has_medkit(ch)
        evac = can_evacuate(session, pid)
        markup = coop_mission_keyboard(
            is_active_turn=is_active,
            medkit_available=medkit,
            evac_available=evac,
            shoot_available=is_active and coop_shoot_available(session),
        )
        caption = coop_status_caption(session, storage, pid)
        if note:
            caption = f"{caption}\n\n{note}" if pid == active_pid else f"{caption}\n\n↪ {note}"
        frame = render_coop_frame(storage, session, pid)
        msg_id = session.message_ids.get(str(pid))
        new_id = await _upsert_tactical_photo(
            bot,
            chat_id=pid,
            message_id=msg_id,
            image_bytes=frame,
            caption=caption,
            markup=markup,
        )
        session.message_ids[str(pid)] = new_id
    _patch_coop_message_ids(storage, session)


async def _notify_coop_finished(bot: Bot, result: Any) -> None:
    payload = result.payload or {}
    if not payload.get("coop_done"):
        return
    storage = get_storage()
    await _finalize_tactical_battle(bot, storage, payload.get("message_ids") or {})
    notify_ids = [int(x) for x in (payload.get("notify_all") or [])]
    death_where = payload.get("death_location")
    death_causes = {
        str(k): str(v) for k, v in (payload.get("death_causes") or {}).items()
    }
    death_killers = {
        str(k): str(v) for k, v in (payload.get("death_killers") or {}).items()
    }
    default_cause = str(payload.get("death_cause") or "coop")
    dead_player_ids = {int(x) for x in (payload.get("dead_players") or [])}
    for pid in notify_ids:
        player = storage.get_character(pid, refresh_energy=False)
        try:
            is_dead = player is not None and (
                player.health <= 0 or pid in dead_player_ids
            )
            if is_dead and player is not None:
                cause = death_causes.get(str(pid), default_cause)
                killer_name = death_killers.get(str(pid))
                await _send_battle_death_notice(
                    bot,
                    pid,
                    player,
                    where=str(death_where or player.location),
                    cause=cause,
                    killer_name=killer_name,
                )
                # На успешном коопе живые видят награду; погибшему — только смерть.
                if payload.get("coop_success"):
                    continue
            elif is_notify_enabled(storage, pid, "coop"):
                sent = await bot.send_message(pid, action_result_text(pid, result.text))
                from app.ephemeral_messages import schedule_battle_message_deletion

                schedule_battle_message_deletion(storage, pid, sent.message_id)
        except Exception:
            logger.exception("Failed coop result notify to %s", pid)


async def _handle_coop_action(bot: Bot, callback: CallbackQuery, result: Any) -> None:
    storage = get_storage()
    payload = result.payload or {}
    if payload.get("coop_done"):
        await _notify_coop_finished(bot, result)
        await safe_callback_answer(callback, "Вылазка завершена")
        return
    if not result.ok:
        await reply_action_result(callback, result.text)
        return
    session = get_coop_session_by_player(storage, callback.from_user.id)
    if session is None:
        await reply_action_result(callback, result.text)
        return
    await _broadcast_coop_session(bot, storage, session, note=result.text)
    await safe_callback_answer(callback, "Готово")


@router.callback_query(F.data == "help_event:join")
async def help_event_join_callback(callback: CallbackQuery) -> None:
    from app.mini_events import join_help_event

    storage = get_storage()
    result = join_help_event(storage, callback.from_user.id)
    payload = result.payload or {}
    image = payload.get("mission_image")
    if image and payload.get("mission_active"):
        await _send_or_edit_quest_mission_frame(
            callback,
            image_bytes=image,
            caption=str(payload.get("caption") or result.text),
            note=result.text,
        )
        return
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "special_event:join")
async def special_event_join_callback(callback: CallbackQuery) -> None:
    from app.special_events import join_special_event

    storage = get_storage()
    result = join_special_event(storage, callback.from_user.id)
    payload = result.payload or {}
    image = payload.get("mission_image")
    if image and payload.get("mission_active"):
        await _send_or_edit_quest_mission_frame(
            callback,
            image_bytes=image,
            caption=str(payload.get("caption") or result.text),
            note=result.text,
        )
        return
    await reply_action_result(callback, result.text)


@router.callback_query(F.data.startswith("qmission:"))
async def quest_mission_callback(callback: CallbackQuery) -> None:
    action = (callback.data or "").removeprefix("qmission:").strip()
    storage = get_storage()
    telegram_id = callback.from_user.id

    player = storage.get_character(telegram_id, refresh_energy=False)
    dead = resolve_dead_player(storage, telegram_id, refresh_survival=False)
    if dead is not None:
        await _ensure_death_keyboard(callback, telegram_id)
        return

    try:
        if action == "leave":
            result = abandon_quest_mission(storage, telegram_id)
            await reply_action_result(callback, result.text)
            return

        if action == "medkit":
            result = use_mission_medkit(storage, telegram_id)
            payload = result.payload or {}
            if payload.get("mission_dead"):
                await _handle_quest_mission_death_callback(
                    callback, telegram_id, payload, fallback_text=result.text
                )
                return
            image = payload.get("mission_image")
            if image and payload.get("mission_active"):
                await _send_or_edit_quest_mission_frame(
                    callback,
                    image_bytes=image,
                    caption=str(payload.get("caption") or ""),
                    note=str(payload.get("move_note") or result.text),
                )
                return
            await reply_action_result(callback, result.text)
            return

        if action == "refresh":
            session = get_mission_session(storage, telegram_id)
            player = storage.get_character(telegram_id, refresh_energy=False)
            if session is None or player is None:
                await callback.answer("Активной вылазки нет.", show_alert=True)
                return
            image = render_mission_for_player(storage, telegram_id, session, player)
            await _send_or_edit_quest_mission_frame(
                callback,
                image_bytes=image,
                caption=mission_status_caption(session, player),
            )
            return

        if action.startswith("shoot:"):
            direction = action.removeprefix("shoot:")
            if direction not in {"up", "down", "left", "right"}:
                await callback.answer("Неизвестное действие.", show_alert=True)
                return
            result = shoot_quest_mission(storage, telegram_id, direction)
        elif action in {"up", "down", "left", "right"}:
            result = move_quest_mission(storage, telegram_id, action)
        else:
            await callback.answer("Неизвестное действие.", show_alert=True)
            return

        payload = result.payload or {}

        if payload.get("mission_dead"):
            await _handle_quest_mission_death_callback(
                callback, telegram_id, payload, fallback_text=result.text
            )
            return

        if payload.get("mission_done") or payload.get("mission_active") is False:
            _schedule_callback_battle_photo(storage, callback)
            await reply_action_result(callback, result.text, ephemeral=True)
            player = storage.get_character(telegram_id, refresh_energy=False)
            if player is not None and callback.message is not None:
                auto = try_auto_turn_in_contract(storage, telegram_id)
                player = storage.get_character(telegram_id, refresh_energy=False) or player
                text, keyboard = _quests_menu_payload(storage, player)
                if auto:
                    text = f"{auto}\n\n{text}"
                try:
                    menu_msg = await callback.message.answer(text, reply_markup=keyboard)
                    from app.ephemeral_messages import schedule_battle_message_deletion

                    schedule_battle_message_deletion(storage, telegram_id, menu_msg.message_id)
                except Exception:
                    logger.exception("Failed to send quest menu after mission for %s", telegram_id)
            return

        image = payload.get("mission_image")
        if not image:
            await reply_action_result(callback, result.text)
            return
        await _send_or_edit_quest_mission_frame(
            callback,
            image_bytes=image,
            caption=str(payload.get("caption") or ""),
            note=str(payload.get("move_note") or result.text),
        )
    except Exception:
        logger.exception("Quest mission callback failed for %s action=%s", telegram_id, action)
        await safe_callback_answer(callback, "Ошибка вылазки. Попробуй ещё раз или /fixme", show_alert=True)


@router.callback_query(F.data.startswith("smission:"))
async def smuggle_mission_callback(callback: CallbackQuery) -> None:
    action = (callback.data or "").removeprefix("smission:").strip()
    storage = get_storage()
    telegram_id = callback.from_user.id

    player = storage.get_character(telegram_id, refresh_energy=False)
    dead = resolve_dead_player(storage, telegram_id, refresh_survival=False)
    if dead is not None:
        await _ensure_death_keyboard(callback, telegram_id)
        return

    try:
        if action == "abandon":
            result = abandon_smuggle_mission(storage, telegram_id)
            await reply_action_result(callback, result.text)
            return

        if action == "refresh":
            session = get_smuggle_session(storage, telegram_id)
            player = storage.get_character(telegram_id, refresh_energy=False)
            if session is None or player is None:
                await callback.answer("Активного рейса нет.", show_alert=True)
                return
            image = render_smuggle_for_player(storage, telegram_id, session, player)
            await _send_or_edit_smuggle_frame(
                callback,
                image_bytes=image,
                caption=smuggle_status_caption(session, player),
            )
            return

        if action not in {"up", "down", "left", "right"}:
            await callback.answer("Неизвестное действие.", show_alert=True)
            return

        result = move_smuggle_mission(storage, telegram_id, action)
        payload = result.payload or {}

        if payload.get("mission_dead"):
            await _handle_quest_mission_death_callback(
                callback, telegram_id, payload, fallback_text=result.text
            )
            return

        if payload.get("mission_travel_started"):
            await reply_action_result(callback, result.text, bot=callback.bot)
            await publish_travel_live_eta(callback.bot, telegram_id)
            return

        if payload.get("mission_done") or payload.get("mission_active") is False:
            _schedule_callback_battle_photo(storage, callback)
            await reply_action_result(callback, result.text, ephemeral=True)
            return

        image = payload.get("mission_image")
        if not image:
            await reply_action_result(callback, result.text)
            return
        await _send_or_edit_smuggle_frame(
            callback,
            image_bytes=image,
            caption=str(payload.get("caption") or ""),
            note=str(payload.get("move_note") or result.text),
        )
    except Exception:
        logger.exception("Smuggle mission callback failed for %s action=%s", telegram_id, action)
        await safe_callback_answer(callback, "Ошибка рейса. Попробуй ещё раз или /fixme", show_alert=True)


@router.callback_query(F.data == "contract:travel_work")
async def contract_travel_work_callback(callback: CallbackQuery, bot: Bot) -> None:
    storage = get_storage()
    telegram_id = callback.from_user.id
    player = storage.get_character(telegram_id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    active = storage.get_active_contract(telegram_id)
    if not active or str(active.get("stage", "")) != "work":
        await callback.answer("Сейчас некуда ехать по контракту.", show_alert=True)
        return
    template = QUEST_CONTRACTS.get(str(active.get("template_key", "")))
    if template is None:
        await callback.answer("Контракт не найден.", show_alert=True)
        return
    dest = template.work_location
    if player.location == dest:
        await callback.answer("Ты уже на точке задания.", show_alert=True)
        return
    bound = storage.get_bound_transport(telegram_id)
    preferred_mode: str | None = None
    if bound in ("niva", "truck"):
        preferred_mode = bound
    result = travel_to(storage, telegram_id, dest, transport_mode=preferred_mode)
    if not result.ok:
        await reply_action_result(callback, result.text)
        return
    await safe_callback_answer(callback, "В путь!")
    if callback.message is not None:
        await callback.message.answer(action_result_text(telegram_id, result.text))
    else:
        await bot.send_message(telegram_id, action_result_text(telegram_id, result.text))
    await publish_travel_live_eta(bot, telegram_id)
    player = storage.get_character(telegram_id, refresh_energy=False)
    if player is not None:
        text, keyboard = _quests_menu_payload(storage, player)
        try:
            await edit_menu_message(callback, text, keyboard, answer_callback=False)
        except TelegramBadRequest:
            pass


@router.callback_query(F.data == "contract:go_home")
async def contract_go_home_callback(callback: CallbackQuery, bot: Bot) -> None:
    storage = get_storage()
    telegram_id = callback.from_user.id
    player = storage.get_character(telegram_id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    home = faction_home_base(player.faction)
    if player.location == home:
        await callback.answer("Ты уже на базе.", show_alert=True)
        return
    active = storage.get_active_contract(telegram_id)
    if not active or str(active.get("stage", "")) != "return":
        await callback.answer("Сейчас нечего везти на базу.", show_alert=True)
        return
    bound = storage.get_bound_transport(telegram_id)
    preferred_mode: str | None = None
    if bound in ("niva", "truck"):
        preferred_mode = bound
    result = travel_to(storage, telegram_id, home, transport_mode=preferred_mode)
    if not result.ok:
        await reply_action_result(callback, result.text)
        return
    await safe_callback_answer(callback, "На базу!")
    if callback.message is not None:
        await callback.message.answer(action_result_text(telegram_id, result.text))
    else:
        await bot.send_message(telegram_id, action_result_text(telegram_id, result.text))
    await publish_travel_live_eta(bot, telegram_id)
    player = storage.get_character(telegram_id, refresh_energy=False)
    if player is not None:
        text, keyboard = _quests_menu_payload(storage, player)
        try:
            await edit_menu_message(callback, text, keyboard, answer_callback=False)
        except TelegramBadRequest:
            pass


@router.callback_query(F.data == "contract:cancel")
async def contract_cancel_callback(callback: CallbackQuery) -> None:
    result = cancel_quest_contract(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is not None:
        text, keyboard = _quests_menu_payload(storage, player)
        await edit_menu_message(callback, text, keyboard, answer_callback=False)



@router.message(F.text == "☠️ Смерти")
async def show_death_log(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    text = build_death_log_text(get_storage(), player.telegram_id)
    await message.answer(text, reply_markup=_pda_keyboard_for(player))


@router.message(F.text == "💎 Арты")
async def show_my_artifacts(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    from app.artifact_features import build_my_artifacts_text

    text = build_my_artifacts_text(get_storage(), player.telegram_id)
    await message.answer(text, reply_markup=_pda_keyboard_for(player))


@router.message(F.text == "📊 Дроп")
async def show_artifact_drop_table(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    from app.artifact_features import build_artifact_drop_table_text
    from app.game_logic import best_detector_base_chance

    text = build_artifact_drop_table_text(
        get_storage(),
        player.location,
        best_detector_base_chance(player) or 17,
    )
    await message.answer(text, reply_markup=_pda_keyboard_for(player))


@router.message(F.text == "💎 Находки")
async def show_artifact_find_log(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    text = build_artifact_find_log_text(get_storage(), player.telegram_id)
    await message.answer(text, reply_markup=_pda_keyboard_for(player))


@router.callback_query(F.data == "death:log")
async def show_death_log_callback(callback: CallbackQuery) -> None:
    """Журнал смертей (из КПК, когда игрок жив)."""
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    text = build_death_log_text(get_storage(), player.telegram_id)
    await safe_callback_answer(callback)
    if callback.message is not None:
        await callback.message.answer(text)


@router.message(F.text == "📡 Статус")
async def show_quick_status(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    text = build_quick_status_text(get_storage(), player.telegram_id)
    await message.answer(text, reply_markup=main_menu_keyboard())


@router.message(F.text == "📟 КПК")
async def show_pda(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    await message.answer(
        "📟 КПК сталкера\n"
        "Профиль, связь, рейтинг, карта, журналы, артефакты, игроки и рефералка.",
        reply_markup=_pda_keyboard_for(player),
    )


@router.message(F.text == "🔗 Реферальная система")
async def show_referral_system(message: Message, bot: Bot) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    referral_link = None
    try:
        me = await bot.get_me()
        if me.username:
            referral_link = build_referral_link(me.username, player.telegram_id)
    except Exception:
        logger.exception("Failed to resolve bot username for referral link")
    await message.answer(
        _build_referral_system_text(referral_link=referral_link),
        reply_markup=_pda_keyboard_for(player),
    )


@router.message(F.text == "💬 Чаты")
async def show_pda_chats(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    await message.answer(_build_pda_chats_text(player), reply_markup=_pda_keyboard_for(player))


@router.message(F.text == "📊 Статистика")
async def show_player_stats(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    text = build_player_stats_text(get_storage(), player.telegram_id)
    await message.answer(text, reply_markup=_pda_keyboard_for(player))


@router.message(F.text == "📅 Ежедневка")
async def show_daily_login(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    result = claim_daily_login(get_storage(), player.telegram_id)
    await message.answer(result.text, reply_markup=_pda_keyboard_for(player))


@router.message(F.text == "🔔 Уведомления")
async def show_notify_prefs(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    prefs = get_notify_prefs(get_storage(), player.telegram_id)
    await message.answer(build_notify_prefs_text(prefs), reply_markup=notify_prefs_keyboard(prefs))


@router.callback_query(F.data.startswith("notify:toggle:"))
async def notify_toggle_callback(callback: CallbackQuery) -> None:
    key = (callback.data or "").removeprefix("notify:toggle:").strip()
    storage = get_storage()
    prefs = toggle_notify_pref(storage, callback.from_user.id, key)
    await safe_callback_answer(callback, "Готово")
    if callback.message is not None:
        try:
            await callback.message.edit_text(
                build_notify_prefs_text(prefs),
                reply_markup=notify_prefs_keyboard(prefs),
            )
        except TelegramBadRequest:
            pass


@router.message(F.text.in_({"🔥 Как не сдохнуть", "📘 Обучение"}))
async def show_tutorial(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    text, page, total = build_tutorial_page(0)
    await message.answer(text, reply_markup=tutorial_keyboard(page, total))


@router.callback_query(F.data.startswith("tutorial:page:"))
async def tutorial_page_callback(callback: CallbackQuery) -> None:
    raw_page = (callback.data or "").removeprefix("tutorial:page:").strip()
    try:
        requested_page = int(raw_page)
    except ValueError:
        requested_page = 0
    text, page, total = build_tutorial_page(requested_page)
    bonus_note = ""
    if page == total - 1:
        bonus_note = claim_tutorial_completion(get_storage(), callback.from_user.id)
    await safe_callback_answer(callback)
    if callback.message is not None:
        try:
            await callback.message.edit_text(
                f"{text}{bonus_note}",
                reply_markup=tutorial_keyboard(page, total),
            )
        except TelegramBadRequest:
            pass


@router.message(F.text == "🏛 Клановые задачи")
async def show_clan_quest(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    storage = get_storage()
    text = build_clan_quest_overview(storage, player.telegram_id)
    await message.answer(
        text,
        reply_markup=clan_quest_keyboard(can_claim=can_claim_clan_quest(storage, player.telegram_id)),
    )


@router.callback_query(F.data == "clanquest:open")
async def clan_quest_open_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    text = build_clan_quest_overview(storage, callback.from_user.id)
    can_claim = can_claim_clan_quest(storage, callback.from_user.id)
    await safe_callback_answer(callback)
    await edit_menu_message(
        callback,
        text,
        clan_quest_keyboard(can_claim=can_claim),
        answer_callback=False,
    )


@router.callback_query(F.data == "clanquest:claim")
async def clan_quest_claim_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    result = claim_clan_quest(storage, callback.from_user.id)
    await reply_action_result(callback, result.text)
    text = build_clan_quest_overview(storage, callback.from_user.id)
    can_claim = can_claim_clan_quest(storage, callback.from_user.id)
    await edit_menu_message(
        callback,
        text,
        clan_quest_keyboard(can_claim=can_claim),
        answer_callback=False,
    )


@router.message(Command("cancel"), F.chat.type == "private")
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    current = await state.get_state()
    if current is None:
        await message.answer("Нечего отменять.")
        return
    await state.clear()
    await message.answer("Ввод отменён.", reply_markup=main_menu_keyboard())


@router.message(F.text == "⬅️ В меню")
async def pda_back_to_menu(message: Message, state: FSMContext) -> None:
    if await state.get_state():
        await state.clear()
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    await message.answer("Главное меню.", reply_markup=main_menu_keyboard())


@router.message(F.text == "🏆 Рейтинг")
async def show_rating(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    await message.answer(
        build_rating_menu_text(),
        reply_markup=ratings_keyboard(),
    )


@router.message(nav_button("🗺 Карта"))
async def show_zone_map(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    try:
        locations = get_storage().get_locations()
        image_bytes = build_zone_map_image(
            locations,
            current_location=player.location,
            player_faction=player.faction,
            show_markers=True,
        )
        image = BufferedInputFile(image_bytes, filename="zone_map.jpg")
        caption = (
            "Карта Зоны.\n"
            "Метка: тип территории; контроль; сила NPC.\n"
            "Кольцо = тип точки, заливка = фракция."
        )
        keyboard = _pda_keyboard_for(player)
        if len(image_bytes) > TELEGRAM_PHOTO_MAX_BYTES:
            await message.answer_document(
                document=image,
                caption=caption,
                reply_markup=keyboard,
            )
        else:
            try:
                await message.answer_photo(
                    photo=image,
                    caption=caption,
                    reply_markup=keyboard,
                )
            except Exception:
                logger.exception(
                    "sendPhoto failed for zone map user %s, retry as document",
                    message.from_user.id,
                )
                await message.answer_document(
                    document=image,
                    caption=caption,
                    reply_markup=keyboard,
                )
    except Exception:
        logger.exception("Failed to build/send zone map for user %s", message.from_user.id)
        await message.answer(
            "Не удалось загрузить карту. Попробуй ещё раз через минуту.",
            reply_markup=_pda_keyboard_for(player),
        )


def _work_available_on_location(storage, player, location: str) -> bool:
    """Активный контракт «работа» на текущей локации → кнопка «Выполнить работу»."""
    active = storage.get_active_contract(player.telegram_id) or {}
    if str(active.get("stage", "")) != "work":
        return False
    template = QUEST_CONTRACTS.get(str(active.get("template_key", "")))
    return bool(template and str(template.work_location) == str(location))


@router.message(nav_button("📍 Локация"))
async def show_location_zones(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    if is_traveling(player):
        await message.answer("Ты в пути, вылазки недоступны.")
        return

    storage = get_storage()
    location = player.location
    is_home = location == faction_home_base(player.faction)
    from app.location_zones import location_requires_blockpost

    if location_requires_blockpost(storage, player):
        owner = str((storage.get_location(location) or {}).get("controlled_by") or "")
        text = (
            f"🚧 Блокпост «{owner}»\n\n"
            "Локация под контролем чужой группировки. Вход только через блокпост:\n"
            "2 лёгких бойца. Прорвись силой (урон и шанс зависят от твоей силы) — "
            "и ходи по локации свободно.\n\n"
            "После прорыва блокпост остаётся прорванным для тебя."
        )
        await message.answer(text, reply_markup=blockpost_keyboard())
        return

    zones = location_zones_for(location)
    zones_status = [
        (
            zone,
            artifact_hunt_cd_remaining_text(storage, player.telegram_id, location)
            if str(zone.get("kind") or "") == "anomaly"
            else zone_cooldown_remaining_text(storage, player.telegram_id, location, zone["id"]),
        )
        for zone in zones
    ]

    lines = [f"📍 Локация: {location}"]
    if is_home:
        lines.append("Здесь расположена база твоей группировки — торговец и 🎒 пополнение снаряжения.")
    else:
        for owner, base in FACTION_HOME_BASE.items():
            if location == base and owner != player.faction:
                lines.append(f"⛔ Это база группировки «{owner}» — чужим вход запрещён, пополнение недоступно.")
    is_secret_trader_spot = location == SECRET_TRADER_LOCATION
    if is_secret_trader_spot:
        lines.append("Здесь орудует Бунс — тайный торговец, скупает информацию")
    if zones:
        lines.append("")
        lines.extend(build_location_zones_caption(storage, player.telegram_id, location, zones_status))
    else:
        lines.append("Здесь пока нет исследованных зон.")
    caption = "\n".join(lines)

    from app.special_events import (
        special_event_button_label,
        special_event_is_joinable,
    )

    special_label = (
        special_event_button_label(storage)
        if special_event_is_joinable(storage, player.telegram_id)
        else None
    )

    fallback_keyboard = location_zones_keyboard(
        location,
        zones_status,
        is_home_base=is_home,
        show_secret_trader=is_secret_trader_spot,
        resupply_cooldown=resupply_cooldown_text(storage, player.telegram_id) if is_home else None,
        special_label=special_label,
        work_available=_work_available_on_location(storage, player, location),
    )

    from app.player_busy import player_busy_reason

    # «Открытая локация»: если игрок свободен — рисуем карту с прогулкой.
    # Занят (вылазка/бой/лаборатория/путь) или ошибка рендера — старое
    # поведение (превью + список кнопок-зон) как фолбэк.
    busy = player_busy_reason(storage, player.telegram_id)
    if busy is None:
        try:
            x, y = get_walk_position(storage, player.telegram_id)
            current_zone = zone_at(location, x, y, player.faction)
            walk_image = render_walk_frame(storage, player)
            walk_keyboard = location_walk_keyboard(
                {"x": x, "y": y, "zone": current_zone},
                location,
                zones_status,
                is_home=is_home,
                show_secret_trader=is_secret_trader_spot,
                resupply_cooldown=resupply_cooldown_text(storage, player.telegram_id) if is_home else None,
                special_label=special_label,
                work_available=_work_available_on_location(storage, player, location),
            )
            walk_caption = caption + f"\n\n🗺 Ты на клетке X {x + 1} · Y {y + 1}"
            if current_zone is not None:
                walk_caption += f"\n📍 Ты в зоне: {current_zone.get('label') or current_zone.get('id')}"
            image = BufferedInputFile(walk_image, filename="location_walk.png")
            await message.answer_photo(photo=image, caption=walk_caption, reply_markup=walk_keyboard)
            return
        except Exception:
            logger.exception("Failed to render location walk for user %s", message.from_user.id)
    else:
        await message.answer(busy)

    try:
        thumb = _load_location_thumb(location)
        if thumb is None:
            await message.answer(caption, reply_markup=fallback_keyboard)
            return
        buf = BytesIO()
        thumb.convert("RGB").save(buf, format="PNG", optimize=True)
        image = BufferedInputFile(buf.getvalue(), filename="location_thumb.png")
        await message.answer_photo(photo=image, caption=caption, reply_markup=fallback_keyboard)
    except Exception:
        logger.exception("Failed to send location zones for user %s", message.from_user.id)
        await message.answer(caption, reply_markup=fallback_keyboard)


@router.message(F.text == "👥 Игроки")
async def show_players(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    text, items = build_players_root_text(get_storage())
    await message.answer(text, reply_markup=players_factions_keyboard(items))


async def _send_faction_broadcast(message: Message, bot: Bot, custom_text: str | None = None) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    storage = get_storage()
    result = build_faction_broadcast_text(storage, player.telegram_id, custom_text=custom_text)
    if not result.ok:
        await message.answer(result.text)
        return
    targets = list_faction_broadcast_targets(storage, player.telegram_id)
    sent = 0
    for target_id in targets:
        try:
            await bot.send_message(target_id, result.text)
            sent += 1
        except Exception:
            logger.exception("Failed to deliver faction broadcast to %s", target_id)
    await message.answer(f"{result.text}\n\nДоставлено бойцам: {sent}.")


@router.message(F.text == "📣 Сбор")
async def faction_broadcast_button(message: Message, bot: Bot) -> None:
    await _send_faction_broadcast(message, bot)


@router.message(Command("сбор"), F.chat.type == "private")
@router.message(Command("sbor"), F.chat.type == "private")
async def faction_broadcast_command(message: Message, bot: Bot) -> None:
    parts = (message.text or "").split(maxsplit=1)
    custom = parts[1].strip() if len(parts) > 1 else None
    await _send_faction_broadcast(message, bot, custom_text=custom)


async def _resolve_support_recipient_ids(bot: Bot) -> list[int]:
    """ADMIN_IDS + @potych / @Andreyteacher1 (если бот может их резолвить)."""
    ids: list[int] = []
    seen: set[int] = set()
    for uid in admin_ids:
        value = int(uid)
        if value > 0 and value not in seen:
            seen.add(value)
            ids.append(value)
    for username in SUPPORT_CONTACT_USERNAMES:
        try:
            chat = await bot.get_chat("@" + username)
            uid = int(getattr(chat, "id", 0) or 0)
        except Exception:
            logger.debug("Support username lookup failed for @%s", username, exc_info=True)
            continue
        if uid > 0 and uid not in seen:
            seen.add(uid)
            ids.append(uid)
    return ids


def _format_support_ticket(
    *,
    sender_id: int,
    nickname: str,
    username: str | None,
    body: str,
) -> str:
    uname = f"@{username}" if username else "—"
    return (
        "🆘 <b>Обращение в поддержку</b>\n"
        f"От: {h(nickname)} (id <code>{sender_id}</code>, {h(uname)})\n"
        f"Текст:\n{h(body)}"
    )


async def _deliver_support_ticket(bot: Bot, message: Message, body: str) -> None:
    text = (body or "").strip()
    if not text:
        await message.answer(
            "Напиши текст обращения после команды или одним сообщением.\n"
            "Пример: /поддержка не работает переход на Янтарь"
            f"{FSM_CANCEL_HINT}"
        )
        return
    if len(text) > SUPPORT_MESSAGE_MAX_LEN:
        await message.answer(
            f"Слишком длинное сообщение (макс. {SUPPORT_MESSAGE_MAX_LEN} символов). Сократи текст."
        )
        return

    player = get_storage().get_character(message.from_user.id, refresh_energy=False)
    nickname = player.nickname if player is not None else (message.from_user.full_name or "Игрок")
    ticket = _format_support_ticket(
        sender_id=message.from_user.id,
        nickname=str(nickname),
        username=message.from_user.username,
        body=text,
    )
    recipients = await _resolve_support_recipient_ids(bot)
    delivered = 0
    for uid in recipients:
        try:
            await bot.send_message(uid, ticket, parse_mode="HTML")
            delivered += 1
        except Exception:
            logger.exception("Failed to deliver support ticket to %s", uid)

    if delivered > 0:
        await message.answer("Сообщение отправлено разработчикам.")
    else:
        await message.answer(
            "Не удалось доставить сообщение. Попробуй позже или напиши админу в чате Зоны."
        )


@router.message(Command("поддержка"), F.chat.type == "private")
@router.message(Command("support"), F.chat.type == "private")
@router.message(Command("podderzhka"), F.chat.type == "private")
async def support_command(message: Message, state: FSMContext, bot: Bot, command: CommandObject) -> None:
    body = (command.args or "").strip()
    if body:
        await state.clear()
        await _deliver_support_ticket(bot, message, body)
        return
    await state.set_state(Registration.support_message)
    await message.answer(
        "Напиши одним сообщением, что случилось (баг / вопрос / идея).\n"
        "Сообщение уйдёт разработчикам (@potych, @Andreyteacher1)."
        f"{FSM_CANCEL_HINT}"
    )


@router.message(Registration.support_message, F.chat.type == "private")
async def process_support_message(message: Message, state: FSMContext, bot: Bot) -> None:
    text = (message.text or "").strip()
    if not text:
        await message.answer("Нужен текст обращения. Или /cancel.")
        return
    if text.startswith("/"):
        await message.answer("Сейчас ждём текст обращения. Отмена: /cancel.")
        return
    await state.clear()
    await _deliver_support_ticket(bot, message, text)


def _extract_broadcast_body(raw_command_text: str) -> str | None:
    parts = (raw_command_text or "").split(maxsplit=1)
    if len(parts) < 2:
        return None
    body = parts[1].strip()
    if len(body) >= 2 and (
        (body[0] == body[-1] and body[0] in {'"', "'"})
        or (body.startswith("«") and body.endswith("»"))
    ):
        if body.startswith("«") and body.endswith("»"):
            body = body[1:-1].strip()
        else:
            body = body[1:-1].strip()
    return body or None


@router.message(Command("всем"), F.chat.type == "private")
@router.message(Command("all"), F.chat.type == "private")
async def broadcast_all_command(message: Message, bot: Bot) -> None:
    sender_id = message.from_user.id
    if not is_admin_user(sender_id):
        await message.answer("Команда доступна только администратору.")
        return

    body = _extract_broadcast_body(message.text or "")
    if body is None:
        await message.answer(
            "Использование: /всем [текст]\n"
            "Пример: /всем Внимание, сталкеры! Выброс через час."
        )
        return

    sender = get_storage().get_character(sender_id, refresh_energy=False)
    sender_name = h(sender.nickname if sender is not None else str(sender_id))
    text = f"📢 Объявление:\n{h(body)}\n\n— {sender_name}"

    targets = [tid for tid in get_storage().list_player_ids() if tid != sender_id]
    sent = 0
    for target_id in targets:
        try:
            await bot.send_message(target_id, text)
            sent += 1
        except Exception:
            logger.exception("Failed to deliver global broadcast to %s", target_id)

    await message.answer(f"{text}\n\nДоставлено игрокам: {sent}.")


async def _admin_emission_broadcast(bot: Bot, storage: Storage, text: str) -> int:
    """Разослать оповещение о Выбросе всем игрокам с автоудалением через час."""
    from app.ephemeral_messages import (
        BATTLE_MESSAGE_TTL_SECONDS,
        schedule_messages_deletion,
    )

    delivered: dict[str, int] = {}
    for raw_pid in storage.list_player_ids():
        try:
            sent_msg = await bot.send_message(int(raw_pid), text)
            if sent_msg is not None and getattr(sent_msg, "message_id", 0):
                delivered[str(int(raw_pid))] = int(sent_msg.message_id)
            await asyncio.sleep(0.05)
        except Exception:
            logger.debug("admin emission broadcast failed (%s)", raw_pid, exc_info=True)
    if delivered:
        schedule_messages_deletion(
            storage,
            delivered,
            ttl_seconds=BATTLE_MESSAGE_TTL_SECONDS,
            kind="admin_notice",
        )
    return len(delivered)


@router.message(Command("выброс"), F.chat.type == "private")
@router.message(Command("vybros"), F.chat.type == "private")
async def admin_emission_command(message: Message, bot: Bot, command: CommandObject) -> None:
    """Админ-команда Выброса: «/выброс [минуты]» запускает, «/выброс стоп» отменяет."""
    if not is_admin_user(message.from_user.id):
        await message.answer("Команда только для администратора.")
        return

    from app.game_logic import cancel_emission, trigger_emission

    storage = get_storage()
    args = (command.args or "").strip().split()
    word = args[0].lower() if args else ""
    if word in ("стоп", "stop", "отмена", "cancel", "сброс"):
        result = cancel_emission(storage)
        await message.answer(getattr(result, "text", str(result)))
        return

    minutes = 0
    if args:
        try:
            minutes = max(0, min(180, int(word)))
        except (TypeError, ValueError):
            await message.answer(
                "Формат: /выброс [минуты] | /выброс стоп\n"
                "Примеры: «/выброс» — волны сразу, «/выброс 15» — через 15 минут."
            )
            return

    try:
        text, notify_ids, killed = trigger_emission(storage, minutes=minutes)
    except Exception as exc:
        logger.exception("admin emission failed")
        await message.answer(f"Не удалось запустить Выброс: {exc}")
        return

    if not text:
        await message.answer("Выброс запущен, но оповещать некого (нет игроков).")
        return

    delivered = await _admin_emission_broadcast(bot, storage, text)
    tail = f"\n\nУбитых волной: {len(killed)}." if killed else ""
    when = "сразу" if minutes <= 0 else f"через ~{minutes} мин"
    await message.answer(
        f"☢️ Выброс запущен ({when}).\n"
        f"Оповещено игроков: {delivered}.{tail}"
    )


@router.callback_query(F.data == "players:root")
async def players_root_callback(callback: CallbackQuery) -> None:
    text, items = build_players_root_text(get_storage())
    await edit_menu_message(callback, text, players_factions_keyboard(items))


@router.callback_query(F.data.startswith("players:f:"))
async def players_faction_page_callback(callback: CallbackQuery) -> None:
    parts = (callback.data or "").split(":")
    # players:f:<faction_key>:<page>
    if len(parts) < 4:
        await callback.answer("Некорректная страница.", show_alert=True)
        return
    faction_key = parts[2]
    try:
        page = int(parts[3])
    except ValueError:
        await callback.answer("Некорректный номер страницы.", show_alert=True)
        return
    text, safe_key, safe_page, total_pages, page_players = build_players_faction_page_text(
        get_storage(),
        faction_key,
        page,
    )
    await edit_menu_message(
        callback,
        text,
        players_faction_page_keyboard(
            safe_key,
            page=safe_page,
            total_pages=total_pages,
            players=page_players,
            self_id=callback.from_user.id,
        ),
    )


@router.callback_query(F.data == "ratings:stats")
async def show_character_stats_callback(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    text = build_character_stats_overview(get_storage(), player.telegram_id)
    await edit_menu_message(callback, text, None)


@router.callback_query(F.data == "ratings:achievements")
async def show_achievements_callback(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    text = build_achievements_overview(get_storage(), player.telegram_id)
    await edit_menu_message(callback, text, None)


@router.callback_query(F.data == "ratings:medals")
async def show_medals_callback(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    from app.player_medals import format_medals_overview, sync_player_medals

    sync_player_medals(get_storage(), player.telegram_id)
    text = format_medals_overview(get_storage(), player.telegram_id)
    await edit_menu_message(callback, text, None)


@router.callback_query(F.data == "ratings:menu")
@router.callback_query(F.data == "ratings:leaderboard")
async def show_ratings_menu_callback(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    await edit_menu_message(callback, build_rating_menu_text(), ratings_keyboard())


@router.callback_query(F.data == "ratings:factions")
async def show_faction_ratings_callback(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    text = build_faction_rating_overview(get_storage(), player.telegram_id)
    await edit_menu_message(callback, text, ratings_keyboard())
    await callback.answer()


@router.callback_query(F.data.startswith("rating:alltime:page:"))
@router.callback_query(F.data.startswith("rating:season:page:"))
@router.callback_query(F.data.startswith("rating:page:"))
async def show_rating_callback(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа через /start.", show_alert=True)
        return
    page = 0
    mode = "alltime"
    raw = callback.data or ""
    if raw.startswith("rating:season:page:"):
        mode = "season"
        try:
            page = int(raw.rsplit(":", maxsplit=1)[-1])
        except ValueError:
            page = 0
    elif raw.startswith("rating:alltime:page:"):
        try:
            page = int(raw.rsplit(":", maxsplit=1)[-1])
        except ValueError:
            page = 0
    elif raw.startswith("rating:page:"):
        try:
            page = int(raw.rsplit(":", maxsplit=1)[-1])
        except ValueError:
            page = 0
    storage = get_storage()
    if mode == "season":
        text, safe_page, total_pages = build_season_rating_overview(
            storage,
            player.telegram_id,
            page=page,
        )
    else:
        text, safe_page, total_pages = build_rating_overview(
            storage,
            player.telegram_id,
            page=page,
        )
    await edit_menu_message(
        callback,
        text,
        rating_page_keyboard(mode=mode, page=safe_page, total_pages=total_pages),
    )


@router.message(F.text == "⚡ Выпить энергетик")
async def drink_energy(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_busy(message, player.telegram_id):
        return
    result = use_energy_drink(get_storage(), message.from_user.id)
    await message.answer(action_result_text(message.from_user.id, result.text))


@router.callback_query(F.data == "use:energy_drink")
async def use_energy_drink_callback(callback: CallbackQuery) -> None:
    result = use_energy_drink(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "use:nitrous_oxide")
async def use_nitrous_oxide_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    telegram_id = callback.from_user.id
    player = storage.get_character(telegram_id, refresh_energy=False)
    was_traveling = player is not None and is_traveling(player)
    result = use_nitrous_oxide(storage, telegram_id)
    await reply_action_result(callback, result.text)
    if result.ok and was_traveling:
        await publish_travel_live_eta(callback.bot, telegram_id)


@router.callback_query(F.data == "use:medkit")
async def use_medkit_callback(callback: CallbackQuery) -> None:
    result = use_medkit(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "use:medkit_army")
async def use_medkit_army_callback(callback: CallbackQuery) -> None:
    result = use_medkit_army(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "use:medkit_science")
async def use_medkit_science_callback(callback: CallbackQuery) -> None:
    result = use_medkit_science(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "use:vodka")
async def use_vodka_callback(callback: CallbackQuery) -> None:
    result = use_vodka(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "use:antirad")
async def use_antirad_callback(callback: CallbackQuery) -> None:
    result = use_antirad(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "use:antibiotic")
async def use_antibiotic_callback(callback: CallbackQuery) -> None:
    result = use_antibiotic(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "use:bread")
async def use_bread_callback(callback: CallbackQuery) -> None:
    result = use_bread(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "use:sausage")
async def use_sausage_callback(callback: CallbackQuery) -> None:
    result = use_sausage(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "use:stew")
async def use_stew_callback(callback: CallbackQuery) -> None:
    result = use_stew(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "use:water_bottle")
async def use_water_callback(callback: CallbackQuery) -> None:
    result = use_water(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "use:mineral_water")
async def use_mineralka_callback(callback: CallbackQuery) -> None:
    result = use_mineralka(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "use:beard_tea")
async def use_beard_tea_callback(callback: CallbackQuery) -> None:
    result = use_beard_tea(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "use:stash_case")
async def use_stash_case_callback(callback: CallbackQuery) -> None:
    result = open_stash(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


async def _send_or_edit_hunt_frame(
    callback: CallbackQuery,
    *,
    image_bytes: bytes,
    caption: str,
    note: str | None = None,
    combat: bool = False,
) -> None:
    media = BufferedInputFile(image_bytes, filename="artifact_hunt.png")
    text = caption if not note else f"{caption}\n\n{note}"
    markup = artifact_hunt_combat_keyboard() if combat else artifact_hunt_keyboard()
    try:
        if callback.message and callback.message.photo:
            await callback.message.edit_media(
                media=InputMediaPhoto(media=media, caption=text),
                reply_markup=markup,
            )
        elif callback.message:
            await callback.message.answer_photo(photo=media, caption=text, reply_markup=markup)
            try:
                await callback.message.delete()
            except TelegramBadRequest:
                pass
        else:
            await callback.bot.send_photo(
                callback.from_user.id,
                photo=media,
                caption=text,
                reply_markup=markup,
            )
    except TelegramBadRequest:
        await callback.bot.send_photo(
            callback.from_user.id,
            photo=media,
            caption=text,
            reply_markup=markup,
        )
    finally:
        await safe_callback_answer(callback)


async def _send_or_edit_lair_frame(
    callback: CallbackQuery,
    *,
    image_bytes: bytes,
    caption: str,
    note: str | None = None,
) -> None:
    from app.lair_hunt import lair_keyboard

    media = BufferedInputFile(image_bytes, filename="lair_hunt.png")
    text = caption if not note else f"{caption}\n\n{note}"
    markup = lair_keyboard()
    try:
        if callback.message and callback.message.photo:
            await callback.message.edit_media(
                media=InputMediaPhoto(media=media, caption=text),
                reply_markup=markup,
            )
        elif callback.message:
            await callback.message.answer_photo(photo=media, caption=text, reply_markup=markup)
            try:
                await callback.message.delete()
            except TelegramBadRequest:
                pass
        else:
            await callback.bot.send_photo(callback.from_user.id, photo=media, caption=text, reply_markup=markup)
    except TelegramBadRequest:
        await callback.bot.send_photo(callback.from_user.id, photo=media, caption=text, reply_markup=markup)
    finally:
        await safe_callback_answer(callback)


@router.callback_query(F.data.startswith("lair:"))
async def lair_action_callback(callback: CallbackQuery) -> None:
    """Зачистка логова мутантов: ходы и выход."""
    action = (callback.data or "").removeprefix("lair:").strip()
    storage = get_storage()
    telegram_id = callback.from_user.id
    try:
        from app.lair_hunt import abandon_lair_hunt, move_lair_hunt, shoot_lair_hunt

        if action == "leave":
            result = abandon_lair_hunt(storage, telegram_id)
            await reply_action_result(callback, result.text)
            return
        if action.startswith("shoot:"):
            result = shoot_lair_hunt(storage, telegram_id, action.removeprefix("shoot:").strip())
            payload = result.payload or {}
            image = payload.get("lair_image")
            if image and payload.get("lair_active"):
                await _send_or_edit_lair_frame(
                    callback,
                    image_bytes=image,
                    caption=str(payload.get("caption") or result.text),
                    note=str(payload.get("move_note") or "") or None,
                )
                return
            await reply_action_result(callback, result.text)
            return
        result = move_lair_hunt(storage, telegram_id, action)
        payload = result.payload or {}
        image = payload.get("lair_image")
        if image and payload.get("lair_active"):
            await _send_or_edit_lair_frame(
                callback,
                image_bytes=image,
                caption=str(payload.get("caption") or result.text),
                note=str(payload.get("move_note") or "") or None,
            )
            return
        await reply_action_result(callback, result.text)
    except Exception:
        logger.exception("Lair callback failed for %s action=%s", telegram_id, action)
        await safe_callback_answer(callback, "Ошибка логова. Попробуй ещё раз или /fixme", show_alert=True)


@router.callback_query(F.data == "artifact:search")
async def artifact_search_callback(callback: CallbackQuery) -> None:
    result = start_artifact_hunt(get_storage(), callback.from_user.id)
    payload = result.payload or {}
    image = payload.get("hunt_image")
    if image and payload.get("hunt_active"):
        await _send_or_edit_hunt_frame(
            callback,
            image_bytes=image,
            caption=str(payload.get("caption") or result.text),
            note=result.text if payload.get("hunt_started") else None,
        )
        return
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "artifact:search:deep")
async def artifact_search_deep_callback(callback: CallbackQuery) -> None:
    await reply_action_result(
        callback,
        "Глубокий поиск временно отключён. Используй обычный поиск артефактов.",
    )


@router.callback_query(F.data.startswith("hunt:"))
async def artifact_hunt_callback(callback: CallbackQuery) -> None:
    action = (callback.data or "").removeprefix("hunt:").strip()
    storage = get_storage()
    telegram_id = callback.from_user.id

    player = storage.get_character(telegram_id, refresh_energy=False)
    dead = resolve_dead_player(storage, telegram_id, refresh_survival=False)
    if dead is not None:
        await _ensure_death_keyboard(callback, telegram_id)
        return

    try:
        if action == "leave":
            _schedule_callback_battle_photo(storage, callback)
            result = abandon_artifact_hunt(storage, telegram_id)
            await reply_action_result(callback, result.text, ephemeral=True)
            return

        if action == "medkit":
            result = hunt_medkit_action(storage, telegram_id)
            payload = result.payload or {}
            image = payload.get('hunt_image')
            if image:
                await _send_or_edit_hunt_frame(
                    callback,
                    image_bytes=image,
                    caption=str(payload.get('caption') or ''),
                    note=str(payload.get('move_note') or result.text),
                    combat=bool(payload.get('hunt_combat')),
                )
                return
            await reply_action_result(callback, result.text, ephemeral=True)
            return

        if action == "flee" or action.startswith("attack:"):
            sub = action.removeprefix("attack:") if action.startswith("attack:") else "flee"
            result = hunt_combat_action(storage, telegram_id, sub)
            payload = result.payload or {}
            if payload.get('hunt_dead'):
                await _handle_quest_mission_death_callback(callback, telegram_id, payload, fallback_text=result.text)
                return
            image = payload.get('hunt_image')
            if not image:
                await reply_action_result(callback, result.text, ephemeral=True)
                return
            await _send_or_edit_hunt_frame(
                callback,
                image_bytes=image,
                caption=str(payload.get('caption') or ''),
                note=str(payload.get('move_note') or result.text),
                combat=bool(payload.get('hunt_combat')),
            )
            return
        if action == "refresh":
            session = get_hunt_session(storage, telegram_id)
            player = storage.get_character(telegram_id, refresh_energy=False)
            if session is None or player is None:
                await callback.answer("Активной вылазки нет.", show_alert=True)
                return
            image = render_hunt_for_player(storage, telegram_id, session, player)
            await _send_or_edit_hunt_frame(
                callback,
                image_bytes=image,
                caption=hunt_status_caption(session, player),
                combat=bool(session.combat),
            )
            return

        if action.startswith("shoot:"):
            shoot_dir = action.removeprefix("shoot:").strip()
            if shoot_dir not in {"up", "down", "left", "right"}:
                await callback.answer("Неизвестное направление.", show_alert=True)
                return
            result = shoot_artifact_hunt(storage, telegram_id, shoot_dir)
            payload = result.payload or {}
            image = payload.get("hunt_image")
            if image:
                await _send_or_edit_hunt_frame(
                    callback,
                    image_bytes=image,
                    caption=str(payload.get("caption") or ""),
                    note=str(payload.get("move_note") or result.text),
                )
            else:
                await reply_action_result(callback, result.text)
            return

        if action not in {"up", "down", "left", "right"}:
            await callback.answer("Неизвестное действие.", show_alert=True)
            return

        result = move_artifact_hunt(storage, telegram_id, action)
        payload = result.payload or {}

        if payload.get("hunt_dead"):
            await _handle_quest_mission_death_callback(
                callback, telegram_id, payload, fallback_text=result.text
            )
            return

        if payload.get("hunt_done") or payload.get("hunt_active") is False:
            _schedule_callback_battle_photo(storage, callback)
            await reply_action_result(callback, result.text, ephemeral=True)
            return

        image = payload.get("hunt_image")
        if not image:
            await reply_action_result(callback, result.text)
            return
        await _send_or_edit_hunt_frame(
            callback,
            image_bytes=image,
            caption=str(payload.get("caption") or ""),
            note=str(payload.get("move_note") or result.text),
            combat=bool(payload.get("hunt_combat")),
        )
    except Exception:
        logger.exception("Artifact hunt callback failed for %s action=%s", telegram_id, action)
        await safe_callback_answer(callback, "Ошибка охоты. Попробуй ещё раз или /fixme", show_alert=True)


async def _send_or_edit_stash_frame(
    callback: CallbackQuery,
    *,
    image_bytes: bytes,
    caption: str,
    note: str | None = None,
    combat: bool = False,
) -> None:
    media = BufferedInputFile(image_bytes, filename="stash_hunt.png")
    text = caption if not note else f"{caption}\n\n{note}"
    markup = stash_combat_keyboard() if combat else stash_hunt_keyboard()
    try:
        if callback.message and callback.message.photo:
            await callback.message.edit_media(
                media=InputMediaPhoto(media=media, caption=text),
                reply_markup=markup,
            )
        elif callback.message:
            await callback.message.answer_photo(photo=media, caption=text, reply_markup=markup)
            try:
                await callback.message.delete()
            except TelegramBadRequest:
                pass
        else:
            await callback.bot.send_photo(
                callback.from_user.id,
                photo=media,
                caption=text,
                reply_markup=markup,
            )
    except TelegramBadRequest:
        await callback.bot.send_photo(
            callback.from_user.id,
            photo=media,
            caption=text,
            reply_markup=markup,
        )
    finally:
        await safe_callback_answer(callback)


async def _send_or_edit_lab_frame(
    callback: CallbackQuery,
    *,
    image_bytes: bytes,
    caption: str,
    note: str | None = None,
    stage: str = "combat",
) -> None:
    media = BufferedInputFile(image_bytes, filename="lab_mission.png")
    text = caption if not note else f"{caption}\n\n{note}"
    if stage == "transition":
        markup = lab_transition_keyboard()
    elif stage == "ambush_choice":
        markup = lab_ambush_choice_keyboard()
    else:
        markup = lab_combat_keyboard()
    try:
        if callback.message and callback.message.photo:
            await callback.message.edit_media(
                media=InputMediaPhoto(media=media, caption=text),
                reply_markup=markup,
            )
        elif callback.message:
            await callback.message.answer_photo(photo=media, caption=text, reply_markup=markup)
            try:
                await callback.message.delete()
            except TelegramBadRequest:
                pass
        else:
            await callback.bot.send_photo(
                callback.from_user.id,
                photo=media,
                caption=text,
                reply_markup=markup,
            )
    except TelegramBadRequest:
        await callback.bot.send_photo(
            callback.from_user.id,
            photo=media,
            caption=text,
            reply_markup=markup,
        )
    finally:
        await safe_callback_answer(callback)


@router.callback_query(F.data == "stash:search")
async def stash_search_callback(callback: CallbackQuery) -> None:
    result = start_stash_hunt(get_storage(), callback.from_user.id, source="found")
    payload = result.payload or {}
    image = payload.get("stash_image")
    if image and payload.get("stash_active"):
        await _send_or_edit_stash_frame(
            callback,
            image_bytes=image,
            caption=str(payload.get("caption") or result.text),
            note=result.text if payload.get("stash_started") else None,
        )
        return
    await reply_action_result(callback, result.text)


@router.callback_query(F.data.startswith("sthunt:"))
async def stash_hunt_callback(callback: CallbackQuery) -> None:
    action = (callback.data or "").removeprefix("sthunt:").strip()
    storage = get_storage()
    telegram_id = callback.from_user.id

    player = storage.get_character(telegram_id, refresh_energy=False)
    dead = resolve_dead_player(storage, telegram_id, refresh_survival=False)
    if dead is not None:
        await _ensure_death_keyboard(callback, telegram_id)
        return

    try:
        if action == "leave":
            result = abandon_stash_hunt(storage, telegram_id)
            await reply_action_result(callback, result.text, ephemeral=True)
            return

        if action == "medkit":
            result = stash_medkit_action(storage, telegram_id)
            payload = result.payload or {}
            image = payload.get('stash_image')
            if image:
                await _send_or_edit_stash_frame(
                    callback,
                    image_bytes=image,
                    caption=str(payload.get('caption') or ''),
                    note=str(payload.get('move_note') or result.text),
                    combat=bool(payload.get('stash_combat')),
                )
                return
            await reply_action_result(callback, result.text, ephemeral=True)
            return

        if action == "refresh":
            session = get_stash_session(storage, telegram_id)
            player = storage.get_character(telegram_id, refresh_energy=False)
            if session is None or player is None:
                await callback.answer("Активного поиска хабара нет.", show_alert=True)
                return
            image = render_stash_for_player(storage, telegram_id, session, player)
            await _send_or_edit_stash_frame(
                callback,
                image_bytes=image,
                caption=stash_status_caption(session, player),
                combat=bool(session.combat),
            )
            return

        if action == "flee" or action.startswith("attack:"):
            sub = action.removeprefix("attack:") if action.startswith("attack:") else "flee"
            result = stash_combat_action(storage, telegram_id, sub)
            payload = result.payload or {}
            if payload.get("stash_dead"):
                await _handle_quest_mission_death_callback(callback, telegram_id, payload, fallback_text=result.text)
                return
            image = payload.get("stash_image")
            if not image:
                await reply_action_result(callback, result.text, ephemeral=True)
                return
            await _send_or_edit_stash_frame(
                callback,
                image_bytes=image,
                caption=str(payload.get("caption") or ""),
                note=str(payload.get("move_note") or result.text),
                combat=bool(payload.get("stash_combat")),
            )
            return

        if action not in {"up", "down", "left", "right"}:
            await callback.answer("Неизвестное действие.", show_alert=True)
            return
        result = move_stash_hunt(storage, telegram_id, action)

        payload = result.payload or {}

        if payload.get("stash_dead"):
            await _handle_quest_mission_death_callback(
                callback, telegram_id, payload, fallback_text=result.text
            )
            return

        if payload.get("stash_done") or payload.get("stash_active") is False:
            await reply_action_result(callback, result.text, ephemeral=True)
            return

        image = payload.get("stash_image")
        if not image:
            await reply_action_result(callback, result.text)
            return
        await _send_or_edit_stash_frame(
            callback,
            image_bytes=image,
            caption=str(payload.get("caption") or ""),
            note=str(payload.get("move_note") or result.text),
            combat=bool(payload.get("stash_combat")),
        )
    except Exception:
        logger.exception("Stash hunt callback failed for %s action=%s", telegram_id, action)
        await safe_callback_answer(callback, "Ошибка поиска хабара. Попробуй ещё раз или /fixme", show_alert=True)


@router.callback_query(F.data.startswith("locmap:"))
async def location_map_callback(callback: CallbackQuery) -> None:
    action = (callback.data or "").removeprefix("locmap:").strip()
    storage = get_storage()
    telegram_id = callback.from_user.id

    try:
        if action == "noop":
            await callback.answer("Зона ещё восстанавливается.", show_alert=True)
            return

        if action == "menu":
            player = storage.get_character(telegram_id, refresh_energy=False)
            if player is None or player.health <= 0:
                await safe_callback_answer(callback, "Сначала создай персонажа через /start.", show_alert=True)
                return
            await edit_menu_message(callback, "Главное меню открыто.", main_menu_keyboard())
            return

        if action == "resupply":
            player = storage.get_character(telegram_id, refresh_energy=False)
            if player is None:
                await safe_callback_answer(callback, "Сначала создай персонажа через /start.", show_alert=True)
                return
            result = resupply_equipment(storage, telegram_id, player.location)
            await reply_action_result(callback, result.text)
            return

        if action == "vendor":
            player = storage.get_character(telegram_id, refresh_energy=False)
            if player is None:
                await safe_callback_answer(callback, "Сначала создай персонажа через /start.", show_alert=True)
                return
            if player.health <= 0:
                await show_death_screen(callback, player)
                return
            if await reject_if_busy(callback, telegram_id):
                return
            block = _enemy_base_block(storage, player)
            if block:
                await safe_callback_answer(callback, block, show_alert=True)
                return
            await edit_menu_message(
                callback,
                _trader_text(telegram_id, "Торговая зона. Выбери специалиста:"),
                trader_keyboard(player.faction),
            )
            return

        if action == "quests":
            player = storage.get_character(telegram_id, refresh_energy=False)
            if player is None or not player_ready(player):
                await safe_callback_answer(callback, "Сначала создай персонажа и выбери группировку.", show_alert=True)
                return
            if await reject_if_busy(callback, telegram_id, skip="travel"):
                return
            auto = try_auto_turn_in_contract(storage, telegram_id)
            player = storage.get_character(telegram_id, refresh_energy=False) or player
            text, keyboard = _quests_menu_payload(storage, player)
            if auto:
                text = f"{auto}\n\n{text}"
            await edit_menu_message(callback, text, keyboard)
            return

        if action == "bazaar":
            player = storage.get_character(telegram_id, refresh_energy=False)
            if player is None:
                await safe_callback_answer(callback, "Сначала создай персонажа через /start.", show_alert=True)
                return
            if player.health <= 0:
                await show_death_screen(callback, player)
                return
            if await reject_if_busy(callback, telegram_id):
                return
            text = build_economy_overview(storage, telegram_id)
            await edit_menu_message(callback, text, economy_keyboard())
            return

        if action == "blockpost":
            from app.location_zones import fight_blockpost, location_requires_blockpost
            from app.special_events import (
                special_event_button_label,
                special_event_is_joinable,
            )

            player = storage.get_character(telegram_id, refresh_energy=False)
            if player is None:
                await safe_callback_answer(callback, "Сначала создай персонажа через /start.", show_alert=True)
                return
            if player.health <= 0:
                await show_death_screen(callback, player)
                return
            result = fight_blockpost(storage, telegram_id, player.location)
            player = storage.get_character(telegram_id, refresh_energy=False) or player
            if not result.ok and player.health <= 0:
                await show_death_screen(callback, player)
                return
            if not location_requires_blockpost(storage, player) and result.ok:
                # Прорыв удался — открываем карту локации.
                from app.location_walk import (
                    get_walk_position,
                    render_walk_frame,
                    zone_at,
                )
                from app.keyboards import location_walk_keyboard

                x, y = get_walk_position(storage, telegram_id)
                current_zone = zone_at(player.location, x, y, player.faction)
                try:
                    image_bytes = render_walk_frame(storage, player)
                except Exception:
                    image_bytes = None
                zones = location_zones_for(player.location)
                zones_status = [
                    (
                        zone,
                        artifact_hunt_cd_remaining_text(storage, telegram_id, player.location)
                        if str(zone.get("kind") or "") == "anomaly"
                        else zone_cooldown_remaining_text(storage, telegram_id, player.location, zone["id"]),
                    )
                    for zone in zones
                ]
                is_home = player.location == faction_home_base(player.faction)
                caption = (
                    f"📍 Локация: {player.location}\n"
                    f"Координаты: {x + 1},{y + 1} · Зона: {current_zone.get('label') if current_zone else '—'}\n\n"
                    f"{result.text}"
                )
                markup = location_walk_keyboard(
                    {"x": x, "y": y, "zone": current_zone},
                    player.location,
                    zones_status,
                    is_home=is_home,
                    show_secret_trader=player.location == SECRET_TRADER_LOCATION,
                    resupply_cooldown=resupply_cooldown_text(storage, telegram_id) if is_home else None,
                    special_label=(
                        special_event_button_label(storage)
                        if special_event_is_joinable(storage, telegram_id)
                        else None
                    ),
                    work_available=_work_available_on_location(storage, player, player.location),
                )
                if image_bytes:
                    from io import BytesIO
                    from aiogram.types import BufferedInputFile

                    buf = BytesIO(image_bytes)
                    image = BufferedInputFile(buf.getvalue(), filename="walk.png")
                    await _send_or_edit_walk_frame(callback, image_bytes=image_bytes, caption=caption, markup=markup)
                    return
                await edit_menu_message(callback, caption, markup)
                return
            await reply_action_result(callback, result.text)
            return

        if action == "secrettrader":
            player = storage.get_character(telegram_id, refresh_energy=False)
            if player is None:
                await safe_callback_answer(callback, "Сначала создай персонажа через /start.", show_alert=True)
                return
            if player.health <= 0:
                await show_death_screen(callback, player)
                return
            if await reject_if_busy(callback, telegram_id):
                return
            await edit_menu_message(
                callback,
                secret_trader_menu_text(storage, telegram_id),
                secret_trader_sell_keyboard(player.inventory),
            )
            return

        if action == "anomaly":
            result = start_artifact_hunt(storage, telegram_id)
            payload = result.payload or {}
            image = payload.get("hunt_image")
            if image and payload.get("hunt_active"):
                await _send_or_edit_hunt_frame(
                    callback,
                    image_bytes=image,
                    caption=str(payload.get("caption") or result.text),
                    note=result.text if payload.get("hunt_started") else None,
                )
                return
            await reply_action_result(callback, result.text)
            return

        if action == "forester":
            from app.game_logic import ITEM_LABELS, SHOP_ITEMS

            player = storage.get_character(telegram_id, refresh_energy=False)
            if player is None:
                await safe_callback_answer(callback, "Сначала создай персонажа.", show_alert=True)
                return
            trophy_keys = [
                k for k in SHOP_ITEMS
                if k.startswith("mutant_") and int(SHOP_ITEMS[k].get("sell_price", 0)) > 0
            ]
            sold: list[str] = []
            total = 0
            for key in trophy_keys:
                count = int(player.inventory.get(key, 0))
                if count <= 0:
                    continue
                price = int(SHOP_ITEMS[key]["sell_price"]) * 3
                storage.remove_item(telegram_id, key, count)
                storage.change_money(telegram_id, price * count)
                total += price * count
                sold.append(f"{ITEM_LABELS.get(key, key)} x{count} — {price * count} RU")
            if not sold:
                await reply_action_result(callback, "🪵 Лесник: «Трофеев мутантов нет. Принеси клыки и шкуры — заплачу втрое.»")
                return
            await reply_action_result(
                callback,
                "🪵 Лесник забрал трофеи:\n" + "\n".join(sold) + f"\nИтого: {total} RU.",
            )
            return

        if action == "lair":
            from app.lair_hunt import start_lair_hunt

            result = start_lair_hunt(storage, telegram_id)
            payload = result.payload or {}
            image = payload.get("lair_image")
            if image and payload.get("lair_active"):
                await _send_or_edit_lair_frame(
                    callback,
                    image_bytes=image,
                    caption=str(payload.get("caption") or result.text),
                    note=result.text if payload.get("lair_started") else None,
                )
                return
            await reply_action_result(callback, result.text)
            return

        if action.startswith("search:"):
            zone_id = action.removeprefix("search:").strip()
            player = storage.get_character(telegram_id, refresh_energy=False)
            if player is None:
                await reply_action_result(callback, "Сначала создай персонажа.")
                return
            result = start_search_zone(storage, telegram_id, player.location, zone_id)
            payload = result.payload or {}
            image = payload.get("stash_image")
            if image and payload.get("stash_active"):
                await _send_or_edit_stash_frame(
                    callback,
                    image_bytes=image,
                    caption=str(payload.get("caption") or result.text),
                    note=result.text if payload.get("stash_started") else None,
                )
                return
            await reply_action_result(callback, result.text)
            return

        if action.startswith("lab:"):
            zone_id = action.removeprefix("lab:").strip()
            lab_id = zone_id.removeprefix("lab_") or "limit1"
            result = start_lab(storage, telegram_id, lab_id=lab_id)
            payload = result.payload or {}
            image = payload.get("lab_image")
            if image and payload.get("lab_active"):
                await _send_or_edit_lab_frame(
                    callback,
                    image_bytes=image,
                    caption=str(payload.get("caption") or result.text),
                    note=result.text if payload.get("lab_started") else None,
                    stage=str(payload.get("lab_stage") or "combat"),
                )
                return
            await reply_action_result(callback, result.text)
            return

        await callback.answer("Неизвестное действие.", show_alert=True)
    except Exception as exc:
        logger.exception("Location map callback failed for %s action=%s", telegram_id, action)
        detail = f"[{type(exc).__name__}: {exc}]" if is_admin_user(telegram_id) else ""
        await safe_callback_answer(
            callback,
            (f"Ошибка карты локации. Попробуй ещё раз или /fixme {detail}")[:CALLBACK_ALERT_MAX_LEN],
            show_alert=True,
        )


async def _send_or_edit_walk_frame(
    callback: CallbackQuery,
    *,
    image_bytes: bytes,
    caption: str,
    note: str | None = None,
    markup: InlineKeyboardMarkup | None = None,
) -> None:
    media = BufferedInputFile(image_bytes, filename="location_walk.png")
    text = caption if not note else f"{caption}\n\n{note}"
    try:
        if callback.message and callback.message.photo:
            await callback.message.edit_media(
                media=InputMediaPhoto(media=media, caption=text),
                reply_markup=markup,
            )
        elif callback.message:
            await callback.message.answer_photo(photo=media, caption=text, reply_markup=markup)
            try:
                await callback.message.delete()
            except TelegramBadRequest:
                pass
        else:
            await callback.bot.send_photo(
                callback.from_user.id,
                photo=media,
                caption=text,
                reply_markup=markup,
            )
    except TelegramBadRequest:
        await callback.bot.send_photo(
            callback.from_user.id,
            photo=media,
            caption=text,
            reply_markup=markup,
        )
    finally:
        await safe_callback_answer(callback)


@router.callback_query(F.data.startswith("locwalk:"))
async def location_walk_callback(callback: CallbackQuery) -> None:
    """Осмотр локации: шаг по сетке (бесплатно) + пересбор кадра и клавиатуры."""
    action = (callback.data or "").removeprefix("locwalk:").strip()
    storage = get_storage()
    telegram_id = callback.from_user.id

    player = storage.get_character(telegram_id, refresh_energy=False)
    dead = resolve_dead_player(storage, telegram_id, refresh_survival=False)
    if dead is not None:
        await _ensure_death_keyboard(callback, telegram_id)
        return

    try:
        if player is None:
            await safe_callback_answer(callback, "Сначала создай персонажа через /start.", show_alert=True)
            return
        if is_traveling(player):
            await safe_callback_answer(callback, "Ты в пути, осмотр локации недоступен.", show_alert=True)
            return
        if action not in {"up", "down", "left", "right"}:
            await callback.answer("Неизвестное действие.", show_alert=True)
            return

        location = str(player.location)
        is_home = location == faction_home_base(player.faction)
        zones_status = [
            (
                zone,
                artifact_hunt_cd_remaining_text(storage, telegram_id, location)
                if str(zone.get("kind") or "") == "anomaly"
                else zone_cooldown_remaining_text(storage, telegram_id, location, zone["id"]),
            )
            for zone in location_zones_for(location)
        ]

        lines = [f"📍 Локация: {location}"]
        if is_home:
            lines.append("Здесь расположена база твоей группировки — торговец и 🎒 пополнение снаряжения.")
        else:
            for owner, base in FACTION_HOME_BASE.items():
                if location == base and owner != player.faction:
                    lines.append(f"⛔ Это база группировки «{owner}» — чужим вход запрещён, пополнение недоступно.")
        if location == SECRET_TRADER_LOCATION:
            lines.append("Здесь орудует Бунс — тайный торговец, скупает информацию")
        if zones_status:
            lines.append("")
            lines.extend(build_location_zones_caption(storage, telegram_id, location, zones_status))
        else:
            lines.append("Здесь пока нет исследованных зон.")
        caption = "\n".join(lines)

        x, y = move_walk_position(storage, telegram_id, action)
        current_zone = zone_at(location, x, y, player.faction)
        walk_caption = caption + f"\n\n🗺 Ты на клетке X {x + 1} · Y {y + 1}"
        if current_zone is not None:
            walk_caption += f"\n📍 Ты в зоне: {current_zone.get('label') or current_zone.get('id')}"
            if current_zone.get("kind") == "anomaly":
                try:
                    from app.game_logic import register_anomaly_visit

                    stacks = register_anomaly_visit(storage, telegram_id, f"a:{x}:{y}")
                    walk_caption += f"\n☢ Аномалия исследована: +5% к поиску артефактов ×{stacks} (10 мин)."
                except Exception:
                    logger.exception("Anomaly buff registration failed for %s", telegram_id)

        from app.special_events import (
            special_event_button_label,
            special_event_is_joinable,
        )

        image = render_walk_frame(storage, player)
        markup = location_walk_keyboard(
            {"x": x, "y": y, "zone": current_zone},
            location,
            zones_status,
            is_home=is_home,
            show_secret_trader=location == SECRET_TRADER_LOCATION,
            resupply_cooldown=resupply_cooldown_text(storage, telegram_id) if is_home else None,
            special_label=(
                special_event_button_label(storage)
                if special_event_is_joinable(storage, telegram_id)
                else None
            ),
            work_available=_work_available_on_location(storage, player, location),
        )
        await _send_or_edit_walk_frame(
            callback,
            image_bytes=image,
            caption=walk_caption,
            markup=markup,
        )
    except Exception as exc:
        logger.exception("Location walk callback failed for %s action=%s", telegram_id, action)
        detail = f"[{type(exc).__name__}: {exc}]" if is_admin_user(telegram_id) else ""
        await safe_callback_answer(
            callback,
            (f"Ошибка осмотра локации. Попробуй ещё раз или /fixme {detail}")[:CALLBACK_ALERT_MAX_LEN],
            show_alert=True,
        )


@router.callback_query(F.data.startswith("selltrade:"))
async def secret_trader_sell_callback(callback: CallbackQuery) -> None:
    """Продажа информации секретному торговцу (Припять)."""
    action = (callback.data or "").removeprefix("selltrade:").strip()
    storage = get_storage()
    telegram_id = callback.from_user.id

    try:
        if action == "all":
            result = sell_all_intel(storage, telegram_id)
        else:
            result = sell_intel_item(storage, telegram_id, action)
        await reply_action_result(callback, result.text)
    except Exception:
        logger.exception("Secret trader sell callback failed for %s action=%s", telegram_id, action)
        await safe_callback_answer(callback, "Ошибка продажи. Попробуй ещё раз или /fixme", show_alert=True)


@router.callback_query(F.data.startswith("labact:"))
async def lab_action_callback(callback: CallbackQuery) -> None:
    """Управление вылазкой в лаборатории «Предел-1»."""
    action = (callback.data or "").removeprefix("labact:").strip()
    storage = get_storage()
    telegram_id = callback.from_user.id

    try:
        if action == "leave":
            result = lab_abandon(storage, telegram_id)
            await reply_action_result(callback, result.text)
            return

        if action == "refresh":
            session = get_lab_session(storage, telegram_id)
            if session is None:
                await safe_callback_answer(callback, "Активной вылазки в «Предел-1» нет.", show_alert=True)
                return
            player = storage.get_character(telegram_id, refresh_energy=False)
            image = render_lab_for_player(storage, telegram_id, session, player)
            await _send_or_edit_lab_frame(
                callback,
                image_bytes=image,
                caption=lab_status_caption(session, player),
                stage=session.stage,
            )
            return

        if action == "medkit":
            result = lab_medkit(storage, telegram_id)
        elif action == "interact":
            result = lab_interact(storage, telegram_id)
        elif action == "enter":
            result = lab_enter_level(storage, telegram_id)
        elif action == "giveup":
            result = lab_ambush_choice(storage, telegram_id, give_up=True)
        elif action == "fight":
            result = lab_ambush_choice(storage, telegram_id, give_up=False)
        elif action.startswith("shoot:"):
            direction = action.removeprefix("shoot:").strip()
            result = lab_shoot(storage, telegram_id, direction)
        elif action in ("up", "down", "left", "right"):
            result = lab_move(storage, telegram_id, action)
        else:
            await callback.answer("Неизвестное действие.", show_alert=True)
            return

        payload = result.payload or {}
        image = payload.get("lab_image")
        if image and payload.get("lab_active"):
            await _send_or_edit_lab_frame(
                callback,
                image_bytes=image,
                caption=str(payload.get("caption") or result.text),
                note=str(payload.get("lab_note") or "") or None,
                stage=str(payload.get("lab_stage") or "combat"),
            )
            return
        await reply_action_result(callback, result.text)
    except Exception:
        logger.exception("Lab action callback failed for %s action=%s", telegram_id, action)
        await safe_callback_answer(callback, "Ошибка лаборатории. Попробуй ещё раз или /fixme", show_alert=True)


@router.message(Command("pay"), F.chat.type == "private")
async def pay_command(message: Message, bot: Bot, command: CommandObject) -> None:
    sender_id = message.from_user.id
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_busy(message, sender_id):
        return
    target_token, amount = parse_target_and_int(command.args)
    if target_token is None or amount is None:
        await message.answer("Использование: /pay [telegram_id|прозвище] [сумма]")
        return
    storage = get_storage()
    target_telegram_id = resolve_player_id(storage, target_token)
    if target_telegram_id is None:
        await message.answer(f"Игрок «{h(target_token)}» не найден.")
        return
    result = transfer_money_with_fee(storage, sender_id, target_telegram_id, amount)
    await message.answer(action_result_text(sender_id, result.text))
    await apply_action_notifies(bot, result)


def _resolve_trade_item_key(token: str) -> str | None:
    raw = (token or "").strip().lower()
    if not raw:
        return None
    if raw in ITEM_LABELS:
        return raw
    for key, label in ITEM_LABELS.items():
        if str(label).strip().lower() == raw:
            return key
    return None


def _trade_help_text() -> str:
    return (
        "🤝 Обмен 1-в-1\n\n"
        "Нужно стоять на одной локации с другим сталкером.\n"
        "• /обмен [id|ник] [сумма] — отдать RU\n"
        "• /обмен [id|ник] [предмет] [кол-во] — отдать предмет "
        "(ключ вроде medkit или название «Аптечка»)\n"
        "• /обмен отмена — снять своё предложение\n\n"
        "Получатель принимает кнопками в личке бота. "
        "Оружие/броню через обмен не передаём — только барахолка."
    )


async def _deliver_trade_offer(bot: Bot, sender_id: int, result: Any) -> str:
    reply = action_result_text(sender_id, result.text)
    if not result.ok:
        return reply
    payload = getattr(result, "payload", None) or {}
    offer = payload.get("offer") if isinstance(payload, dict) else None
    if not isinstance(offer, dict):
        await apply_action_notifies(bot, result)
        return reply
    to_id = int(offer.get("to_id") or 0)
    from_id = int(offer.get("from_id") or sender_id)
    notify_text = ""
    for uid, text in action_notify_pairs(result):
        if int(uid) == to_id:
            notify_text = text
            break
    if to_id <= 0 or not notify_text:
        return reply
    try:
        await bot.send_message(
            to_id,
            action_result_text(to_id, notify_text),
            reply_markup=trade_offer_keyboard(from_id),
        )
    except Exception:
        logger.exception("Failed to deliver trade offer to %s", to_id)
        reply = (
            f"{reply}\n\nПредложение сохранено, но сообщение не доставлено "
            "(получатель должен написать боту /start)."
        )
    return reply


@router.message(F.text == "🤝 Обмен")
async def show_trade_help(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    await message.answer(_trade_help_text(), reply_markup=_pda_keyboard_for(player))


@router.message(Command("обмен"), F.chat.type == "private")
@router.message(Command("obmen"), F.chat.type == "private")
@router.message(Command("trade"), F.chat.type == "private")
async def trade_command(message: Message, bot: Bot, command: CommandObject) -> None:
    from app.player_trade import (
        cancel_trade_offer,
        create_trade_offer,
    )

    sender_id = message.from_user.id
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    if await reject_if_busy(message, sender_id):
        return

    args = (command.args or "").strip()
    if not args:
        await message.answer(_trade_help_text())
        return
    parts = args.split()
    if len(parts) == 1 and parts[0].lower() in {"отмена", "cancel", "stop"}:
        result = cancel_trade_offer(get_storage(), sender_id)
        await message.answer(action_result_text(sender_id, result.text))
        await apply_action_notifies(bot, result)
        return

    storage = get_storage()
    if len(parts) == 2 and parts[1].isdigit():
        target_token, amount_s = parts[0], parts[1]
        target_id = resolve_player_id(storage, target_token)
        if target_id is None:
            await message.answer(f"Игрок «{h(target_token)}» не найден.")
            return
        result = create_trade_offer(
            storage, sender_id, target_id, kind="money", amount=int(amount_s)
        )
        await message.answer(await _deliver_trade_offer(bot, sender_id, result))
        return

    if len(parts) >= 3 and parts[-1].isdigit():
        amount = int(parts[-1])
        item_token = " ".join(parts[1:-1]).strip()
        target_token = parts[0]
        item_key = _resolve_trade_item_key(item_token)
        if item_key is None:
            await message.answer(
                f"Предмет «{h(item_token)}» не найден. "
                "Укажи ключ (medkit) или точное название из инвентаря."
            )
            return
        target_id = resolve_player_id(storage, target_token)
        if target_id is None:
            await message.answer(f"Игрок «{h(target_token)}» не найден.")
            return
        result = create_trade_offer(
            storage,
            sender_id,
            target_id,
            kind="item",
            item_key=item_key,
            amount=amount,
        )
        await message.answer(await _deliver_trade_offer(bot, sender_id, result))
        return

    await message.answer(_trade_help_text())


@router.callback_query(F.data.startswith("trade:accept:"))
async def trade_accept_callback(callback: CallbackQuery, bot: Bot) -> None:
    from app.player_trade import accept_trade_offer

    try:
        from_id = int((callback.data or "").rsplit(":", 1)[1])
    except ValueError:
        await reply_action_result(callback, "Некорректное предложение.")
        return
    result = accept_trade_offer(get_storage(), from_id, callback.from_user.id)
    await finish_callback_action(callback, result, bot)
    if callback.message is not None:
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except TelegramBadRequest:
            pass


@router.callback_query(F.data.startswith("trade:decline:"))
async def trade_decline_callback(callback: CallbackQuery, bot: Bot) -> None:
    from app.player_trade import decline_trade_offer

    try:
        from_id = int((callback.data or "").rsplit(":", 1)[1])
    except ValueError:
        await reply_action_result(callback, "Некорректное предложение.")
        return
    result = decline_trade_offer(get_storage(), from_id, callback.from_user.id)
    await finish_callback_action(callback, result, bot)
    if callback.message is not None:
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except TelegramBadRequest:
            pass


@router.callback_query(F.data.startswith("trade:cancel:"))
async def trade_cancel_callback(callback: CallbackQuery, bot: Bot) -> None:
    from app.player_trade import cancel_trade_offer, get_trade_offer

    try:
        from_id = int((callback.data or "").rsplit(":", 1)[1])
    except ValueError:
        await reply_action_result(callback, "Некорректное предложение.")
        return
    if callback.from_user.id != from_id:
        offer = get_trade_offer(get_storage(), from_id)
        if offer is None:
            await reply_action_result(callback, "Предложение уже недействительно.")
            return
        await reply_action_result(callback, "Отменить может только инициатор обмена.")
        return
    result = cancel_trade_offer(get_storage(), from_id)
    await finish_callback_action(callback, result, bot)
    if callback.message is not None:
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except TelegramBadRequest:
            pass


async def _send_duel_challenge(bot: Bot, sender_id: int, target_telegram_id: int) -> str:
    result, target_text = create_duel_challenge(get_storage(), sender_id, target_telegram_id)
    reply = action_result_text(sender_id, result.text)
    if result.ok and target_text:
        try:
            await bot.send_message(
                target_telegram_id,
                target_text,
                reply_markup=duel_challenge_keyboard(sender_id),
            )
        except Exception:
            logger.exception("Failed to deliver duel challenge to %s", target_telegram_id)
            reply = (
                f"{reply}\n\nВызов сохранён, но не удалось доставить сообщение сопернику "
                "(он должен написать боту /start)."
            )
    return reply


@router.message(Command("дуэль"), F.chat.type == "private")
@router.message(Command("duel"), F.chat.type == "private")
async def duel_command(message: Message, bot: Bot, command: CommandObject) -> None:
    sender_id = message.from_user.id
    target_token = (command.args or "").strip()
    if not target_token:
        await message.answer(
            "Использование: /дуэль [telegram_id|прозвище]\n"
            "ID смотри в КПК → «👥 Игроки»."
        )
        return
    storage = get_storage()
    target_telegram_id = resolve_player_id(storage, target_token)
    if target_telegram_id is None:
        await message.answer(f"Игрок «{h(target_token)}» не найден.")
        return
    await message.answer(await _send_duel_challenge(bot, sender_id, target_telegram_id))


@router.callback_query(F.data.startswith("duel:challenge:"))
async def duel_challenge_callback(callback: CallbackQuery, bot: Bot) -> None:
    assert callback.data and callback.from_user
    try:
        target_telegram_id = int(callback.data.rsplit(":", 1)[1])
    except ValueError:
        await reply_action_result(callback, "Некорректный вызов.")
        return
    text = await _send_duel_challenge(bot, callback.from_user.id, target_telegram_id)
    await reply_action_result(callback, text)


@router.callback_query(F.data.startswith("duel:accept:"))
async def duel_accept_callback(callback: CallbackQuery, bot: Bot) -> None:
    assert callback.data and callback.from_user
    try:
        challenger_id = int(callback.data.rsplit(":", 1)[1])
    except ValueError:
        await reply_action_result(callback, "Некорректный вызов.")
        return
    target_id = callback.from_user.id
    storage = get_storage()
    result, challenger_text = accept_duel(storage, target_id, challenger_id)
    if not result.ok:
        await reply_action_result(callback, result.text)
        return
    session = get_duel_session_by_player(storage, target_id)
    if session is None:
        await reply_action_result(callback, result.text)
        return
    await safe_callback_answer(callback, "Дуэль началась!")
    if callback.message:
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except TelegramBadRequest:
            pass
    await _broadcast_duel_session(
        bot,
        storage,
        session,
        notes={target_id: result.text, challenger_id: challenger_text or result.text},
    )


@router.callback_query(F.data.startswith("dgrid:"))
async def duel_grid_callback(callback: CallbackQuery, bot: Bot) -> None:
    assert callback.data and callback.from_user
    storage = get_storage()
    telegram_id = callback.from_user.id
    action = (callback.data or "").removeprefix("dgrid:").strip()

    try:
        if await _reject_tactical_callback_if_dead(callback):
            return

        if action == "refresh":
            session = get_duel_session_by_player(storage, telegram_id)
            if session is None:
                await callback.answer("Активной дуэли нет.", show_alert=True)
                return
            await _broadcast_duel_session(bot, storage, session)
            await safe_callback_answer(callback)
            return

        if action == "forfeit":
            result = duel_forfeit(storage, telegram_id)
            await _handle_duel_action(bot, callback, result)
            return

        if action == "medkit":
            result = duel_use_medkit(storage, telegram_id)
            await _handle_duel_action(bot, callback, result)
            return

        if action.startswith("move:"):
            direction = action.removeprefix("move:")
            result = duel_move(storage, telegram_id, direction)
            await _handle_duel_action(bot, callback, result)
            return

        if action.startswith("shoot:"):
            direction = action.removeprefix("shoot:")
            result = duel_shoot(storage, telegram_id, direction)
            await _handle_duel_action(bot, callback, result)
            return

        await callback.answer("Неизвестное действие.", show_alert=True)
    except Exception:
        logger.exception("Duel grid callback failed for %s action=%s", telegram_id, action)
        await safe_callback_answer(callback, "Ошибка дуэли. Попробуй ещё раз или /fixme", show_alert=True)


@router.callback_query(F.data.startswith("cwar:"))
async def cwar_grid_callback(callback: CallbackQuery, bot: Bot) -> None:
    assert callback.data and callback.from_user
    storage = get_storage()
    telegram_id = callback.from_user.id
    action = (callback.data or "").removeprefix("cwar:").strip()

    try:
        if await _reject_tactical_callback_if_dead(callback):
            return

        if action == "refresh":
            session = get_cwar_session_by_player(storage, telegram_id)
            if session is None:
                await callback.answer("Нет активного штурма.", show_alert=True)
                return
            await _broadcast_cwar_session(bot, storage, session)
            await safe_callback_answer(callback)
            return

        if action == "forfeit":
            result = cwar_forfeit(storage, telegram_id)
            await _handle_cwar_action(bot, callback, result)
            return

        if action == "medkit":
            result = cwar_use_medkit(storage, telegram_id)
            await _handle_cwar_action(bot, callback, result)
            return

        if action.startswith("move:"):
            result = cwar_move(storage, telegram_id, action.removeprefix("move:"))
            await _handle_cwar_action(bot, callback, result)
            return

        if action.startswith("shoot:"):
            result = cwar_shoot(storage, telegram_id, action.removeprefix("shoot:"))
            await _handle_cwar_action(bot, callback, result)
            return

        await callback.answer("Неизвестное действие.", show_alert=True)
    except Exception:
        logger.exception("Clan war grid callback failed for %s action=%s", telegram_id, action)
        await safe_callback_answer(callback, "Ошибка штурма. Попробуй ещё раз или /fixme", show_alert=True)


@router.callback_query(F.data.startswith("rgrid:"))
async def rgrid_grid_callback(callback: CallbackQuery, bot: Bot) -> None:
    assert callback.data and callback.from_user
    storage = get_storage()
    telegram_id = callback.from_user.id
    action = (callback.data or "").removeprefix("rgrid:").strip()

    try:
        if await _reject_tactical_callback_if_dead(callback):
            return

        if action == "refresh":
            session = get_raid_grid_session_by_player(storage, telegram_id)
            if session is None:
                await callback.answer("Нет активного рейда.", show_alert=True)
                return
            await _broadcast_rgrid_session(bot, storage, session, callback=callback)
            await safe_callback_answer(callback)
            return

        if action == "forfeit":
            result = rgrid_forfeit(storage, telegram_id)
            await _handle_rgrid_action(bot, callback, result)
            return

        if action == "medkit":
            result = rgrid_use_medkit(storage, telegram_id)
            await _handle_rgrid_action(bot, callback, result)
            return

        if action.startswith("revive:"):
            try:
                target_id = int(action.removeprefix("revive:"))
            except ValueError:
                await callback.answer("Некорректный союзник.", show_alert=True)
                return
            result = rgrid_revive_ally(storage, telegram_id, target_id)
            await _handle_rgrid_action(bot, callback, result)
            return

        if action.startswith("move:"):
            result = rgrid_move(storage, telegram_id, action.removeprefix("move:"))
            await _handle_rgrid_action(bot, callback, result)
            return

        if action.startswith("shoot:"):
            result = rgrid_shoot(storage, telegram_id, action.removeprefix("shoot:"))
            await _handle_rgrid_action(bot, callback, result)
            return

        await callback.answer("Неизвестное действие.", show_alert=True)
    except Exception:
        logger.exception("Raid grid callback failed for %s action=%s", telegram_id, action)
        await safe_callback_answer(callback, "Ошибка рейда. Попробуй ещё раз или /fixme", show_alert=True)


@router.callback_query(F.data.startswith("agrid:"))
async def arena_grid_callback(callback: CallbackQuery, bot: Bot) -> None:
    assert callback.data and callback.from_user
    storage = get_storage()
    telegram_id = callback.from_user.id
    action = (callback.data or "").removeprefix("agrid:").strip()

    try:
        if await _reject_tactical_callback_if_dead(callback):
            return

        if action == "refresh":
            session = get_arena_session(storage, telegram_id)
            if session is None:
                await callback.answer("Нет активной арены.", show_alert=True)
                return
            await _broadcast_arena_session(bot, storage, session, callback=callback)
            await safe_callback_answer(callback)
            return

        if action == "forfeit":
            result = arena_forfeit(storage, telegram_id)
            await _handle_arena_action(bot, callback, result)
            return

        if action == "medkit":
            result = arena_use_medkit(storage, telegram_id)
            await _handle_arena_action(bot, callback, result)
            return

        if action.startswith("move:"):
            result = arena_move(storage, telegram_id, action.removeprefix("move:"))
            await _handle_arena_action(bot, callback, result)
            return

        if action.startswith("shoot:"):
            result = arena_shoot(storage, telegram_id, action.removeprefix("shoot:"))
            await _handle_arena_action(bot, callback, result)
            return

        await callback.answer("Неизвестное действие.", show_alert=True)
    except Exception:
        logger.exception("Arena grid callback failed for %s action=%s", telegram_id, action)
        await safe_callback_answer(callback, "Ошибка арены. Попробуй ещё раз или /fixme", show_alert=True)


@router.callback_query(F.data.startswith("ncap:"))
async def ncap_grid_callback(callback: CallbackQuery, bot: Bot) -> None:
    assert callback.data and callback.from_user
    storage = get_storage()
    telegram_id = callback.from_user.id
    action = (callback.data or "").removeprefix("ncap:").strip()

    try:
        if await _reject_tactical_callback_if_dead(callback):
            return

        if action in {"menu", "refresh"}:
            session = get_ncap_session(storage, telegram_id)
            if session is not None:
                await _broadcast_ncap_session(bot, storage, session)
                await safe_callback_answer(callback)
                return
            await _show_ncap_lobby_menu(callback, telegram_id)
            await safe_callback_answer(callback)
            return

        if action == "leave":
            result = leave_ncap_lobby(storage, telegram_id)
            await apply_action_notifies(bot, result)
            await reply_action_result(callback, result.text)
            if result.ok:
                await edit_menu_message(
                    callback,
                    ncap_lobby_menu_text(storage, telegram_id),
                    ncap_lobby_keyboard(in_lobby=False, is_host=False),
                )
            return

        if action.startswith("join:"):
            lobby_id = action.removeprefix("join:")
            result = join_ncap_lobby(storage, telegram_id, lobby_id)
            if not result.ok:
                await reply_action_result(callback, result.text)
                return
            await apply_action_notifies(bot, result)
            await _show_ncap_lobby_menu(callback, telegram_id)
            await safe_callback_answer(callback, "Ты в группе")
            return

        if action.startswith("start:"):
            lobby_id = action.removeprefix("start:")
            lobby = get_ncap_lobby_by_player(storage, telegram_id)
            if lobby is None or lobby.lobby_id != lobby_id:
                await callback.answer("Группа не найдена.", show_alert=True)
                return
            result, session = start_ncap_from_lobby(storage, telegram_id)
            if not result.ok:
                await reply_action_result(callback, result.text)
                return
            if session is not None:
                await _broadcast_ncap_session(bot, storage, session, note=result.text)
            notify_ids = [int(x) for x in (result.payload or {}).get("notify_all") or []]
            for pid in notify_ids:
                if pid != telegram_id:
                    await bot.send_message(pid, action_result_text(pid, result.text))
            await safe_callback_answer(callback, "Захват начался!")
            return

        if action == "forfeit":
            result = ncap_forfeit(storage, telegram_id)
            await _handle_ncap_action(bot, callback, result)
            return

        if action == "medkit":
            result = ncap_use_medkit(storage, telegram_id)
            await _handle_ncap_action(bot, callback, result)
            return

        if action.startswith("move:"):
            result = ncap_move(storage, telegram_id, action.removeprefix("move:"))
            await _handle_ncap_action(bot, callback, result)
            return

        if action.startswith("shoot:"):
            result = ncap_shoot(storage, telegram_id, action.removeprefix("shoot:"))
            await _handle_ncap_action(bot, callback, result)
            return

        await callback.answer("Неизвестное действие.", show_alert=True)
    except Exception:
        logger.exception("Neutral capture callback failed for %s action=%s", telegram_id, action)
        await safe_callback_answer(callback, "Ошибка захвата. Попробуй ещё раз или /fixme", show_alert=True)


@router.callback_query(F.data.startswith("duel:decline:"))
async def duel_decline_callback(callback: CallbackQuery, bot: Bot) -> None:
    assert callback.data and callback.from_user
    try:
        challenger_id = int(callback.data.rsplit(":", 1)[1])
    except ValueError:
        await reply_action_result(callback, "Некорректный вызов.")
        return
    target_id = callback.from_user.id
    result, challenger_text = decline_duel(get_storage(), target_id, challenger_id)
    if result.ok:
        await safe_callback_answer(callback, "Дуэль отклонена")
        if callback.message:
            await callback.message.answer(action_result_text(target_id, result.text))
            try:
                await callback.message.edit_reply_markup(reply_markup=None)
            except TelegramBadRequest:
                pass
        if challenger_text:
            try:
                await bot.send_message(challenger_id, action_result_text(challenger_id, challenger_text))
            except Exception:
                logger.exception("Failed to notify duel decline to %s", challenger_id)
    else:
        await reply_action_result(callback, result.text)


@router.message(F.text == "🏕 Вылазка")
async def show_sortie(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    await message.answer(
        "🏕 Вылазка\n"
        "Война, переходы по Зоне, арена, рейды и кооп.",
        reply_markup=sortie_keyboard(),
    )


@router.message(F.text == "⚔️ Арена")
async def show_arena(message: Message, bot: Bot) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    if await reject_if_busy(message, player.telegram_id, skip="arena"):
        return
    storage = get_storage()
    session = get_arena_session(storage, player.telegram_id)
    if session is not None:
        await _broadcast_arena_session(bot, storage, session)
        return
    result = start_arena(storage, player.telegram_id)
    if not result.ok:
        await message.answer(result.text)
        return
    session = get_arena_session(storage, player.telegram_id)
    if session is None:
        await message.answer(result.text)
        return
    await _broadcast_arena_session(bot, storage, session, note=result.text)


@router.message(F.text == "👥 Совместная вылазка")
async def show_coop_menu(message: Message, bot: Bot) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    if await reject_if_busy(message, player.telegram_id, skip="coop"):
        return
    storage = get_storage()
    session = get_coop_session_by_player(storage, player.telegram_id)
    if session is not None:
        frame = render_coop_frame(storage, session, player.telegram_id)
        is_active = session.active_player() == player.telegram_id
        medkit = not session.medkits_used.get(str(player.telegram_id), False) and _player_has_medkit(player)
        evac = can_evacuate(session, player.telegram_id)
        markup = coop_mission_keyboard(
            is_active_turn=is_active,
            medkit_available=medkit,
            evac_available=evac,
            shoot_available=is_active and coop_shoot_available(session),
        )
        caption = coop_status_caption(session, storage, player.telegram_id)
        msg_id = session.message_ids.get(str(player.telegram_id))
        new_id = await _upsert_tactical_photo(
            bot,
            chat_id=player.telegram_id,
            message_id=msg_id,
            image_bytes=frame,
            caption=caption,
            markup=markup,
        )
        session.message_ids[str(player.telegram_id)] = new_id
        _patch_coop_message_ids(storage, session)
        return
    lobby = get_coop_lobby_by_player(storage, player.telegram_id)
    text = coop_menu_text(storage, player.telegram_id)
    await message.answer(
        text,
        reply_markup=coop_menu_keyboard(
            in_lobby=lobby is not None,
            is_host=lobby.host_id == player.telegram_id if lobby else False,
            lobby_id=lobby.lobby_id if lobby else None,
        ),
    )


@router.callback_query(F.data.startswith("coop:"))
async def coop_callback(callback: CallbackQuery, bot: Bot) -> None:
    assert callback.from_user
    storage = get_storage()
    telegram_id = callback.from_user.id
    action = (callback.data or "").removeprefix("coop:").strip()

    try:
        if await _reject_tactical_callback_if_dead(callback):
            return

        if action == "menu" or action == "refresh":
            text = coop_menu_text(storage, telegram_id)
            lobby = get_coop_lobby_by_player(storage, telegram_id)
            session = get_coop_session_by_player(storage, telegram_id)
            if session is not None:
                await _broadcast_coop_session(bot, storage, session)
                await safe_callback_answer(callback)
                return
            await edit_menu_message(
                callback,
                text,
                coop_menu_keyboard(
                    in_lobby=lobby is not None,
                    is_host=lobby.host_id == telegram_id if lobby else False,
                    lobby_id=lobby.lobby_id if lobby else None,
                ),
            )
            return

        if action == "create":
            result = create_coop_lobby(storage, telegram_id)
            if not result.ok:
                await reply_action_result(callback, result.text)
                return
            lobby = get_coop_lobby_by_player(storage, telegram_id)
            await edit_menu_message(
                callback,
                coop_menu_text(storage, telegram_id),
                coop_menu_keyboard(in_lobby=True, is_host=True, lobby_id=lobby.lobby_id if lobby else None),
            )
            from app.coop_mission import COOP_MISSION_TYPES

            player = storage.get_character(telegram_id, refresh_energy=False)
            nick = h(player.nickname) if player else str(telegram_id)
            mission_title = COOP_MISSION_TYPES.get(lobby.mission_kind, {}).get("title", "Кооп") if lobby else "Кооп"
            await _announce_lobby_to_common_chat(
                bot,
                telegram_id,
                title=f"🫂 {nick} создал кооп-лобби!",
                text=f"📍 {lobby.location} · Тип: {mission_title}" if lobby else "",
                lobby_payload=f"lobby_coop_{lobby.lobby_id}" if lobby else "lobby_coop",
            )
            return

        if action == "missions":
            lobby = get_coop_lobby_by_player(storage, telegram_id)
            if lobby is None or lobby.host_id != telegram_id:
                await reply_action_result(callback, "Тип миссии выбирает только лидер группы.")
                return
            await edit_menu_message(
                callback,
                "Выбери тип кооп-миссии:",
                coop_mission_pick_keyboard(),
            )
            return

        if action.startswith("mission:"):
            mission_kind = action.removeprefix("mission:").strip()
            result = set_coop_lobby_mission(storage, telegram_id, mission_kind)
            if not result.ok:
                await reply_action_result(callback, result.text)
                return
            lobby = get_coop_lobby_by_player(storage, telegram_id)
            await edit_menu_message(
                callback,
                f"{result.text}\n\n{coop_menu_text(storage, telegram_id)}",
                coop_menu_keyboard(
                    in_lobby=lobby is not None,
                    is_host=True,
                    lobby_id=lobby.lobby_id if lobby else None,
                ),
            )
            return

        if action == "list":
            player = storage.get_character(telegram_id, refresh_energy=False)
            if player is None:
                await reply_action_result(callback, "Сначала создай персонажа.")
                return
            lobbies = list_open_coop_lobbies(storage, player.location)
            await edit_menu_message(
                callback,
                f"Открытые группы на «{player.location}»:",
                coop_lobby_list_keyboard(lobbies),
            )
            return

        if action == "leave":
            result = leave_coop_lobby(storage, telegram_id)
            await apply_action_notifies(bot, result)
            await reply_action_result(callback, result.text)
            if result.ok:
                await edit_menu_message(
                    callback,
                    coop_menu_text(storage, telegram_id),
                    coop_menu_keyboard(in_lobby=False, is_host=False),
                )
            return

        if action.startswith("join:"):
            lobby_id = action.removeprefix("join:")
            result = join_coop_lobby(storage, telegram_id, lobby_id)
            if not result.ok:
                await reply_action_result(callback, result.text)
                return
            await apply_action_notifies(bot, result)
            lobby = get_coop_lobby_by_player(storage, telegram_id)
            await edit_menu_message(
                callback,
                coop_menu_text(storage, telegram_id),
                coop_menu_keyboard(
                    in_lobby=True,
                    is_host=lobby.host_id == telegram_id if lobby else False,
                    lobby_id=lobby.lobby_id if lobby else None,
                ),
            )
            return

        if action.startswith("start:"):
            lobby_id = action.removeprefix("start:")
            lobby = get_coop_lobby_by_player(storage, telegram_id)
            if lobby is None or lobby.lobby_id != lobby_id:
                await reply_action_result(callback, "Группа не найдена.")
                return
            result = start_coop_mission(storage, telegram_id)
            if not result.ok:
                await reply_action_result(callback, result.text)
                return
            session = get_coop_session_by_player(storage, telegram_id)
            if session is None:
                await reply_action_result(callback, result.text)
                return
            await _broadcast_coop_session(bot, storage, session, note=result.text)
            await safe_callback_answer(callback, "Вылазка началась!")
            return

        if action == "forfeit":
            result = coop_forfeit(storage, telegram_id)
            await _handle_coop_action(bot, callback, result)
            return

        if action == "medkit":
            result = coop_use_medkit(storage, telegram_id)
            await _handle_coop_action(bot, callback, result)
            return

        if action.startswith("move:"):
            direction = action.removeprefix("move:")
            result = coop_move(storage, telegram_id, direction)
            await _handle_coop_action(bot, callback, result)
            return

        if action.startswith("shoot:"):
            direction = action.removeprefix("shoot:")
            result = coop_shoot(storage, telegram_id, direction)
            await _handle_coop_action(bot, callback, result)
            return

        if action == "evac":
            result = coop_evacuate(storage, telegram_id)
            await _handle_coop_action(bot, callback, result)
            return

        await callback.answer("Неизвестное действие.", show_alert=True)
    except Exception:
        logger.exception("Coop callback failed for %s action=%s", telegram_id, action)
        await safe_callback_answer(callback, "Ошибка кооп-вылазки. Попробуй ещё раз или /fixme", show_alert=True)


@router.message(nav_button("🗺 Переход"))
async def show_travel(message: Message) -> None:
    try:
        await _show_travel_inner(message)
    except Exception as exc:
        logger.exception("Travel menu failed for %s", getattr(getattr(message, "from_user", None), "id", None))
        try:
            detail = _travel_error_detail(message.from_user, exc)
            await message.answer(f"⚠️ Меню перехода временно сломано. Попробуй ещё раз или /fixme.{detail}")
        except Exception:
            pass


async def _show_travel_inner(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    if await reject_if_busy(message, player.telegram_id, skip="travel"):
        return

    db = get_storage()
    from app.monolith_war import filter_travel_locations_for_faction

    locations = filter_travel_locations_for_faction(db.get_locations(), player.faction)
    traveling = is_traveling(player)
    show_n2o = traveling and can_use_n2o_during_travel(db, player.telegram_id)
    needs_repair = not traveling and needs_field_repair(player)

    if traveling:
        loc = format_location_display(player)
        text = (
            f"{loc}\n"
            "⏱ Отсчёт времени — в отдельном сообщении с таймером.\n\n"
            "Пока идёт переход, другие действия на точке недоступны."
        )
    else:
        text = (
            "Выбери локацию, затем транспорт (велик доступен даже если есть Нива/грузовик).\n"
            f"Пешком ×1, велосипед ×{TRAVEL_SPEED_BICYCLE:g} "
            f"(+награда контракта ×{TRANSPORT_QUEST_REWARD_MULT['bicycle']:g} если доехал на нём), "
            f"Нива ×{TRAVEL_SPEED_NIVA:g}, грузовик ×{TRAVEL_SPEED_TRUCK:g} (+ дизель).\n"
            "Переход занимает реальное время (1 игровая мин ≈ 10 сек).\n\n"
            f"{describe_travel_fuel_status(player)}"
        )
        if needs_repair:
            text += "\n\n⚠️ Техника сломана — подлатай её кнопкой ниже (бесплатно, до 5%), чтобы уехать."

    await message.answer(
        text,
        reply_markup=travel_keyboard(
            locations,
            traveling=traveling,
            show_n2o_button=show_n2o,
            show_field_repair=needs_repair,
        ),
    )

@router.callback_query(F.data == "travel:status")
async def travel_status_callback(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    status = travel_status_with_smuggle(get_storage(), callback.from_user.id) or travel_status_text(player)
    if not status:
        await callback.answer("Сейчас ты никуда не едешь.", show_alert=True)
        return
    if len(status) <= CALLBACK_ALERT_MAX_LEN:
        await callback.answer(status, show_alert=True)
        return
    await safe_callback_answer(callback)
    # Не шлём второе «В пути» — обновляем тот же live-таймер.
    storage = get_storage()
    show_n2o = can_use_n2o_during_travel(storage, callback.from_user.id)
    markup = travel_in_transit_keyboard(show_n2o_button=show_n2o)
    await upsert_travel_eta_message(
        callback.bot,
        callback.from_user.id,
        status,
        reply_markup=markup,
    )


@router.callback_query(F.data == "travel:back")
async def travel_back_callback(callback: CallbackQuery) -> None:
    try:
        await _travel_back_inner(callback)
    except Exception as exc:
        logger.exception("Travel back failed for %s", getattr(getattr(callback, "from_user", None), "id", None))
        try:
            await safe_callback_answer(
                callback,
                f"Ошибка перехода. Попробуй ещё раз или /fixme.{_travel_error_detail(callback.from_user, exc)}",
                show_alert=True,
            )
        except Exception:
            pass


async def _travel_back_inner(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    from app.monolith_war import filter_travel_locations_for_faction

    locations = filter_travel_locations_for_faction(
        get_storage().get_locations(), player.faction
    )
    storage = get_storage()
    traveling = is_traveling(player)
    show_n2o = traveling and can_use_n2o_during_travel(storage, player.telegram_id)
    needs_repair = not traveling and needs_field_repair(player)
    text = (
        "Выбери локацию, затем транспорт.\n\n"
        f"{describe_travel_fuel_status(player)}"
        "\n\n⚠️ Техника сломана — подлатай её кнопкой ниже (бесплатно, до 5%), чтобы уехать."
        if needs_repair
        else ""
    )
    await edit_menu_message(
        callback,
        text,
        travel_keyboard(
            locations,
            traveling=traveling,
            show_n2o_button=show_n2o,
            show_field_repair=needs_repair,
        ),
    )


@router.callback_query(F.data == "travel:fieldrepair")
async def travel_field_repair_callback(callback: CallbackQuery) -> None:
    """Бесплатно подлатать технику до 5% — чтобы уехать с локации."""
    try:
        storage = get_storage()
        if storage.get_character(callback.from_user.id) is None:
            await callback.answer("Сначала создай персонажа.", show_alert=True)
            return
        result = field_repair_vehicle(storage, callback.from_user.id)
        if not result.ok:
            await safe_callback_answer(callback, result.text, show_alert=True)
            return
        await safe_callback_answer(callback, result.text)
        player = storage.get_character(callback.from_user.id, refresh_energy=False)
        if player is None:
            return
        from app.monolith_war import filter_travel_locations_for_faction

        locations = filter_travel_locations_for_faction(storage.get_locations(), player.faction)
        traveling = is_traveling(player)
        text = (
            "Выбери локацию, затем транспорт.\n\n"
            f"{describe_travel_fuel_status(player)}"
        )
        await edit_menu_message(
            callback,
            text,
            travel_keyboard(
                locations,
                traveling=traveling,
                show_n2o_button=False,
                show_field_repair=needs_field_repair(player),
            ),
        )
    except Exception:
        logger.exception("Travel field repair failed for %s", getattr(getattr(callback, "from_user", None), "id", None))
        try:
            await safe_callback_answer(callback, "Ошибка ремонта. Попробуй ещё раз или /fixme", show_alert=True)
        except Exception:
            pass


def _travel_error_detail(from_user: Any | None, exc: Exception) -> str:
    """Детальный текст ошибки — только владельцу бота, остальным пусто."""
    try:
        from app.game_logic import OWNER_TELEGRAM_IDS

        if from_user is not None and int(getattr(from_user, "id", 0) or 0) in OWNER_TELEGRAM_IDS:
            return f"\n[{type(exc).__name__}: {exc}]"
    except Exception:
        pass
    return ""


@router.callback_query(F.data.startswith("travel:to:"))
async def travel_pick_destination(callback: CallbackQuery) -> None:
    try:
        await _travel_pick_destination_inner(callback)
    except Exception as exc:
        logger.exception("Travel pick failed for %s", getattr(getattr(callback, "from_user", None), "id", None))
        try:
            await safe_callback_answer(
                callback,
                f"Ошибка перехода. Попробуй ещё раз или /fixme.{_travel_error_detail(callback.from_user, exc)}",
                show_alert=True,
            )
        except Exception:
            pass


async def _travel_pick_destination_inner(callback: CallbackQuery) -> None:
    destination = (callback.data or "").removeprefix("travel:to:").strip()
    storage = get_storage()
    player = storage.get_character(callback.from_user.id)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    if not destination:
        await callback.answer("Некорректная локация.", show_alert=True)
        return
    modes = [
        (mode, f"{label} (−{energy} эн.)")
        for mode, label, _speed, energy in list_available_travel_modes(
            player, bound_transport=storage.get_bound_transport(callback.from_user.id)
        )
    ]
    await edit_menu_message(
        callback,
        f"Куда: «{destination}».\nВыбери транспорт:",
        travel_transport_keyboard(destination, modes),
    )


@router.callback_query(F.data.startswith("travel:go:"))
async def travel_go_callback(callback: CallbackQuery, bot: Bot) -> None:
    try:
        await _travel_go_inner(callback, bot)
    except Exception as exc:
        logger.exception("Travel go failed for %s", getattr(getattr(callback, "from_user", None), "id", None))
        try:
            await safe_callback_answer(
                callback,
                f"Ошибка перехода. Попробуй ещё раз или /fixme.{_travel_error_detail(callback.from_user, exc)}",
                show_alert=True,
            )
        except Exception:
            pass


async def _travel_go_inner(callback: CallbackQuery, bot: Bot) -> None:
    parts = (callback.data or "").split(":", maxsplit=3)
    if len(parts) < 4:
        await callback.answer("Некорректный переход.", show_alert=True)
        return
    mode = parts[2]
    destination = parts[3]
    storage = get_storage()
    result = travel_to(
        storage,
        callback.from_user.id,
        destination,
        transport_mode=mode,
    )
    if not result.ok:
        await reply_action_result(callback, result.text, bot=bot)
        return
    await safe_callback_answer(callback, "В путь!")
    # Разовые детали выезда + live-таймер, который правится каждую секунду.
    if callback.message is not None:
        await callback.message.answer(action_result_text(callback.from_user.id, result.text))
    else:
        await bot.send_message(callback.from_user.id, action_result_text(callback.from_user.id, result.text))
    await publish_travel_live_eta(bot, callback.from_user.id)


@router.callback_query(F.data.startswith("travel:"))
async def handle_travel_legacy(callback: CallbackQuery) -> None:
    """Совместимость: travel:<destination> → выбор транспорта."""
    raw = (callback.data or "").split(":", maxsplit=1)
    if len(raw) < 2:
        return
    destination = raw[1]
    if destination in {"status", "back"} or destination.startswith(("to:", "go:")):
        return
    callback.data = f"travel:to:{destination}"
    await travel_pick_destination(callback)


def _war_sections_markup_for(player: Character | None):
    from app.monolith_war import MONOLITH_FACTION

    return war_sections_keyboard(monolith=bool(player and player.faction == MONOLITH_FACTION))


@router.message(F.text == "⚔️ Война")
async def show_war(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    if await reject_if_busy(message, player.telegram_id):
        return
    if not player_ready(player):
        await message.answer("Сначала выбери группировку.")
        return

    await message.answer(
        "Раздел войны: выбери нужный блок.",
        reply_markup=_war_sections_markup_for(player),
    )


@router.callback_query(F.data == "war:section:root")
async def war_root_section_callback(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    await edit_menu_message(
        callback,
        "Раздел войны: выбери нужный блок.",
        _war_sections_markup_for(player),
    )


@router.callback_query(F.data == "war:section:scenario")
async def war_scenario_section_callback(callback: CallbackQuery) -> None:
    db = get_storage()
    player = db.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or not player_ready(player):
        await callback.answer("Сначала создай персонажа и выбери группировку.", show_alert=True)
        return
    alliance_overview = build_alliance_overview(db, player.telegram_id)
    explainer = (
        "Правила войны:\n"
        f"• Нейтральные — от {NCAP_MIN_MEMBERS} бойцов на 6×6 («🎯 Захват нейтральных точек», +{NCAP_SUCCESS_PAY_RU} RU, "
        f"+{RATING_REWARD['war_success']} рейт., −18 энергии, 8 мин; захват удержанием центра) "
        f"или лобби от {WAR_MIN_FACTION_MEMBERS} на ту же точку (9×9, −24 энергии).\n"
        f"• Занятые точки и базы — только лобби (мин. {WAR_MIN_FACTION_MEMBERS} бойцов), штурм 9×9, 10 мин / ход 10 сек, "
        f"−{WAR_LOBBY_ENERGY_COST} энергии, 1 аптечка/боец.\n"
        f"• Награды лобби (выжившим): хост +{WAR_SUCCESS_PAY_RU} RU (+{RATING_REWARD['war_success']} рейт.), "
        f"союзники +{WAR_ALLY_SUCCESS_PAY_RU} RU (+{WAR_ALLY_SUCCESS_RATING} рейт.).\n"
        "• Лидер группировки, стоя на своей точке, может передать её союзнику "
        "(«🎁 Передача точки союзнику»).\n"
        "• Рейды на логова — в «🪖 Рейды» (2–5 бойцов); "
        "успех: 1400 + 180×выживших RU в казну, −18 энергии; "
        f"склад/гараж — −{DEPOT_RAID_ENERGY_COST} энергии, только без союза.\n"
        "• В рейде: 1 аптечка, «💊 Поднять» раненого; «🏳 Сдаться» — провал для всех.\n"
        "• Нельзя штурмовать свои и союзнические точки.\n"
        "• При успехе лобби контроль получает группировка-хост.\n"
        "• На занятых точках автоматически дежурят боты группировки (+защитники в штурме).\n"
        "• Укрепление базы: 100000 RU из казны, +1 защитник и +1 урон за уровень в штурме.\n"
        "• Казна и склад — в «👥 Группировка».\n"
    )
    await edit_menu_message(
        callback,
        explainer + "\n" + alliance_overview,
        alliance_keyboard(),
    )


@router.callback_query(F.data == "war:section:ncap")
async def war_ncap_section_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or not player_ready(player):
        await callback.answer("Сначала создай персонажа и выбери группировку.", show_alert=True)
        return
    neutral = [
        loc
        for loc in storage.get_locations()
        if not str(loc.get("controlled_by") or "").strip()
    ]
    if not neutral:
        await edit_menu_message(
            callback,
            "Сейчас нет нейтральных точек для захвата.",
            _war_sections_markup_for(player),
        )
        return
    await edit_menu_message(
        callback,
        "Выбери нейтральную точку для захвата (нужна группа от 2 бойцов):",
        locations_keyboard(neutral, mode="war", back_callback="war:section:root"),
    )


@router.callback_query(F.data == "war:section:transfer")
async def war_transfer_section_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or not player_ready(player):
        await callback.answer("Сначала создай персонажа и выбери группировку.", show_alert=True)
        return
    if player.faction is None or storage.get_faction_leader_id(player.faction) != callback.from_user.id:
        await callback.answer("Передавать точку может только лидер группировки.", show_alert=True)
        return
    loc_name = player.location
    location = storage.get_location(loc_name)
    if location is None or str(location.get("controlled_by") or "") != player.faction:
        await edit_menu_message(
            callback,
            f"Передача доступна только на точке под контролем «{player.faction}».\n"
            f"Сейчас ты на «{loc_name}».",
            _war_sections_markup_for(player),
        )
        return
    if str(location.get("point_type") or "") == "база":
        await edit_menu_message(
            callback,
            f"«{loc_name}» — база группировки, её нельзя передать союзнику.\n"
            "Передавать можно только обычные контролируемые точки.",
            _war_sections_markup_for(player),
        )
        return
    allies = sorted(storage.list_faction_alliances(player.faction))
    if not allies:
        await edit_menu_message(
            callback,
            f"Точка «{loc_name}» под вашим контролем, но нет союзников для передачи.",
            _war_sections_markup_for(player),
        )
        return
    await edit_menu_message(
        callback,
        f"Точка «{loc_name}» под контролем «{player.faction}». Кому передать?",
        war_transfer_keyboard(allies, loc_name),
    )


@router.callback_query(F.data == "war:section:lobby")
async def war_lobby_section_callback(callback: CallbackQuery, bot: Bot) -> None:
    db = get_storage()
    player = db.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or not player_ready(player):
        await callback.answer("Сначала создай персонажа и выбери группировку.", show_alert=True)
        return
    await _show_war_lobby_menu(callback, bot)


async def _announce_monolith_to_common_chat(bot: Bot, html: str) -> None:
    """Объявление окна/исхода Монолита в общий чат Зоны."""
    from app.season_chat_titles import ZONE_COMMON_CHAT_ID

    try:

        await bot.send_message(ZONE_COMMON_CHAT_ID, html, parse_mode=ParseMode.HTML)
    except Exception:
        logger.exception("Failed to post monolith war announce to common chat")


async def _announce_lobby_to_common_chat(
    bot: Bot,
    telegram_id: int,
    *,
    title: str,
    text: str,
    lobby_payload: str,
) -> None:
    """Одно уведомление о новом лобби в чат группировки игрока + кнопка-ссылка в бота."""
    from app.season_chat_titles import ZONE_FACTION_CHAT_IDS
    from app.keyboards import lobby_join_url_keyboard

    player = get_storage().get_character(telegram_id, refresh_energy=False)
    faction = str(player.faction or "") if player else ""
    chat_id = ZONE_FACTION_CHAT_IDS.get(faction)
    if chat_id is None:
        return
    try:
        me = await bot.get_me()
        username = (me.username or "").strip()
        if not username:
            return
        url = f"https://t.me/{username}?start={lobby_payload}"
        await bot.send_message(chat_id, f"{title}\n{text}", reply_markup=lobby_join_url_keyboard(url))
    except Exception:
        logger.exception("Failed to post lobby announcement to faction chat")


async def _open_lobby_from_payload(message: Message, args: str) -> None:
    """Открыть меню лобби из deep-link при /start lobby_..."""
    storage = get_storage()
    telegram_id = message.from_user.id
    raw = args.removeprefix("lobby_").strip()
    kind = raw.split("_", maxsplit=1)[0]
    payload_rest = raw.split("_", maxsplit=1)[1] if "_" in raw else ""
    try:
        if kind == "coop":
            lobby_id = payload_rest
            if lobby_id:
                from app.coop_mission import join_coop_lobby

                result = join_coop_lobby(storage, telegram_id, lobby_id)
                if result.ok:
                    await message.answer(
                        f"{result.text}\n\n{coop_menu_text(storage, telegram_id)}",
                        reply_markup=coop_menu_keyboard(in_lobby=True, is_host=False, lobby_id=lobby_id),
                    )
                    return
                await message.answer(result.text)
            lobby = get_coop_lobby_by_player(storage, telegram_id)
            from app.coop_mission import list_open_coop_lobbies

            player = storage.get_character(telegram_id, refresh_energy=False)
            lobbies = list_open_coop_lobbies(storage, player.location) if player else []
            text = coop_menu_text(storage, telegram_id)
            kb = coop_menu_keyboard(
                in_lobby=lobby is not None,
                is_host=lobby.host_id == telegram_id if lobby else False,
                lobby_id=lobby.lobby_id if lobby else None,
            )
            await message.answer(
                f"{text}\n\nОткрытые группы на «{player.location if player else '?'}»:",
                reply_markup=coop_lobby_list_keyboard(lobbies) if lobbies else kb,
            )
            return
        if kind == "war":
            db = storage
            player = db.get_character(telegram_id, refresh_energy=False)
            if player is None:
                await message.answer("Сначала создай персонажа.")
                return
            lobby = find_open_war_lobby_for_character(db, player)
            if lobby is not None:
                result = create_or_join_war_lobby(db, telegram_id, str(lobby["location"]))
                await message.answer(f"{result.text}\n\n{build_war_lobby_overview(db, telegram_id)}")
                return
            overview = build_war_lobby_overview(db, telegram_id)
            can_dissolve = can_dissolve_war_lobby(db, telegram_id)
            from app.monolith_war import monolith_join_button_visible, monolith_join_button_label

            markup = war_lobby_keyboard(
                db.get_locations(),
                can_dissolve=can_dissolve,
                monolith_join=monolith_join_button_visible(db, telegram_id),
                monolith_join_label=monolith_join_button_label(db),
            )
            await message.answer(overview, reply_markup=markup)
            return
        if kind == "raid":
            db = storage
            player = db.get_character(telegram_id, refresh_energy=False)
            if player is None or player.faction is None:
                await message.answer("Сначала создай персонажа и выбери группировку.")
                return
            open_raid = db.get_open_raid_for_faction(player.faction)
            if open_raid is not None:
                raid_kind = resolve_open_raid_kind(open_raid)
                if raid_kind in DEPOT_RAID_KINDS:
                    result = create_or_join_depot_raid(
                        db,
                        telegram_id,
                        str(open_raid.get("target_faction") or ""),
                        depot=raid_kind,
                    )
                else:
                    result = create_or_join_faction_raid(db, telegram_id, str(open_raid["location"]))
                text = f"{result.text}\n\n{build_raids_overview(db, telegram_id)}"
                markup = raid_keyboard(
                    db.get_locations(),
                    led_raids=db.list_open_raids_led_by(telegram_id),
                    war_enemy_factions=list_war_enemy_factions(db, player.faction),
                )
                await message.answer(text, reply_markup=markup)
                return
            led_raids = db.list_open_raids_led_by(telegram_id)
            war_enemies = list_war_enemy_factions(db, player.faction)
            await message.answer(
                build_raids_overview(db, telegram_id),
                reply_markup=raid_keyboard(db.get_locations(), led_raids=led_raids, war_enemy_factions=war_enemies),
            )
            return
    except Exception:
        logger.exception("Failed to open lobby from start payload for %s", telegram_id)
    await message.answer("Не удалось открыть лобби. Меню доступно в личке бота.", reply_markup=main_menu_keyboard())


@router.callback_query(F.data == "war:section:monolith_attack")
async def war_monolith_attack_section_callback(callback: CallbackQuery) -> None:
    from app.monolith_war import MONOLITH_FACTION

    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or player.faction != MONOLITH_FACTION:
        await callback.answer("Раздел только для Монолита.", show_alert=True)
        return
    targets = list_assaultable_locations(storage, MONOLITH_FACTION)
    if not targets:
        await edit_menu_message(
            callback,
            "Нет целей для атаки Монолита.",
            _war_sections_markup_for(player),
        )
        return
    await edit_menu_message(
        callback,
        "☢ Атака Монолита\n"
        "Выбери цель. Откроется окно 15 мин: ты сразу в атакующем отряде, "
        "союзники могут вступить или послать ботов.\n"
        "Без живых штурмующих — авто 90/10.\n"
        "Команда: /monolith_attack [локация]",
        monolith_attack_targets_keyboard(targets),
    )


@router.callback_query(F.data.startswith("monolith_war:attack:"))
async def monolith_war_attack_callback(callback: CallbackQuery, bot: Bot) -> None:
    from app.monolith_war import (
        format_monolith_war_call,
        get_pending_monolith_war,
        monolith_join_button_label,
        start_monolith_attack,
    )
    from aiogram.enums import ParseMode

    location = (callback.data or "").removeprefix("monolith_war:attack:").strip()
    result = start_monolith_attack(get_storage(), callback.from_user.id, location)
    await reply_action_result(callback, result.text)
    if not result.ok:
        return
    storage = get_storage()
    pending = get_pending_monolith_war(storage)
    html = format_monolith_war_call(pending) if pending else result.text
    notify = set((result.payload or {}).get("monolith_notify_ids") or [])
    markup = war_lobby_keyboard([], monolith_join=True, monolith_join_label=monolith_join_button_label(storage))
    for uid in notify:
        try:
            await bot.send_message(
                int(uid),
                html,
                parse_mode=ParseMode.HTML,
                reply_markup=markup,
            )
        except Exception:
            logger.debug("Failed monolith attack notify to %s", uid)
    if pending is not None:
        await _announce_monolith_to_common_chat(bot, html)
    await _refresh_war_lobby_menu(callback, bot)


@router.message(Command("monolith_attack"), F.chat.type == "private")
async def monolith_attack_command(message: Message, bot: Bot, command: CommandObject) -> None:
    """Атака Монолита: /monolith_attack Росток — для бойца Монолита или админа в Монолите."""
    from app.monolith_war import (
        MONOLITH_FACTION,
        format_monolith_war_call,
        get_pending_monolith_war,
        monolith_join_button_label,
        start_monolith_attack,
    )
    from aiogram.enums import ParseMode

    storage = get_storage()
    player = storage.get_character(message.from_user.id, refresh_energy=False)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if player.faction != MONOLITH_FACTION and not is_admin_user(message.from_user.id):
        await message.answer("Команда для бойцов Монолита (или админа в Монолите).")
        return
    if player.faction != MONOLITH_FACTION:
        await message.answer("Сначала /setfaction … Монолит, потом атака.")
        return
    loc = (command.args or "").strip()
    if not loc:
        targets = list_assaultable_locations(storage, MONOLITH_FACTION)
        names = ", ".join(str(t["name"]) for t in targets)
        await message.answer(
            "Использование: /monolith_attack [локация]\n"
            f"Пример: /monolith_attack Росток\n"
            f"Цели: {names or '—'}\n"
            "Либо: ⚔️ Война → ☢ Атака Монолита"
        )
        return
    result = start_monolith_attack(storage, message.from_user.id, loc)
    await message.answer(result.text)
    if not result.ok:
        return
    pending = get_pending_monolith_war(storage)
    html = format_monolith_war_call(pending) if pending else result.text
    markup = war_lobby_keyboard([], monolith_join=True, monolith_join_label=monolith_join_button_label(storage))
    for uid in (result.payload or {}).get("monolith_notify_ids") or []:
        try:
            await bot.send_message(
                int(uid),
                html,
                parse_mode=ParseMode.HTML,
                reply_markup=markup,
            )
        except Exception:
            logger.debug("Failed monolith attack cmd notify to %s", uid)
    if pending is not None:
        await _announce_monolith_to_common_chat(bot, html)


async def _show_war_lobby_menu(callback: CallbackQuery, bot: Bot) -> None:
    db = get_storage()
    player = db.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        return
    overview = build_war_lobby_overview(db, player.telegram_id)
    from app.monolith_war import monolith_join_button_label, monolith_join_button_visible, monolith_war_status_line

    mono_line = monolith_war_status_line(db)
    if mono_line:
        overview = f"{overview}\n\n⚠ {mono_line}"
    mono_join = monolith_join_button_visible(db, player.telegram_id)
    markup = war_lobby_keyboard(
        list_assaultable_locations(db, player.faction or ""),
        can_dissolve=can_dissolve_war_lobby(db, player.telegram_id),
        monolith_join=mono_join,
        monolith_join_label=monolith_join_button_label(db),
    )
    session = get_cwar_session_by_player(db, player.telegram_id)
    if session is not None:
        await _broadcast_cwar_session(bot, db, session)
        await safe_callback_answer(callback)
        return
    await edit_menu_message(callback, overview, markup)


async def _refresh_war_lobby_menu(callback: CallbackQuery, bot: Bot) -> None:
    await _show_war_lobby_menu(callback, bot)


@router.callback_query(F.data.startswith("war:transfer:"))
async def war_transfer_location_callback(callback: CallbackQuery) -> None:
    ally_faction = (callback.data or "").split(":", maxsplit=2)[2]
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Персонаж не найден.", show_alert=True)
        return
    result = transfer_location_to_ally(get_storage(), callback.from_user.id, player.location, ally_faction)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data.startswith("war:"))
async def handle_war_legacy_callback(callback: CallbackQuery, bot: Bot) -> None:
    """Кнопки штурма: нейтральные точки — тактический захват."""
    location = (callback.data or "").split(":", maxsplit=1)[1]
    if location.startswith("section:") or location.startswith("transfer:"):
        await safe_callback_answer(callback)
        return
    result = attack_location(get_storage(), callback.from_user.id, location)
    if result.ok and (result.payload or {}).get("ncap_lobby"):
        await _show_ncap_lobby_menu(callback, callback.from_user.id)
        await safe_callback_answer(callback, result.text[:CALLBACK_ALERT_MAX_LEN] if len(result.text) <= CALLBACK_ALERT_MAX_LEN else "Группа")
        return
    await reply_action_result(callback, result.text)


@router.callback_query(F.data.startswith("war_lobby:create:"))
async def war_lobby_create_callback(callback: CallbackQuery, bot: Bot) -> None:
    location = (callback.data or "").split(":", maxsplit=2)[2]
    result = create_or_join_war_lobby(get_storage(), callback.from_user.id, location)
    await reply_action_result(callback, result.text)
    if result.ok:
        await _refresh_war_lobby_menu(callback, bot)
        player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
        nick = h(player.nickname) if player else str(callback.from_user.id)
        await _announce_lobby_to_common_chat(
            bot,
            callback.from_user.id,
            title=f"⚔️ {nick} создал военное лобби!",
            text=f"Цель: «{location}» · фракция: {player.faction if player else '—'}",
            lobby_payload="lobby_war",
        )


@router.callback_query(F.data == "war_lobby:join")
async def war_lobby_join_callback(callback: CallbackQuery, bot: Bot) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None or player.faction is None:
        await callback.answer("Нужен персонаж с группировкой.", show_alert=True)
        return
    lobby = get_storage().get_open_war_lobby_for_faction(player.faction)
    if lobby is None:
        await callback.answer("Открытых лобби войны нет.", show_alert=True)
        return
    result = create_or_join_war_lobby(get_storage(), callback.from_user.id, str(lobby["location"]))
    await reply_action_result(callback, result.text)
    if result.ok:
        await _refresh_war_lobby_menu(callback, bot)


@router.callback_query(F.data == "war_lobby:launch")
async def war_lobby_launch_callback(callback: CallbackQuery, bot: Bot) -> None:
    result = launch_war_lobby(get_storage(), callback.from_user.id)
    if result.ok and result.tactical_cwar:
        storage = get_storage()
        session = get_cwar_session_by_player(storage, callback.from_user.id)
        if session is not None:
            await _broadcast_cwar_session(bot, storage, session, note=result.text)
            await safe_callback_answer(callback, "Тактический штурм!")
            return
    if result.ok and result.monolith_pending:
        from app.monolith_war import format_monolith_war_call, get_pending_monolith_war, monolith_join_button_label
        from aiogram.enums import ParseMode

        storage = get_storage()
        pending = get_pending_monolith_war(storage)
        html = format_monolith_war_call(pending) if pending else result.text
        notify = set(result.monolith_notify_ids) | set(result.notify_member_ids)
        markup = war_lobby_keyboard([], monolith_join=True, monolith_join_label=monolith_join_button_label(storage))
        for uid in notify:
            try:
                await bot.send_message(
                    uid,
                    html,
                    parse_mode=ParseMode.HTML,
                    reply_markup=markup,
                )
            except Exception:
                logger.debug("Failed monolith war notify to %s", uid)
        if pending is not None:
            await _announce_monolith_to_common_chat(bot, html)
        await reply_action_result(callback, result.text)
        await _refresh_war_lobby_menu(callback, bot)
        return
    await deliver_group_result(callback, bot, result, prefix="📣 Итог штурма:")
    if result.ok:
        await _refresh_war_lobby_menu(callback, bot)


@router.callback_query(F.data == "monolith_war:join")
async def monolith_war_join_callback(callback: CallbackQuery, bot: Bot) -> None:
    from app.monolith_war import join_monolith_war

    result = join_monolith_war(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)
    if result.ok:
        await _refresh_war_lobby_menu(callback, bot)


@router.callback_query(F.data == "monolith_war:bots")
async def monolith_war_bots_callback(callback: CallbackQuery, bot: Bot) -> None:
    from app.monolith_war import send_monolith_bots

    result = send_monolith_bots(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)
    if result.ok:
        await _refresh_war_lobby_menu(callback, bot)


@router.callback_query(F.data == "monolith_war:start")
async def monolith_war_start_callback(callback: CallbackQuery, bot: Bot) -> None:
    from app.monolith_war import force_start_monolith_war, format_monolith_war_resolve_html

    storage = get_storage()
    result = force_start_monolith_war(storage, callback.from_user.id)
    await reply_action_result(callback, result.text)
    if not result.ok:
        return
    outcome = (result.payload or {}).get("monolith_outcome") or {}
    text = str(outcome.get("text") or result.text)
    for uid in outcome.get("notify_ids") or []:
        try:
            await bot.send_message(int(uid), text)
        except Exception:
            logger.debug("Failed monolith war force-start notify to %s", uid)
    await _announce_monolith_to_common_chat(bot, format_monolith_war_resolve_html(text))
    if outcome.get("kind") == "tactical":
        session = outcome.get("session")
        if session is not None:
            await _broadcast_cwar_session(bot, storage, session, note=text)
            await safe_callback_answer(callback, "Бой Монолита!")
            return
    await _refresh_war_lobby_menu(callback, bot)


@router.callback_query(F.data == "war_lobby:dissolve")
async def war_lobby_dissolve_callback(callback: CallbackQuery, bot: Bot) -> None:
    result = dissolve_war_lobby(get_storage(), callback.from_user.id)
    await deliver_group_result(callback, bot, result, prefix="📣 Лобби распущено:")
    if result.ok:
        await _refresh_war_lobby_menu(callback, bot)


@router.callback_query(F.data.startswith("alliance:propose:"))
async def alliance_propose_callback(callback: CallbackQuery, bot: Bot) -> None:
    target_faction = (callback.data or "").split(":", maxsplit=2)[2]
    result = propose_alliance(get_storage(), callback.from_user.id, target_faction)
    await finish_callback_action(callback, result, bot)


@router.callback_query(F.data == "alliance:menu:propose")
async def alliance_propose_menu_callback(callback: CallbackQuery) -> None:
    db = get_storage()
    player = db.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or not player.faction:
        await callback.answer("Сначала создай персонажа и выбери группировку.", show_alert=True)
        return
    others = [
        str(faction.get("name", ""))
        for faction in db.get_factions()
        if str(faction.get("name", "")) and str(faction["name"]) != player.faction
    ]
    if not others:
        await edit_menu_message(callback, "Нет доступных группировок для предложения договора о союзе.", alliance_keyboard())
        return
    await edit_menu_message(
        callback,
        "Выбери группировку для предложения договора о союзе:",
        alliance_target_keyboard(db.get_factions(), player.faction, mode="propose"),
    )


@router.callback_query(F.data == "alliance:menu:declare_war")
async def alliance_war_menu_callback(callback: CallbackQuery) -> None:
    db = get_storage()
    player = db.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or not player.faction:
        await callback.answer("Сначала создай персонажа и выбери группировку.", show_alert=True)
        return
    others = [
        str(faction.get("name", ""))
        for faction in db.get_factions()
        if str(faction.get("name", "")) and str(faction["name"]) != player.faction
    ]
    if not others:
        await edit_menu_message(callback, "Нет доступных группировок для объявления войны.", alliance_keyboard())
        return
    await edit_menu_message(
        callback,
        "Выбери группировку для объявления войны:",
        alliance_target_keyboard(db.get_factions(), player.faction, mode="declare_war"),
    )


@router.callback_query(F.data == "alliance:menu:break")
async def alliance_break_menu_callback(callback: CallbackQuery) -> None:
    db = get_storage()
    player = db.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or not player.faction:
        await callback.answer("Сначала создай персонажа и выбери группировку.", show_alert=True)
        return
    others = [
        str(faction.get("name", ""))
        for faction in db.get_factions()
        if str(faction.get("name", "")) and str(faction["name"]) != player.faction
    ]
    if not others:
        await edit_menu_message(callback, "Нет доступных группировок для разрыва союза.", alliance_keyboard())
        return
    await edit_menu_message(
        callback,
        "Выбери группировку для разрыва союза:",
        alliance_target_keyboard(db.get_factions(), player.faction, mode="break"),
    )


@router.callback_query(F.data == "alliance:menu:confirm")
async def alliance_confirm_menu_callback(callback: CallbackQuery) -> None:
    db = get_storage()
    player = db.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or not player.faction:
        await callback.answer("Сначала создай персонажа и выбери группировку.", show_alert=True)
        return
    incoming = db.list_incoming_alliance_requests(player.faction)
    pending_from = [str(row["requester_faction"]) for row in incoming]
    if not pending_from:
        await edit_menu_message(callback, "Входящих предложений на союз нет.", alliance_keyboard())
        return
    await edit_menu_message(
        callback,
        "Входящие предложения на союз:",
        alliance_pending_keyboard(pending_from),
    )


@router.callback_query(F.data == "alliance:menu:back")
async def alliance_menu_back_callback(callback: CallbackQuery) -> None:
    await edit_menu_message(callback, "Раздел дипломатии:", alliance_keyboard())



@router.callback_query(F.data.startswith("alliance:confirm:"))
async def alliance_confirm_callback(callback: CallbackQuery, bot: Bot) -> None:
    source_faction = (callback.data or "").split(":", maxsplit=2)[2]
    result = accept_alliance(get_storage(), callback.from_user.id, source_faction)
    await finish_callback_action(callback, result, bot)


@router.callback_query(F.data.startswith("alliance:break:"))
async def alliance_break_callback(callback: CallbackQuery, bot: Bot) -> None:
    target_faction = (callback.data or "").split(":", maxsplit=2)[2]
    result = break_alliance(get_storage(), callback.from_user.id, target_faction)
    await finish_callback_action(callback, result, bot)


@router.callback_query(F.data.startswith("alliance:war:"))
async def alliance_war_callback(callback: CallbackQuery, bot: Bot) -> None:
    target_faction = (callback.data or "").split(":", maxsplit=2)[2]
    result = declare_war(get_storage(), callback.from_user.id, target_faction)
    await finish_callback_action(callback, result, bot)


@router.message(F.text == "🪖 Рейды")
async def show_raids(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    if await reject_if_busy(message, player.telegram_id):
        return
    if not player_ready(player):
        await message.answer("Сначала выбери группировку.")
        return
    db = get_storage()
    text = build_raids_overview(db, player.telegram_id)
    led_raids = db.list_open_raids_led_by(player.telegram_id)
    war_enemies = list_war_enemy_factions(db, player.faction) if player.faction else []
    await message.answer(
        text,
        reply_markup=raid_keyboard(db.get_locations(), led_raids=led_raids, war_enemy_factions=war_enemies),
    )


@router.callback_query(F.data.startswith("raid:create:"))
async def create_raid_callback(callback: CallbackQuery, bot: Bot) -> None:
    location = (callback.data or "").split(":", maxsplit=2)[2]
    result = create_or_join_faction_raid(get_storage(), callback.from_user.id, location)
    await reply_action_result(callback, result.text, bot=bot)
    await apply_action_notifies(bot, result)
    if result.ok:
        player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
        nick = h(player.nickname) if player else str(callback.from_user.id)
        await _announce_lobby_to_common_chat(
            bot,
            callback.from_user.id,
            title=f"🪖 {nick} создал открытый рейд!",
            text=f"Цель: «{location}»" + (f" · фракция: {player.faction}" if player and player.faction else ""),
            lobby_payload="lobby_raid",
        )


@router.callback_query(F.data.startswith("raid:depot:"))
async def create_depot_raid_callback(callback: CallbackQuery, bot: Bot) -> None:
    parts = (callback.data or "").split(":", maxsplit=3)
    if len(parts) != 4 or parts[2] not in DEPOT_RAID_KINDS:
        await callback.answer("Некорректный запрос рейда.", show_alert=True)
        return
    depot_kind, target_faction = parts[2], parts[3]
    result = create_or_join_depot_raid(get_storage(), callback.from_user.id, target_faction, depot=depot_kind)
    await reply_action_result(callback, result.text, bot=bot)
    await apply_action_notifies(bot, result)


@router.callback_query(F.data == "raid:join")
async def join_raid_callback(callback: CallbackQuery, bot: Bot) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None or player.faction is None:
        await callback.answer("Нужен персонаж с группировкой.", show_alert=True)
        return
    open_raid = get_storage().get_open_raid_for_faction(player.faction)
    if open_raid is None:
        await callback.answer("Открытых рейдов нет.", show_alert=True)
        return
    raid_kind = resolve_open_raid_kind(open_raid)
    if raid_kind in DEPOT_RAID_KINDS:
        result = create_or_join_depot_raid(
            get_storage(),
            callback.from_user.id,
            str(open_raid.get("target_faction") or ""),
            depot=raid_kind,
        )
    else:
        result = create_or_join_faction_raid(get_storage(), callback.from_user.id, str(open_raid["location"]))
    await reply_action_result(callback, result.text, bot=bot)
    await apply_action_notifies(bot, result)


@router.callback_query(F.data == "raid:ally:join")
async def join_raid_as_ally_callback(callback: CallbackQuery, bot: Bot) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None or player.faction is None:
        await callback.answer("Нужен персонаж с группировкой.", show_alert=True)
        return
    storage = get_storage()
    open_raid = storage.get_open_raid_for_faction(player.faction)
    if open_raid is None:
        for ally in storage.list_faction_alliances(player.faction):
            ally_open = storage.get_open_raid_for_faction(ally)
            if ally_open is not None:
                open_raid = ally_open
                break
    if open_raid is None:
        await callback.answer("Открытых рейдов союзников нет.", show_alert=True)
        return
    raid_kind = resolve_open_raid_kind(open_raid)
    if raid_kind in DEPOT_RAID_KINDS:
        result = create_or_join_depot_raid(
            storage,
            callback.from_user.id,
            str(open_raid.get("target_faction") or ""),
            depot=raid_kind,
        )
    else:
        result = create_or_join_faction_raid(storage, callback.from_user.id, str(open_raid["location"]))
    await reply_action_result(callback, result.text, bot=bot)
    await apply_action_notifies(bot, result)


@router.callback_query(F.data == "raid:launch")
async def launch_raid_callback(callback: CallbackQuery, bot: Bot) -> None:
    storage = get_storage()
    telegram_id = callback.from_user.id
    clear_stale_raid_grid_session(storage, telegram_id)

    session = get_raid_grid_session_by_player(storage, telegram_id)
    if session is None:
        player = storage.get_character(telegram_id, refresh_energy=False)
        if player is not None and player.faction:
            session = find_raid_grid_session_for_faction(storage, player.faction)

    if session is not None:
        await safe_callback_answer(callback, "Карта рейда")
        try:
            await _broadcast_rgrid_session(bot, storage, session, callback=callback)
        except Exception:
            logger.exception("Failed to re-open tactical raid map for user %s", telegram_id)
            await reply_action_result(callback, "Не удалось показать карту рейда.", bot=bot)
        return

    result = launch_open_raid(storage, telegram_id)
    if result.ok and result.tactical_raid:
        session = get_raid_grid_session_by_player(storage, telegram_id)
        if session is None:
            for pid in result.notify_member_ids:
                session = get_raid_grid_session_by_player(storage, pid)
                if session is not None:
                    break
        if session is not None:
            await safe_callback_answer(callback, "Тактический рейд!")
            try:
                await _broadcast_rgrid_session(bot, storage, session, note=result.text, callback=callback)
            except Exception:
                logger.exception("Failed to broadcast tactical raid map for raid #%s", session.raid_id)
                await reply_action_result(
                    callback,
                    f"{result.text}\n\n⚠️ Не удалось отправить карту. Попробуй нажать «Запустить» ещё раз.",
                    bot=bot,
                )
                return
            for pid in result.notify_member_ids:
                if pid == telegram_id:
                    continue
                try:
                    await bot.send_message(pid, action_result_text(pid, result.text))
                except Exception:
                    logger.exception("Failed to notify rgrid start to %s", pid)
            return
        logger.error(
            "Tactical raid started but rgrid session missing (leader=%s, members=%s)",
            telegram_id,
            result.notify_member_ids,
        )
        await reply_action_result(
            callback,
            f"{result.text}\n\n⚠️ Карта не найдена. Попробуй нажать «Запустить» ещё раз.",
            bot=bot,
        )
        return

    await deliver_group_result(callback, bot, result, prefix="📣 Итог рейда:")


@router.callback_query(F.data == "raid:cancel:all")
async def cancel_all_raids_callback(callback: CallbackQuery, bot: Bot) -> None:
    storage = get_storage()
    leader_id = callback.from_user.id
    open_raids = storage.list_open_raids_led_by(leader_id)
    notify_ids: set[int] = set()
    for raid in open_raids:
        notify_ids.update(storage.get_raid_member_ids(int(raid["id"])))

    result = cancel_all_raids_by_leader(storage, leader_id)
    if result.ok and notify_ids:
        from types import SimpleNamespace

        group = SimpleNamespace(
            ok=True,
            text=f"Рейд отменён создателем.\n{result.text}",
            notify_member_ids=tuple(notify_ids),
        )
        await deliver_group_result(callback, bot, group, prefix="📣")
    else:
        await reply_action_result(callback, result.text, bot=bot)


@router.callback_query(F.data.startswith("raid:cancel:"))
async def cancel_one_raid_callback(callback: CallbackQuery, bot: Bot) -> None:
    payload = (callback.data or "").split(":")
    # raid:cancel:all handled above; raid:cancel:<id>
    if len(payload) != 3 or payload[2] == "all":
        return
    try:
        raid_id = int(payload[2])
    except ValueError:
        await callback.answer("Некорректный рейд", show_alert=True)
        return

    storage = get_storage()
    leader_id = callback.from_user.id
    member_ids = tuple(storage.get_raid_member_ids(raid_id))
    result = cancel_raid_by_leader(storage, leader_id, raid_id)
    if result.ok and member_ids:
        from types import SimpleNamespace

        group = SimpleNamespace(
            ok=True,
            text=result.text,
            notify_member_ids=member_ids,
        )
        await deliver_group_result(callback, bot, group, prefix="📣")
    else:
        await reply_action_result(callback, result.text, bot=bot)


def _pda_keyboard_for(player: Character | None):
    is_leader = False
    if player is not None and player.faction:
        storage = get_storage()
        is_leader = storage.get_faction_leader_id(player.faction) == player.telegram_id
    return pda_keyboard(is_leader=is_leader)


def _faction_group_keyboard_for(telegram_id: int):
    storage = get_storage()
    player = storage.get_character(telegram_id, refresh_energy=False)
    is_leader = bool(
        player
        and player.faction
        and storage.get_faction_leader_id(player.faction) == telegram_id
    )
    can_wh = bool(player and can_withdraw_faction_warehouse(storage, player))
    can_tr = bool(player and can_withdraw_faction_treasury(storage, player))
    can_request = bool(player and can_request_garage_vehicle_rental(storage, player))
    pending = 0
    if player and player.faction and can_wh:
        pending = len(list_garage_rental_requests_for_faction(storage, player.faction))
    return faction_group_keyboard(
        is_leader=is_leader,
        can_withdraw_warehouse=can_wh,
        can_withdraw_treasury=can_tr,
        can_request_garage_rental=can_request,
        pending_garage_requests=pending,
        faction=player.faction if player else None,
    )


def _faction_buildings_keyboard(storage, faction: str | None):
    """Клавиатура меню построек: «Построить …» для ещё не построенных + назад."""
    from aiogram.types import InlineKeyboardButton

    from app.faction_buildings import BUILDING_KEYS, BUILDING_TITLES, get_building_state

    rows: list[list[InlineKeyboardButton]] = []
    if faction:
        for key in BUILDING_KEYS:
            if not get_building_state(storage, faction, key).get("built"):
                rows.append(
                    [
                        InlineKeyboardButton(
                            text=f"🏗 Построить {BUILDING_TITLES[key]}",
                            callback_data=f"fbuild:{key}",
                        )
                    ]
                )
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="faction:group")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(F.text == "🛰 События")
async def show_events(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    overview = build_events_overview(get_storage())
    await message.answer(overview)


@router.message(F.text == "👥 Группировка")
async def show_faction_group(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    if await reject_if_busy(message, player.telegram_id):
        return
    if not player_ready(player):
        await message.answer("Сначала выбери группировку.")
        return
    text = build_faction_group_overview(get_storage(), player.telegram_id)
    await message.answer(text, reply_markup=_faction_group_keyboard_for(player.telegram_id))


@router.message(F.text.in_({"🏦 Барахолка", "🏦 Экономика"}))
async def show_economy(message: Message) -> None:
    player = ensure_character(message)
    if player is None:
        await message.answer("Сначала создай персонажа через /start.")
        return
    if await reject_if_dead(message, player):
        return
    if await reject_if_busy(message, player.telegram_id):
        return
    if not player_ready(player):
        await message.answer("Сначала выбери группировку.")
        return
    text = build_economy_overview(get_storage(), player.telegram_id)
    await message.answer(text, reply_markup=economy_keyboard())


@router.callback_query(F.data.startswith("eco:warehouse:deposit:"))
async def warehouse_deposit_callback(callback: CallbackQuery, state: FSMContext) -> None:
    item_key = (callback.data or "").split(":", maxsplit=3)[3]
    if item_key not in WAREHOUSE_CUSTOM_ITEM_KEYS:
        await callback.answer("Неизвестный предмет для склада.", show_alert=True)
        return
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or player.faction is None:
        await callback.answer("Сначала выбери группировку.", show_alert=True)
        return
    label = ITEM_LABELS.get(item_key, item_key)
    await state.set_state(Registration.warehouse_deposit_custom)
    await state.update_data(warehouse_item_key=item_key)
    if callback.message is not None:
        await callback.message.answer(
            f"Сколько «{label}» сдать на склад?\n"
            f"Введи целое число от {WAREHOUSE_CUSTOM_MIN} до {WAREHOUSE_CUSTOM_MAX}."
            f"{FSM_CANCEL_HINT}"
        )
    await callback.answer()


@router.callback_query(F.data.startswith("eco:warehouse:withdraw:"))
async def warehouse_withdraw_callback(callback: CallbackQuery, state: FSMContext) -> None:
    item_key = (callback.data or "").split(":", maxsplit=3)[3]
    if item_key not in WAREHOUSE_CUSTOM_ITEM_KEYS:
        await callback.answer("Неизвестный предмет для склада.", show_alert=True)
        return
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or player.faction is None:
        await callback.answer("Сначала выбери группировку.", show_alert=True)
        return
    if not can_withdraw_faction_warehouse(storage, player):
        await callback.answer(
            "Забирать со склада можно с 5 ранга (или лидеру группировки).",
            show_alert=True,
        )
        return
    label = ITEM_LABELS.get(item_key, item_key)
    await state.set_state(Registration.warehouse_withdraw_custom)
    await state.update_data(warehouse_item_key=item_key)
    if callback.message is not None:
        await callback.message.answer(
            f"Сколько «{label}» забрать со склада?\n"
            f"Введи целое число от {WAREHOUSE_CUSTOM_MIN} до {WAREHOUSE_CUSTOM_MAX}."
            f"{FSM_CANCEL_HINT}"
        )
    await callback.answer()


@router.callback_query(F.data.startswith("faction:garage:deposit:"))
async def faction_garage_deposit_callback(callback: CallbackQuery) -> None:
    kind = (callback.data or "").split(":", maxsplit=3)[3]
    storage = get_storage()
    if kind == "niva":
        result = garage_deposit_niva(storage, callback.from_user.id)
    elif kind == "truck":
        result = garage_deposit_truck(storage, callback.from_user.id)
    elif kind in ("gasoline", "diesel"):
        result = garage_deposit_fuel(storage, callback.from_user.id, kind)
    else:
        result = ActionResult(False, "Неизвестный тип сдачи в гараж.")
    await reply_action_result(callback, result.text)


@router.callback_query(F.data.startswith("faction:garage:withdraw:"))
async def faction_garage_withdraw_callback(callback: CallbackQuery) -> None:
    kind = (callback.data or "").split(":", maxsplit=3)[3]
    storage = get_storage()
    if kind == "niva":
        result = garage_withdraw_niva(storage, callback.from_user.id)
    elif kind == "truck":
        result = garage_withdraw_truck(storage, callback.from_user.id)
    elif kind in ("gasoline", "diesel"):
        result = garage_withdraw_fuel(storage, callback.from_user.id, kind)
    else:
        result = ActionResult(False, "Неизвестный тип выдачи из гаража.")
    await reply_action_result(callback, result.text)


@router.callback_query(F.data.startswith("faction:garage:request:"))
async def faction_garage_request_callback(callback: CallbackQuery) -> None:
    kind = (callback.data or "").split(":", maxsplit=3)[3]
    storage = get_storage()
    if kind not in ("niva", "truck"):
        await callback.answer("Неизвестный запрос.", show_alert=True)
        return
    result = request_garage_vehicle_rental(storage, callback.from_user.id, kind)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "faction:garage:requests:back")
async def faction_garage_requests_back_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    text = build_faction_group_overview(storage, callback.from_user.id)
    await edit_menu_message(callback, text, _faction_group_keyboard_for(callback.from_user.id))


@router.callback_query(F.data == "faction:garage:requests")
async def faction_garage_requests_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or player.faction is None:
        await callback.answer("Сначала выбери группировку.", show_alert=True)
        return
    if not can_withdraw_faction_warehouse(storage, player):
        await callback.answer("Запросы видят бойцы 5+ ранга.", show_alert=True)
        return
    requests = list_garage_rental_requests_for_faction(storage, player.faction)
    text = build_garage_rental_requests_overview(storage, callback.from_user.id)
    keyboard = garage_rental_requests_keyboard(requests) if requests else _faction_group_keyboard_for(
        callback.from_user.id
    )
    await edit_menu_message(callback, text, keyboard)


@router.callback_query(F.data.startswith("faction:garage:approve:"))
async def faction_garage_approve_callback(callback: CallbackQuery) -> None:
    request_id = (callback.data or "").split(":", maxsplit=3)[3]
    storage = get_storage()
    result = approve_garage_rental_request(storage, callback.from_user.id, request_id)
    await reply_action_result(callback, result.text)
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is not None and player.faction:
        requests = list_garage_rental_requests_for_faction(storage, player.faction)
        text = build_garage_rental_requests_overview(storage, callback.from_user.id)
        keyboard = garage_rental_requests_keyboard(requests) if requests else _faction_group_keyboard_for(
            callback.from_user.id
        )
        try:
            await edit_menu_message(callback, text, keyboard, answer_callback=False)
        except TelegramBadRequest:
            pass


@router.callback_query(F.data.startswith("faction:garage:deny:"))
async def faction_garage_deny_callback(callback: CallbackQuery) -> None:
    request_id = (callback.data or "").split(":", maxsplit=3)[3]
    storage = get_storage()
    result = deny_garage_rental_request(storage, callback.from_user.id, request_id)
    await reply_action_result(callback, result.text)
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is not None and player.faction:
        requests = list_garage_rental_requests_for_faction(storage, player.faction)
        text = build_garage_rental_requests_overview(storage, callback.from_user.id)
        keyboard = garage_rental_requests_keyboard(requests) if requests else _faction_group_keyboard_for(
            callback.from_user.id
        )
        try:
            await edit_menu_message(callback, text, keyboard, answer_callback=False)
        except TelegramBadRequest:
            pass


def _parse_warehouse_custom_amount(raw: str) -> int | None:
    cleaned = (raw or "").strip().replace(" ", "").replace("_", "")
    try:
        amount = int(cleaned)
    except ValueError:
        return None
    if amount < WAREHOUSE_CUSTOM_MIN or amount > WAREHOUSE_CUSTOM_MAX:
        return None
    return amount


@router.message(Registration.warehouse_deposit_custom)
async def process_warehouse_deposit_custom(message: Message, state: FSMContext) -> None:
    if await abort_fsm_if_nav(message, state):
        return
    player = ensure_character(message)
    if player is None:
        await state.clear()
        await message.answer("Сначала создай персонажа через /start.")
        return
    if player.faction is None:
        await state.clear()
        await message.answer("Сначала выбери группировку.")
        return
    data = await state.get_data()
    item_key = str(data.get("warehouse_item_key") or "")
    if item_key not in WAREHOUSE_CUSTOM_ITEM_KEYS:
        await state.clear()
        await message.answer("Неизвестный предмет. Начни снова из меню группировки.")
        return
    amount = _parse_warehouse_custom_amount(message.text or "")
    if amount is None:
        await message.answer(
            f"Нужно целое число от {WAREHOUSE_CUSTOM_MIN} до {WAREHOUSE_CUSTOM_MAX}, например: 5"
        )
        return
    await state.clear()
    result = deposit_to_faction_warehouse(get_storage(), message.from_user.id, item_key, amount)
    await message.answer(action_result_text(message.from_user.id, result.text))


@router.message(Registration.warehouse_withdraw_custom)
async def process_warehouse_withdraw_custom(message: Message, state: FSMContext) -> None:
    if await abort_fsm_if_nav(message, state):
        return
    player = ensure_character(message)
    if player is None:
        await state.clear()
        await message.answer("Сначала создай персонажа через /start.")
        return
    storage = get_storage()
    if player.faction is None or not can_withdraw_faction_warehouse(storage, player):
        await state.clear()
        await message.answer("Забирать со склада можно с 5 ранга (или лидеру группировки).")
        return
    data = await state.get_data()
    item_key = str(data.get("warehouse_item_key") or "")
    if item_key not in WAREHOUSE_CUSTOM_ITEM_KEYS:
        await state.clear()
        await message.answer("Неизвестный предмет. Начни снова из меню группировки.")
        return
    amount = _parse_warehouse_custom_amount(message.text or "")
    if amount is None:
        await message.answer(
            f"Нужно целое число от {WAREHOUSE_CUSTOM_MIN} до {WAREHOUSE_CUSTOM_MAX}, например: 5"
        )
        return
    await state.clear()
    result = withdraw_from_faction_warehouse(storage, message.from_user.id, item_key, amount)
    await message.answer(action_result_text(message.from_user.id, result.text))


@router.callback_query(F.data.startswith("eco:treasury:deposit:"))
async def treasury_deposit_callback(callback: CallbackQuery, state: FSMContext) -> None:
    raw_amount = (callback.data or "").split(":", maxsplit=3)[3]
    if raw_amount == "custom":
        storage = get_storage()
        player = storage.get_character(callback.from_user.id, refresh_energy=False)
        if player is None or player.faction is None:
            await callback.answer("Сначала выбери группировку.", show_alert=True)
            return
        await state.set_state(Registration.treasury_deposit_custom)
        if callback.message is not None:
            await callback.message.answer(
                "Введи сумму для внесения в казну (целое число RU).\n"
                f"Допустимо: от {TREASURY_CUSTOM_MIN_RU} до {TREASURY_CUSTOM_MAX_RU}."
                f"{FSM_CANCEL_HINT}"
            )
        await callback.answer()
        return
    try:
        amount = int(raw_amount)
    except ValueError:
        await callback.answer("Некорректная сумма.", show_alert=True)
        return
    result = deposit_to_faction_treasury(get_storage(), callback.from_user.id, amount)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data.startswith("eco:treasury:withdraw:"))
async def treasury_withdraw_callback(callback: CallbackQuery, state: FSMContext) -> None:
    raw_amount = (callback.data or "").split(":", maxsplit=3)[3]
    if raw_amount == "custom":
        storage = get_storage()
        player = storage.get_character(callback.from_user.id, refresh_energy=False)
        if player is None or player.faction is None:
            await callback.answer("Сначала выбери группировку.", show_alert=True)
            return
        if not can_withdraw_faction_treasury(storage, player):
            await callback.answer(
                "Снимать из казны может только лидер группировки.",
                show_alert=True,
            )
            return
        await state.set_state(Registration.treasury_withdraw_custom)
        if callback.message is not None:
            await callback.message.answer(
                "Введи сумму для снятия из казны (целое число RU).\n"
                f"Допустимо: от {TREASURY_CUSTOM_MIN_RU} до {TREASURY_CUSTOM_MAX_RU}."
                f"{FSM_CANCEL_HINT}"
            )
        await callback.answer()
        return
    try:
        amount = int(raw_amount)
    except ValueError:
        await callback.answer("Некорректная сумма.", show_alert=True)
        return
    result = withdraw_from_faction_treasury(get_storage(), callback.from_user.id, amount)
    await reply_action_result(callback, result.text)


def _parse_treasury_custom_amount(raw: str) -> int | None:
    cleaned = (raw or "").strip().replace(" ", "").replace("_", "")
    try:
        amount = int(cleaned)
    except ValueError:
        return None
    if amount < TREASURY_CUSTOM_MIN_RU or amount > TREASURY_CUSTOM_MAX_RU:
        return None
    return amount


@router.message(Registration.treasury_deposit_custom)
async def process_treasury_deposit_custom(message: Message, state: FSMContext) -> None:
    if await abort_fsm_if_nav(message, state):
        return
    player = ensure_character(message)
    if player is None:
        await state.clear()
        await message.answer("Сначала создай персонажа через /start.")
        return
    if player.faction is None:
        await state.clear()
        await message.answer("Сначала выбери группировку.")
        return
    amount = _parse_treasury_custom_amount(message.text or "")
    if amount is None:
        await message.answer(
            f"Нужно целое число от {TREASURY_CUSTOM_MIN_RU} до {TREASURY_CUSTOM_MAX_RU}, например: 2500"
        )
        return
    await state.clear()
    result = deposit_to_faction_treasury(get_storage(), message.from_user.id, amount)
    await message.answer(action_result_text(message.from_user.id, result.text))


@router.message(Registration.treasury_withdraw_custom)
async def process_treasury_withdraw_custom(message: Message, state: FSMContext) -> None:
    if await abort_fsm_if_nav(message, state):
        return
    player = ensure_character(message)
    if player is None:
        await state.clear()
        await message.answer("Сначала создай персонажа через /start.")
        return
    storage = get_storage()
    if player.faction is None or not can_withdraw_faction_treasury(storage, player):
        await state.clear()
        await message.answer("Снимать из казны может только лидер группировки.")
        return
    amount = _parse_treasury_custom_amount(message.text or "")
    if amount is None:
        await message.answer(
            f"Нужно целое число от {TREASURY_CUSTOM_MIN_RU} до {TREASURY_CUSTOM_MAX_RU}, например: 2500"
        )
        return
    await state.clear()
    result = withdraw_from_faction_treasury(storage, message.from_user.id, amount)
    await message.answer(action_result_text(message.from_user.id, result.text))


@router.callback_query(F.data == "faction:goals")
async def faction_goals_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or not player.faction:
        await callback.answer("Сначала вступи в группировку.", show_alert=True)
        return
    try:
        from app.faction_goals import build_faction_goals_text

        text = build_faction_goals_text(storage, player.faction)
        await edit_menu_message(callback, text, _faction_group_keyboard_for(player.telegram_id))
        await callback.answer()
    except Exception:
        logger.exception("Faction goals callback failed for %s", callback.from_user.id)
        await safe_callback_answer(callback, "Ошибка целей недели. Попробуй ещё раз.", show_alert=True)


@router.callback_query(F.data == "faction:goals:claim")
async def faction_goals_claim_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or not player.faction:
        await callback.answer("Сначала вступи в группировку.", show_alert=True)
        return
    try:
        from app.faction_goals import try_claim_faction_goal_reward

        ok, note = try_claim_faction_goal_reward(storage, player.faction, player.telegram_id)
        await callback.answer(note, show_alert=True)
        if ok:
            overview = build_faction_group_overview(storage, player.telegram_id)
            await edit_menu_message(callback, overview, _faction_group_keyboard_for(player.telegram_id))
    except Exception:
        logger.exception("Faction goals claim callback failed for %s", callback.from_user.id)
        await safe_callback_answer(callback, "Ошибка бонуса недели. Попробуй ещё раз.", show_alert=True)


@router.callback_query(F.data == "faction:change")
async def faction_change_menu_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or not player.faction:
        await callback.answer("Сначала вступи в группировку.", show_alert=True)
        return
    from app.faction_change import build_faction_change_text

    text = build_faction_change_text(storage, player.telegram_id)
    await edit_menu_message(callback, text, faction_change_keyboard(player.faction))
    await callback.answer()


@router.callback_query(F.data.startswith("faction:change:"))
async def faction_change_confirm_callback(callback: CallbackQuery, bot: Bot) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Персонаж не найден.", show_alert=True)
        return
    parts = (callback.data or "").split(":", maxsplit=2)
    if len(parts) < 3:
        await callback.answer("Ошибка.", show_alert=True)
        return
    faction = parts[2]
    from app.faction_change import change_player_faction

    result = change_player_faction(storage, player.telegram_id, faction)
    await callback.answer(result.text[:200], show_alert=True)
    if result.ok:
        try:
            await bot.send_message(player.telegram_id, result.text, reply_markup=main_menu_keyboard())
        except Exception:
            pass
    overview = build_faction_group_overview(storage, player.telegram_id)
    await edit_menu_message(callback, overview, _faction_group_keyboard_for(player.telegram_id))


@router.callback_query(F.data == "faction:group")
async def faction_group_back_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Персонаж не найден.", show_alert=True)
        return
    text = build_faction_group_overview(storage, player.telegram_id)
    await edit_menu_message(callback, text, _faction_group_keyboard_for(player.telegram_id))
    await callback.answer()


@router.callback_query(F.data == "faction:menu:root")
@router.callback_query(F.data == "faction:warehouse:view")
@router.callback_query(F.data == "eco:warehouse:view")
async def faction_group_root_callback(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Персонаж не найден.", show_alert=True)
        return
    if not player_ready(player):
        await callback.answer("Сначала выбери группировку.", show_alert=True)
        return
    text = build_faction_group_overview(get_storage(), player.telegram_id)
    await edit_menu_message(callback, text, _faction_group_keyboard_for(player.telegram_id))


@router.callback_query(F.data == "eco:warehouse:menu:deposit")
async def warehouse_deposit_menu_callback(callback: CallbackQuery) -> None:
    from app.keyboards import warehouse_deposit_keyboard

    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or player.faction is None:
        await callback.answer("Сначала выбери группировку.", show_alert=True)
        return
    await edit_menu_message(callback, "Сдать на склад группировки (своё количество):", warehouse_deposit_keyboard())


@router.callback_query(F.data == "eco:warehouse:menu:withdraw")
async def warehouse_withdraw_menu_callback(callback: CallbackQuery) -> None:
    from app.keyboards import warehouse_withdraw_keyboard

    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or player.faction is None:
        await callback.answer("Сначала выбери группировку.", show_alert=True)
        return
    if not can_withdraw_faction_warehouse(storage, player):
        await callback.answer(
            "Забирать со склада можно с 5 ранга (или лидеру группировки).",
            show_alert=True,
        )
        return
    await edit_menu_message(callback, "Забрать со склада группировки (своё количество):", warehouse_withdraw_keyboard())


@router.callback_query(F.data == "eco:warehouse:menu:deposit:artifacts")
async def warehouse_deposit_artifacts_callback(callback: CallbackQuery) -> None:
    from app.keyboards import warehouse_artifacts_keyboard

    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or player.faction is None:
        await callback.answer("Сначала выбери группировку.", show_alert=True)
        return
    await edit_menu_message(
        callback, "Сдать артефакты на склад (своё количество):", warehouse_artifacts_keyboard(action="deposit")
    )


@router.callback_query(F.data == "eco:warehouse:menu:withdraw:artifacts")
async def warehouse_withdraw_artifacts_callback(callback: CallbackQuery) -> None:
    from app.keyboards import warehouse_artifacts_keyboard

    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or player.faction is None:
        await callback.answer("Сначала выбери группировку.", show_alert=True)
        return
    if not can_withdraw_faction_warehouse(storage, player):
        await callback.answer(
            "Забирать со склада можно с 5 ранга (или лидеру группировки).",
            show_alert=True,
        )
        return
    await edit_menu_message(
        callback, "Забрать артефакты со склада (своё количество):", warehouse_artifacts_keyboard(action="withdraw")
    )


@router.callback_query(F.data == "faction:upgrades:menu")
async def faction_upgrades_menu_callback(callback: CallbackQuery) -> None:
    from app.keyboards import faction_upgrades_keyboard

    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Персонаж не найден.", show_alert=True)
        return
    if not player_ready(player):
        await callback.answer("Сначала выбери группировку.", show_alert=True)
        return
    if storage.get_faction_leader_id(player.faction) != callback.from_user.id:
        await callback.answer("Улучшения базы доступны только лидеру группировки.", show_alert=True)
        return
    await edit_menu_message(
        callback,
        "🏗 Улучшения базы: выбери направление.",
        faction_upgrades_keyboard(faction=player.faction),
    )


@router.callback_query(F.data == "faction:base:fortify")
async def faction_base_fortify_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Персонаж не найден.", show_alert=True)
        return
    if not player_ready(player):
        await callback.answer("Сначала выбери группировку.", show_alert=True)
        return
    result = upgrade_faction_base(storage, callback.from_user.id)
    overview = build_faction_group_overview(storage, player.telegram_id)
    await edit_menu_message(
        callback,
        f"{result.text}\n\n{overview}",
        _faction_group_keyboard_for(player.telegram_id),
    )


@router.callback_query(F.data == "faction:bots:upgrade")
async def faction_bots_upgrade_callback(callback: CallbackQuery) -> None:
    from app.faction_bots import upgrade_faction_bots

    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Персонаж не найден.", show_alert=True)
        return
    try:
        result = upgrade_faction_bots(storage, callback.from_user.id)
        overview = build_faction_group_overview(storage, player.telegram_id)
        await edit_menu_message(
            callback,
            f"{result.text}\n\n{overview}",
            _faction_group_keyboard_for(player.telegram_id),
        )
    except Exception:
        logger.exception("Faction bots upgrade callback failed for %s", callback.from_user.id)
        await safe_callback_answer(callback, "Ошибка улучшения ботов. Попробуй ещё раз.", show_alert=True)


@router.callback_query(F.data == "faction:bots:count")
async def faction_bots_count_callback(callback: CallbackQuery) -> None:
    from app.faction_bots import upgrade_faction_bot_count

    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Персонаж не найден.", show_alert=True)
        return
    try:
        result = upgrade_faction_bot_count(storage, callback.from_user.id)
        overview = build_faction_group_overview(storage, player.telegram_id)
        await edit_menu_message(
            callback,
            f"{result.text}\n\n{overview}",
            _faction_group_keyboard_for(player.telegram_id),
        )
    except Exception:
        logger.exception("Faction bots count callback failed for %s", callback.from_user.id)
        await safe_callback_answer(callback, "Ошибка набора ботов. Попробуй ещё раз.", show_alert=True)


@router.callback_query(F.data == "faction:buildings:menu")
async def faction_buildings_menu_callback(callback: CallbackQuery) -> None:
    """Меню построек базы группировки (доступно только лидеру)."""
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Персонаж не найден.", show_alert=True)
        return
    if not player_ready(player):
        await callback.answer("Сначала выбери группировку.", show_alert=True)
        return
    if storage.get_faction_leader_id(player.faction) != callback.from_user.id:
        await callback.answer("Меню построек доступно только лидеру группировки.", show_alert=True)
        return
    from app.faction_buildings import faction_buildings_status_text

    text = faction_buildings_status_text(storage, player.faction)
    await edit_menu_message(callback, text, _faction_buildings_keyboard(storage, player.faction))


@router.callback_query(F.data.startswith("fbuild:"))
async def faction_building_build_callback(callback: CallbackQuery) -> None:
    """Постройка здания на базе группировки лидером (fbuild:<key>)."""
    key = (callback.data or "").removeprefix("fbuild:")
    storage = get_storage()
    try:
        from app.faction_buildings import (
            BUILDING_KEYS,
            build_building,
            faction_buildings_status_text,
        )

        if key not in BUILDING_KEYS:
            await callback.answer("Неизвестная постройка.", show_alert=True)
            return
        result = build_building(storage, callback.from_user.id, key)
        await reply_action_result(callback, result.text, short_ack="Постройка")
        player = storage.get_character(callback.from_user.id, refresh_energy=False)
        status = faction_buildings_status_text(storage, player.faction if player else None)
        is_leader = bool(
            player
            and player.faction
            and storage.get_faction_leader_id(player.faction) == callback.from_user.id
        )
        keyboard = _faction_buildings_keyboard(storage, player.faction) if is_leader else None
        await edit_menu_message(callback, status, keyboard)
    except Exception:
        logger.exception("Faction building build failed for user %s", callback.from_user.id)
        await safe_callback_answer(callback)


@router.callback_query(F.data == "eco:menu:root")
async def economy_root_callback(callback: CallbackQuery) -> None:
    player = get_storage().get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Персонаж не найден.", show_alert=True)
        return
    if not player_ready(player):
        await callback.answer("Сначала выбери группировку.", show_alert=True)
        return
    text = build_economy_overview(get_storage(), player.telegram_id)
    await edit_menu_message(callback, text, economy_keyboard())


@router.callback_query(F.data == "rank:leader:info")
async def rank_leader_info_callback(callback: CallbackQuery) -> None:
    await callback.answer("Лидеру нельзя назначить звание самому себе.", show_alert=True)


@router.callback_query(F.data == "rank:menu")
async def faction_ranks_menu_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or player.faction is None:
        await callback.answer("Сначала выбери группировку.", show_alert=True)
        return
    if storage.get_faction_leader_id(player.faction) != player.telegram_id:
        await callback.answer("Назначать звания может только лидер.", show_alert=True)
        return
    members = storage.list_faction_members(player.faction)
    text = build_faction_ranks_overview(storage, player.telegram_id)
    await edit_menu_message(
        callback,
        text,
        faction_ranks_members_keyboard(members, leader_id=player.telegram_id),
    )


@router.callback_query(F.data.startswith("rank:member:"))
async def faction_rank_member_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or player.faction is None:
        await callback.answer("Сначала выбери группировку.", show_alert=True)
        return
    if storage.get_faction_leader_id(player.faction) != player.telegram_id:
        await callback.answer("Назначать звания может только лидер.", show_alert=True)
        return
    raw_id = (callback.data or "").split(":", maxsplit=2)[2]
    try:
        target_id = int(raw_id)
    except ValueError:
        await callback.answer("Некорректный игрок.", show_alert=True)
        return
    text = build_faction_member_rank_pick_text(storage, player.telegram_id, target_id)
    ranks = [(rank.key, f"{rank.level}) {rank.title}") for rank in ranks_for_faction(player.faction)]
    await edit_menu_message(callback, text, faction_rank_pick_keyboard(target_id, ranks))


@router.callback_query(F.data.startswith("rank:set:"))
async def faction_rank_set_callback(callback: CallbackQuery, bot: Bot) -> None:
    storage = get_storage()
    parts = (callback.data or "").split(":", maxsplit=3)
    if len(parts) != 4:
        await callback.answer("Некорректные данные.", show_alert=True)
        return
    try:
        target_id = int(parts[2])
    except ValueError:
        await callback.answer("Некорректный игрок.", show_alert=True)
        return
    rank_key = parts[3]
    result = assign_faction_rank(storage, callback.from_user.id, target_id, rank_key)
    if not result.ok:
        await callback.answer(result.text, show_alert=True)
        return
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None or player.faction is None:
        await reply_action_result(callback, result.text)
        return
    members = storage.list_faction_members(player.faction)
    overview = build_faction_ranks_overview(storage, player.telegram_id)
    await edit_menu_message(
        callback,
        f"{result.text}\n\n{overview}",
        faction_ranks_members_keyboard(members, leader_id=player.telegram_id),
    )
    await apply_action_notifies(bot, result)


@router.callback_query(F.data.startswith("eco:auction:create:"))
async def auction_create_callback(callback: CallbackQuery) -> None:
    parts = (callback.data or "").split(":", maxsplit=3)
    if len(parts) < 4:
        await callback.answer("Некорректный лот.", show_alert=True)
        return
    lot_key = parts[3]
    result = create_faction_auction(get_storage(), callback.from_user.id, lot_key)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data.startswith("eco:market:create:"))
async def market_create_callback(callback: CallbackQuery, state: FSMContext) -> None:
    parts = (callback.data or "").split(":", maxsplit=3)
    if len(parts) < 4:
        await callback.answer("Некорректный предмет.", show_alert=True)
        return
    item_key = parts[3]
    if item_key == "choose":
        await state.clear()
        storage = get_storage()
        player = storage.get_character(callback.from_user.id, refresh_energy=False)
        if player is None:
            await callback.answer("Сначала создай персонажа.", show_alert=True)
            return
        options = list_sellable_market_equipment(storage, callback.from_user.id)
        if not options:
            await callback.answer("В инвентаре нет оружия или брони для выставления на рынок.", show_alert=True)
            return
        await edit_menu_message(
            callback,
            "Выбери предмет из инвентаря для выставления на рынок:",
            market_create_select_keyboard(options),
        )
        return
    await state.set_state(Registration.market_lot_price)
    await state.update_data(market_item_key=item_key)
    await edit_menu_message(
        callback,
        "Введи цену лота в RU (целое число больше 0).\n"
        "Пример: 800\n"
        "Комиссия рынка 25%: покупатель платит цену лота, продавец получает 75%.",
        economy_keyboard(),
    )


@router.message(Registration.market_lot_price)
async def process_market_lot_price(message: Message, state: FSMContext) -> None:
    if await abort_fsm_if_nav(message, state):
        return
    player = ensure_character(message)
    if player is None:
        await state.clear()
        await message.answer("Сначала создай персонажа через /start.")
        return

    raw_price = (message.text or "").strip().replace(" ", "")
    try:
        lot_price = int(raw_price)
    except ValueError:
        await message.answer("Цена должна быть целым числом, например: 800")
        return
    if lot_price <= 0:
        await message.answer("Цена должна быть больше нуля.")
        return

    data = await state.get_data()
    item_key = str(data.get("market_item_key", "")).strip()
    if not item_key:
        await state.clear()
        await message.answer("Не удалось определить предмет для лота. Попробуй снова через Барахолку.")
        return

    result = create_market_lot(get_storage(), message.from_user.id, item_key, 1, price=lot_price)
    await state.clear()
    await message.answer(action_result_text(message.from_user.id, result.text))



@router.callback_query(F.data == "eco:market:list")
async def market_list_callback(callback: CallbackQuery) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    text, lots = build_market_lots_overview(storage, callback.from_user.id, limit=12)
    menu_text = text if not lots else f"{text}\n\nВыбери лот для покупки:"
    await edit_menu_message(callback, menu_text, market_lots_keyboard(lots))


@router.callback_query(F.data.startswith("eco:market:buy:"))
async def market_buy_preview_callback(callback: CallbackQuery) -> None:
    lot_id = (callback.data or "").split(":", maxsplit=3)[3]
    try:
        auction_id = int(lot_id)
    except ValueError:
        await callback.answer("Некорректный ID лота.", show_alert=True)
        return
    result = preview_bazaar_lot(get_storage(), auction_id, market=True)
    if not result.ok:
        await reply_action_result(callback, result.text)
        return
    await edit_menu_message(
        callback,
        result.text,
        bazaar_confirm_buy_kb("market", auction_id, "eco:market:list"),
    )


@router.callback_query(F.data.startswith("eco:market:confirm:"))
async def market_buy_confirm_callback(callback: CallbackQuery, bot: Bot) -> None:
    lot_id = (callback.data or "").split(":", maxsplit=3)[3]
    try:
        auction_id = int(lot_id)
    except ValueError:
        await callback.answer("Некорректный ID лота.", show_alert=True)
        return
    result = buy_market_lot(get_storage(), callback.from_user.id, auction_id)
    await finish_callback_action(callback, result, bot)


@router.callback_query(F.data == "eco:market:cancel:mine")
async def market_cancel_mine_callback(callback: CallbackQuery) -> None:
    result = cancel_own_first_market_lot(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "eco:auction:buy:first")
async def auction_buy_first_callback(callback: CallbackQuery, bot: Bot) -> None:
    result = buy_first_faction_auction(get_storage(), callback.from_user.id)
    await finish_callback_action(callback, result, bot)


@router.callback_query(F.data == "eco:auction:cancel:mine")
async def auction_cancel_mine_callback(callback: CallbackQuery) -> None:
    result = cancel_own_first_auction(get_storage(), callback.from_user.id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "eco:auction:custom:choose")
async def auction_custom_choose_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    options = list_sellable_exchange_items(storage, callback.from_user.id)
    if not options:
        await callback.answer("В инвентаре нет подходящих предметов для своего лота на бирже.", show_alert=True)
        return
    await edit_menu_message(
        callback,
        "Выбери предмет из инвентаря для своего лота на бирже:",
        exchange_custom_select_keyboard(options),
    )


@router.callback_query(F.data.startswith("eco:auction:custom:"))
async def auction_custom_create_callback(callback: CallbackQuery, state: FSMContext) -> None:
    item_key = (callback.data or "").split(":", maxsplit=3)[3]
    await state.set_state(Registration.auction_lot_price)
    await state.update_data(auction_item_key=item_key)
    await edit_menu_message(
        callback,
        "Введи цену лота в RU (целое число больше 0).\n"
        "Пример: 500\n"
        f"Комиссия биржи {EXCHANGE_SELL_FEE_PERCENT}%: покупатель платит цену лота, продавец получает остаток.",
        economy_keyboard(),
    )


@router.message(Registration.auction_lot_price)
async def process_auction_lot_price(message: Message, state: FSMContext) -> None:
    if await abort_fsm_if_nav(message, state):
        return
    player = ensure_character(message)
    if player is None:
        await state.clear()
        await message.answer("Сначала создай персонажа через /start.")
        return

    raw_price = (message.text or "").strip().replace(" ", "")
    try:
        lot_price = int(raw_price)
    except ValueError:
        await message.answer("Цена должна быть целым числом, например: 500")
        return
    if lot_price <= 0:
        await message.answer("Цена должна быть больше нуля.")
        return

    data = await state.get_data()
    item_key = str(data.get("auction_item_key", "")).strip()
    if not item_key:
        await state.clear()
        await message.answer("Не удалось определить предмет для лота. Попробуй снова через Барахолку.")
        return

    result = create_custom_exchange_lot(get_storage(), message.from_user.id, item_key, 1, price=lot_price)
    await state.clear()
    await message.answer(action_result_text(message.from_user.id, result.text))


@router.callback_query(F.data == "eco:auction:list")
async def auction_list_callback(callback: CallbackQuery) -> None:
    await _render_exchange_lots_list(callback, category="all")


@router.callback_query(F.data.startswith("eco:auction:list:"))
async def auction_list_filtered_callback(callback: CallbackQuery) -> None:
    category = (callback.data or "").split(":", maxsplit=3)[3]
    await _render_exchange_lots_list(callback, category=category)


async def _render_exchange_lots_list(callback: CallbackQuery, *, category: str) -> None:
    storage = get_storage()
    player = storage.get_character(callback.from_user.id, refresh_energy=False)
    if player is None:
        await callback.answer("Сначала создай персонажа.", show_alert=True)
        return
    text, lots = build_exchange_lots_overview(storage, callback.from_user.id, limit=12, category=category)
    menu_text = text if not lots else f"{text}\n\nВыбери лот:"
    await edit_menu_message(callback, menu_text, exchange_lots_keyboard(lots, category=category))


@router.callback_query(F.data.startswith("eco:auction:buy:"))
async def auction_buy_preview_callback(callback: CallbackQuery) -> None:
    lot_id = (callback.data or "").split(":", maxsplit=3)[3]
    try:
        auction_id = int(lot_id)
    except ValueError:
        await callback.answer("Некорректный ID лота.", show_alert=True)
        return
    result = preview_bazaar_lot(get_storage(), auction_id, market=False)
    if not result.ok:
        await reply_action_result(callback, result.text)
        return
    await edit_menu_message(
        callback,
        result.text,
        bazaar_confirm_buy_kb("auction", auction_id, "eco:auction:list"),
    )


@router.callback_query(F.data.startswith("eco:auction:confirm:"))
async def auction_buy_confirm_callback(callback: CallbackQuery, bot: Bot) -> None:
    lot_id = (callback.data or "").split(":", maxsplit=3)[3]
    try:
        auction_id = int(lot_id)
    except ValueError:
        await callback.answer("Некорректный ID лота.", show_alert=True)
        return
    result = buy_exchange_lot(get_storage(), callback.from_user.id, auction_id)
    await finish_callback_action(callback, result, bot)


@router.callback_query(F.data.startswith("eco:auction:cancel:"))
async def auction_cancel_by_id_callback(callback: CallbackQuery) -> None:
    lot_id = (callback.data or "").split(":", maxsplit=3)[3]
    try:
        auction_id = int(lot_id)
    except ValueError:
        await callback.answer("Некорректный ID лота.", show_alert=True)
        return
    result = cancel_own_auction(get_storage(), callback.from_user.id, auction_id)
    await reply_action_result(callback, result.text)


@router.callback_query(F.data == "eco:smuggle:menu")
async def smuggle_menu_callback(callback: CallbackQuery) -> None:
    try:
        storage = get_storage()
        player = storage.get_character(callback.from_user.id, refresh_energy=False)
        if player is None:
            await callback.answer("Сначала создай персонажа", show_alert=True)
            return
        overview = build_smuggling_overview(storage, callback.from_user.id)
        active = get_active_smuggling(storage, callback.from_user.id)
        grid_active = get_smuggle_session(storage, callback.from_user.id) is not None
        destinations = list_smuggling_destinations(storage, callback.from_user.id)
        if callback.message is None:
            await callback.answer("Сообщение недоступно.", show_alert=True)
            return
        await callback.message.answer(
            overview,
            reply_markup=smuggling_keyboard(
                destinations,
                has_active=bool(active) or grid_active,
            ),
        )
        await callback.answer()
    except Exception:
        logger.exception("Smuggle menu callback failed for %s", callback.from_user.id)
        await safe_callback_answer(callback, "Ошибка меню контрабанды. /fixme", show_alert=True)


@router.callback_query(F.data == "eco:smuggle:status")
async def smuggle_status_callback(callback: CallbackQuery) -> None:
    try:
        overview = build_smuggling_overview(get_storage(), callback.from_user.id)
        if callback.message is None:
            await callback.answer(overview[:CALLBACK_ALERT_MAX_LEN], show_alert=True)
            return
        await callback.message.answer(overview)
        await callback.answer()
    except Exception:
        logger.exception("Smuggle status callback failed for %s", callback.from_user.id)
        await safe_callback_answer(callback, "Ошибка статуса рейса.", show_alert=True)


@router.callback_query(F.data == "eco:smuggle:abandon")
async def smuggle_abandon_callback(callback: CallbackQuery, bot: Bot) -> None:
    try:
        result = abandon_smuggling_run(get_storage(), callback.from_user.id)
        await reply_action_result(callback, result.text, bot=bot)
    except Exception:
        logger.exception("Smuggle abandon callback failed for %s", callback.from_user.id)
        await safe_callback_answer(callback, "Ошибка сброса груза. /fixme", show_alert=True)


@router.callback_query(F.data.startswith("eco:smuggle:to:"))
async def smuggle_to_callback(callback: CallbackQuery, bot: Bot) -> None:
    try:
        destination = (callback.data or "").removeprefix("eco:smuggle:to:").strip()
        if not destination:
            await callback.answer("Некорректная точка", show_alert=True)
            return
        result = start_smuggling_run(
            get_storage(),
            callback.from_user.id,
            destination,
            transport_mode=None,
        )
        if result.ok:
            payload = result.payload or {}
            image = payload.get("mission_image")
            if image and payload.get("mission_active"):
                await _send_or_edit_smuggle_frame(
                    callback,
                    image_bytes=image,
                    caption=str(payload.get("caption") or result.text),
                    note=result.text if payload.get("mission_started") else None,
                )
                return
            await safe_callback_answer(callback, "Рейс начат!")
            if callback.message is not None:
                await callback.message.answer(
                    action_result_text(callback.from_user.id, result.text)
                )
            else:
                await bot.send_message(
                    callback.from_user.id,
                    action_result_text(callback.from_user.id, result.text),
                )
            return
        await reply_action_result(callback, result.text, bot=bot)
    except Exception:
        logger.exception("Smuggle destination callback failed for %s", callback.from_user.id)
        await safe_callback_answer(callback, "Ошибка выбора точки.", show_alert=True)


@router.callback_query(F.data.startswith("eco:smuggle:go:"))
async def smuggle_go_callback(callback: CallbackQuery, bot: Bot) -> None:
    try:
        parts = (callback.data or "").split(":", maxsplit=4)
        if len(parts) < 5:
            await callback.answer("Некорректный рейс.", show_alert=True)
            return
        mode = parts[3]
        destination = parts[4]
        result = start_smuggling_run(
            get_storage(),
            callback.from_user.id,
            destination,
            transport_mode=mode,
        )
        if result.ok:
            payload = result.payload or {}
            image = payload.get("mission_image")
            if image and payload.get("mission_active"):
                await _send_or_edit_smuggle_frame(
                    callback,
                    image_bytes=image,
                    caption=str(payload.get("caption") or result.text),
                    note=result.text if payload.get("mission_started") else None,
                )
                return
            await safe_callback_answer(callback, "Рейс начат!")
            if callback.message is not None:
                await callback.message.answer(action_result_text(callback.from_user.id, result.text))
            else:
                await bot.send_message(callback.from_user.id, action_result_text(callback.from_user.id, result.text))
            return
        await reply_action_result(callback, result.text, bot=bot)
    except Exception:
        logger.exception("Smuggle start callback failed for %s", callback.from_user.id)
        await safe_callback_answer(callback, "Ошибка старта рейса. /fixme", show_alert=True)


@router.callback_query(F.data.in_({"eco:smuggle:coop", "eco:smuggle:run"}))
async def smuggle_legacy_menu_callback(callback: CallbackQuery) -> None:
    """Старые callback → меню контрабанды."""
    await smuggle_menu_callback(callback)


@router.message(F.chat.type.in_(GROUP_CHAT_TYPES), F.text.startswith("/"))
async def group_other_commands(message: Message, bot: Bot) -> None:
    await _send_group_bot_link(message, bot)


@router.message(F.chat.type == "private")
async def fallback(message: Message, bot: Bot) -> None:
    player = ensure_character(message)
    normalized_text = _normalize_info_trigger(message.text)
    if player is not None and normalized_text.endswith("информация"):
        await message.answer(_build_info_text(player))
        return
    dead = resolve_dead_player(get_storage(), message.from_user.id) if player is not None else None
    if dead is not None:
        await show_death_screen(message, dead, bot=bot)
        return
    if player is not None:
        await message.answer(
            "Команда не распознана. Используй кнопки меню.",
            reply_markup=main_menu_keyboard(),
        )
        return
    await message.answer(
        "Команда не распознана. Нажми /start или /menu.",
        reply_markup=main_menu_keyboard(),
    )


async def run_bot() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = load_settings()
    global storage, admin_ids
    admin_ids = settings.admin_ids
    if admin_ids:
        logger.info("Admin IDs configured: %s", ", ".join(str(i) for i in admin_ids))
    else:
        logger.warning("ADMIN_IDS not set — /всем and admin commands are disabled")
    storage = Storage(
        settings.db_path,
        snapshot_path=settings.snapshot_path,
        database_url=settings.database_url,
    )
    storage.init_db()
    storage.restore_from_snapshot_if_empty()
    try:
        from app.chat_medals import remember_group_chat
        from app.season_chat_titles import ZONE_COMMON_CHAT_ID, ZONE_FACTION_CHAT_IDS

        remember_group_chat(storage, ZONE_COMMON_CHAT_ID)
        for chat_id in ZONE_FACTION_CHAT_IDS.values():
            remember_group_chat(storage, chat_id)
    except Exception:
        logger.exception("Failed to seed zone group chats")
    try:
        synced = storage.backfill_all_gear_power()
        if synced:
            logger.info("Backfilled gear_power for %s characters", synced)
    except Exception:
        logger.exception("gear_power backfill failed")
    try:
        from app.game_logic import apply_pending_admin_faction_transfers

        for note in apply_pending_admin_faction_transfers(storage):
            logger.info("Admin faction transfer: %s", note)
    except Exception:
        logger.exception("Pending admin faction transfers failed")

    async def periodic_snapshot_sync() -> None:
        while True:
            await asyncio.sleep(SNAPSHOT_SYNC_SECONDS)
            try:
                get_storage().save_snapshot(force=True)
            except Exception:
                logger.exception("Periodic snapshot sync failed")

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    try:
        await setup_bot_commands(bot)
    except Exception:
        logger.exception("Failed to set bot commands")

    zone_tick_counter = {"n": 0}

    async def periodic_zone_systems() -> None:
        while True:
            await asyncio.sleep(POINTS_INCOME_TICK_SECONDS)
            zone_tick_counter["n"] += 1
            try:
                from app.ephemeral_messages import process_ephemeral_message_queue

                await process_ephemeral_message_queue(bot, get_storage())
            except Exception:
                logger.exception("Ephemeral message cleanup tick failed")
            try:
                apply_controlled_points_income(get_storage())
            except Exception:
                logger.exception("Points income tick failed")
            try:
                storage = get_storage()
                return_messages = process_due_garage_vehicle_rentals(storage)
                for message_text, faction in return_messages:
                    notify_ids: set[int] = set()
                    for user_id in storage.list_faction_member_ids(faction):
                        notify_ids.add(int(user_id))
                    for user_id in notify_ids:
                        if not is_notify_enabled(storage, user_id, "garage"):
                            continue
                        try:
                            await bot.send_message(user_id, message_text)
                        except Exception:
                            logger.debug("Failed garage rental return notify to %s", user_id)
            except Exception:
                logger.exception("Garage vehicle rental tick failed")
            try:
                storage = get_storage()
                message_text, notify_ids, killed_ids = process_emission_cycle(storage)
                if message_text:
                    for user_id in notify_ids:
                        if not is_notify_enabled(storage, user_id, "emission"):
                            continue
                        try:
                            await bot.send_message(user_id, message_text)
                        except Exception:
                            logger.debug("Failed emission notify to %s", user_id)
                for killed_id in killed_ids:
                    try:
                        killed_player = storage.get_character(killed_id, refresh_energy=False)
                        if killed_player is not None:
                            await _send_battle_death_notice(
                                bot,
                                killed_id,
                                killed_player,
                                cause="emission",
                            )
                    except Exception:
                        logger.debug("Failed emission death notice to %s", killed_id)
            except Exception:
                logger.exception("Emission cycle tick failed")
            try:
                message_text, notify_ids = process_zone_event_cycle(get_storage())
                if message_text:
                    for user_id in notify_ids:
                        try:
                            await bot.send_message(user_id, message_text)
                        except Exception:
                            logger.debug("Failed zone event notify to %s", user_id)
            except Exception:
                logger.exception("Zone event cycle tick failed")
            try:
                from app.mini_events import (
                    attach_help_call_message,
                    format_help_call_html,
                    format_help_thanks_html,
                    pop_help_call_message,
                    process_help_event_cycle,
                )
                from app.ephemeral_messages import (
                    delete_message_safe,
                    schedule_group_outcome_deletion,
                )
                from app.season_chat_titles import ZONE_COMMON_CHAT_ID

                payload = process_help_event_cycle(get_storage())
                if payload:
                    storage = get_storage()
                    text = payload.get("text") or ""
                    event = payload.get("event") or {}
                    html = (
                        format_help_call_html(event)
                        if payload.get("kind") == "call"
                        else format_help_thanks_html(text)
                    )
                    try:
                        if payload.get("kind") == "thanks":
                            call_ref = pop_help_call_message(storage)
                            if call_ref:
                                await delete_message_safe(bot, call_ref[0], call_ref[1])
                        sent = await bot.send_message(
                            ZONE_COMMON_CHAT_ID,
                            html,
                            parse_mode=ParseMode.HTML,
                        )
                        if payload.get("kind") == "call":
                            attach_help_call_message(storage, ZONE_COMMON_CHAT_ID, sent.message_id)
                            from app.zone_notifications import notify_help_event_started

                            await notify_help_event_started(bot, storage, event)
                        else:
                            schedule_group_outcome_deletion(
                                storage,
                                ZONE_COMMON_CHAT_ID,
                                sent.message_id,
                                kind="help_thanks",
                            )
                    except Exception:
                        logger.exception("Failed to post help event to common chat")
            except Exception:
                logger.exception("Help event cycle tick failed")
            try:
                from app.special_events import (
                    attach_special_call_message,
                    format_special_call_html,
                    format_special_resolve_html,
                    pop_special_call_message,
                    process_special_event_cycle,
                )
                from app.ephemeral_messages import (
                    delete_message_safe,
                    schedule_group_outcome_deletion,
                )
                from app.season_chat_titles import ZONE_COMMON_CHAT_ID

                special_payload = process_special_event_cycle(get_storage())
                if special_payload:
                    storage = get_storage()
                    event = special_payload.get("event") or {}
                    html = (
                        format_special_call_html(event)
                        if special_payload.get("kind") == "call"
                        else format_special_resolve_html(str(special_payload.get("text") or ""))
                    )
                    try:
                        from app.mutant_assets import special_event_call_photo

                        if special_payload.get("kind") == "resolve":
                            call_ref = pop_special_call_message(storage)
                            if call_ref:
                                await delete_message_safe(bot, call_ref[0], call_ref[1])
                        photo = (
                            special_event_call_photo(str(event.get("kind") or ""))
                            if special_payload.get("kind") == "call"
                            else None
                        )
                        if photo:
                            sent = await bot.send_photo(
                                ZONE_COMMON_CHAT_ID,
                                BufferedInputFile(photo, filename="giant.png"),
                                caption=html,
                                parse_mode=ParseMode.HTML,
                            )
                        else:
                            sent = await bot.send_message(
                                ZONE_COMMON_CHAT_ID,
                                html,
                                parse_mode=ParseMode.HTML,
                            )
                        if special_payload.get("kind") == "call":
                            attach_special_call_message(storage, ZONE_COMMON_CHAT_ID, sent.message_id)
                            from app.zone_notifications import notify_special_event_started

                            await notify_special_event_started(bot, storage, event)
                        else:
                            schedule_group_outcome_deletion(
                                storage,
                                ZONE_COMMON_CHAT_ID,
                                sent.message_id,
                                kind="special_resolve",
                            )
                    except Exception:
                        logger.exception("Failed to post special event to common chat")
            except Exception:
                logger.exception("Special event cycle tick failed")
            try:
                from app.monolith_war import (
                    format_monolith_war_resolve_html,
                    process_monolith_war_cycle,
                )

                mono_payload = process_monolith_war_cycle(get_storage())
                if mono_payload:
                    storage = get_storage()
                    text = str(mono_payload.get("text") or "")
                    for uid in mono_payload.get("notify_ids") or []:
                        try:
                            await bot.send_message(int(uid), text)
                        except Exception:
                            logger.debug("Failed monolith war resolve notify to %s", uid)
                    await _announce_monolith_to_common_chat(
                        bot, format_monolith_war_resolve_html(text)
                    )
                    if mono_payload.get("kind") == "tactical":
                        session = mono_payload.get("session")
                        if session is not None:
                            await _broadcast_cwar_session(
                                bot,
                                storage,
                                session,
                                note=text,
                            )
            except Exception:
                logger.exception("Monolith war cycle tick failed")
            try:
                season_message = process_rating_season(get_storage())
                if season_message:
                    for user_id in get_storage().list_player_ids():
                        try:
                            await bot.send_message(user_id, season_message)
                        except Exception:
                            logger.debug("Failed rating season notify to %s", user_id)
                try:
                    from app.season_chat_titles import apply_pending_season_chat_titles

                    title_notes = await apply_pending_season_chat_titles(bot, get_storage())
                    if title_notes:
                        logger.info("Season chat titles: %s", "; ".join(title_notes))
                        from app.chat_medals import reapply_all_chat_medals

                        medal_notes = await reapply_all_chat_medals(bot, get_storage())
                        if medal_notes:
                            logger.info("Chat medals reapplied: %s", "; ".join(medal_notes))
                except Exception:
                    logger.exception("Season chat title apply failed")
            except Exception:
                logger.exception("Rating season tick failed")
            try:
                from app.player_medals import refresh_exclusive_and_rotating_medals

                refresh_exclusive_and_rotating_medals(get_storage())
            except Exception:
                logger.exception("Player medals tick failed")
            if zone_tick_counter["n"] % TITLE_SYNC_EVERY_TICKS == 0:
                try:
                    from app.chat_medals import sync_all_chat_titles

                    title_notes = await sync_all_chat_titles(bot, get_storage())
                    if title_notes:
                        logger.info("Chat titles synced: %s", "; ".join(title_notes[:30]))
                except Exception:
                    logger.exception("Chat title sync tick failed")
            if zone_tick_counter["n"] % SURVIVAL_DEATH_CHECK_EVERY_TICKS == 0:
                try:
                    await _push_offline_survival_deaths(bot, get_storage())
                except Exception:
                    logger.exception("Offline survival death tick failed")
            if zone_tick_counter["n"] % OWNER_DAILY_RATING_EVERY_TICKS == 0:
                try:
                    from app.game_logic import process_owner_daily_rating_grants

                    for owner_id, amount in process_owner_daily_rating_grants(get_storage()):
                        try:
                            await bot.send_message(
                                owner_id,
                                f"⚡ Ежедневный бонус владельца: +{amount} рейтинга.",
                            )
                        except Exception:
                            logger.debug("Failed owner daily rating notify to %s", owner_id)
                except Exception:
                    logger.exception("Owner daily rating tick failed")

    async def periodic_travel_live_eta() -> None:
        """Каждую секунду правит сообщение «сколько осталось ехать»."""
        while True:
            await asyncio.sleep(TRAVEL_ETA_TICK_SECONDS)
            storage = get_storage()
            try:
                for user_id, _destination in process_due_travels(storage):
                    # Один раз: прибытие ("Прибыл в …") + энкаунтер/контрабанда — всё через
                    # action_result_text (иначе строка прибытия дублируется).
                    arrival_body = action_result_text(user_id, "")
                    try:
                        await upsert_travel_eta_message(bot, user_id, arrival_body)
                    except Exception:
                        logger.debug("Failed travel arrival ETA edit for %s", user_id)
                    await finish_travel_eta_message(storage, user_id)
            except Exception:
                logger.exception("Travel live arrival tick failed")
            try:
                for user_id, text in collect_travel_eta_notices(storage):
                    try:
                        # Без action_result_text — иначе каждую секунду дергаются сайд-эффекты.
                        show_n2o = can_use_n2o_during_travel(storage, user_id)
                        markup = travel_in_transit_keyboard(show_n2o_button=show_n2o)
                        await upsert_travel_eta_message(
                            bot,
                            user_id,
                            text,
                            reply_markup=markup,
                        )
                    except Exception:
                        logger.debug("Failed travel live ETA for %s", user_id)
            except Exception:
                logger.exception("Travel live ETA tick failed")

    async def periodic_tactical_turns() -> None:
        """Таймер ходов тактической дуэли и кооп-вылазки (~10 сек)."""
        tick = 0
        while True:
            await asyncio.sleep(1)
            tick += 1
            storage = get_storage()
            try:
                duel_updates: set[str] = set()
                duel_done_ids: set[str] = set()
                for pid, result in process_duel_turn_timeouts(storage):
                    payload = result.payload or {}
                    if payload.get("duel_done"):
                        did = str(payload.get("duel_id") or "")
                        if did and did in duel_done_ids:
                            continue
                        if did:
                            duel_done_ids.add(did)
                        await _notify_duel_finished(bot, result)
                        continue
                    session = get_duel_session_by_player(storage, pid)
                    if session and session.duel_id not in duel_updates:
                        duel_updates.add(session.duel_id)
                        await _broadcast_duel_session(bot, storage, session, note=result.text)
            except Exception:
                logger.exception("Duel timeout tick failed")
            try:
                coop_updates: set[str] = set()
                coop_done_ids: set[str] = set()
                for pid, result in process_coop_turn_timeouts(storage):
                    payload = result.payload or {}
                    if payload.get("coop_done"):
                        sid = str(payload.get("session_id") or "")
                        if sid and sid in coop_done_ids:
                            continue
                        if sid:
                            coop_done_ids.add(sid)
                        await _notify_coop_finished(bot, result)
                        continue
                    session = get_coop_session_by_player(storage, pid)
                    if session and session.session_id not in coop_updates:
                        coop_updates.add(session.session_id)
                        await _broadcast_coop_session(bot, storage, session, note=result.text)
            except Exception:
                logger.exception("Coop timeout tick failed")
            try:
                cwar_updates: set[str] = set()
                cwar_done_ids: set[str] = set()
                for pid, result in process_cwar_turn_timeouts(storage):
                    payload = result.payload or {}
                    if payload.get("cwar_done"):
                        sid = str(payload.get("session_id") or "")
                        if sid and sid in cwar_done_ids:
                            continue
                        if sid:
                            cwar_done_ids.add(sid)
                        await _notify_cwar_finished(bot, result)
                        continue
                    session = get_cwar_session_by_player(storage, pid)
                    if session and session.session_id not in cwar_updates:
                        cwar_updates.add(session.session_id)
                        await _broadcast_cwar_session(bot, storage, session, note=result.text)
            except Exception:
                logger.exception("Clan war timeout tick failed")
            try:
                rgrid_updates: set[str] = set()
                rgrid_done_ids: set[str] = set()
                for pid, result in process_rgrid_turn_timeouts(storage):
                    payload = result.payload or {}
                    if payload.get("rgrid_done"):
                        sid = str(payload.get("session_id") or "")
                        if sid and sid in rgrid_done_ids:
                            continue
                        if sid:
                            rgrid_done_ids.add(sid)
                        await _notify_rgrid_finished(bot, result)
                        continue
                    session = get_raid_grid_session_by_player(storage, pid)
                    if session and session.session_id not in rgrid_updates:
                        rgrid_updates.add(session.session_id)
                        await _broadcast_rgrid_session(bot, storage, session, note=result.text)
            except Exception:
                logger.exception("Raid grid timeout tick failed")
            try:
                ncap_done_ids: set[str] = set()
                ncap_updates: set[str] = set()
                for pid, result in process_ncap_turn_timeouts(storage):
                    payload = result.payload or {}
                    if payload.get("ncap_done"):
                        sid = payload.get("session_id")
                        if sid and sid in ncap_done_ids:
                            continue
                        if sid:
                            ncap_done_ids.add(str(sid))
                        await _notify_ncap_finished(bot, result)
                        continue
                    session = get_ncap_session(storage, pid)
                    if session and session.session_id not in ncap_updates:
                        ncap_updates.add(session.session_id)
                        await _broadcast_ncap_session(bot, storage, session, note=result.text)
            except Exception:
                logger.exception("Neutral capture timeout tick failed")
            try:
                for pid, result in process_arena_turn_timeouts(storage):
                    payload = result.payload or {}
                    if payload.get("arena_done"):
                        msg_id = payload.get("message_id")
                        if msg_id:
                            await _finalize_tactical_battle(bot, storage, {str(pid): int(msg_id)})
                        sent = await bot.send_message(pid, action_result_text(pid, result.text))
                        from app.ephemeral_messages import schedule_battle_message_deletion

                        schedule_battle_message_deletion(storage, pid, sent.message_id)
                        continue
                    session = get_arena_session(storage, pid)
                    if session:
                        await _broadcast_arena_session(bot, storage, session, note=result.text)
            except Exception:
                logger.exception("Arena timeout tick failed")
            if tick % 30 == 0:
                try:
                    for tid, result in process_smuggle_timeouts(storage):
                        try:
                            await bot.send_message(tid, action_result_text(tid, result.text))
                        except Exception:
                            logger.exception("Failed smuggle timeout notify to %s", tid)
                except Exception:
                    logger.exception("Smuggle timeout tick failed")
                try:
                    for tid, result in process_quest_timeouts(storage):
                        try:
                            await bot.send_message(tid, action_result_text(tid, result.text))
                        except Exception:
                            logger.exception("Failed quest timeout notify to %s", tid)
                except Exception:
                    logger.exception("Quest timeout tick failed")
                try:
                    for tid, result in process_hunt_timeouts(storage):
                        try:
                            await bot.send_message(tid, action_result_text(tid, result.text))
                        except Exception:
                            logger.exception("Failed hunt timeout notify to %s", tid)
                except Exception:
                    logger.exception("Hunt timeout tick failed")

    sync_task = asyncio.create_task(periodic_snapshot_sync())
    zone_task = asyncio.create_task(periodic_zone_systems())
    travel_eta_task = asyncio.create_task(periodic_travel_live_eta())
    tactical_task = asyncio.create_task(periodic_tactical_turns())
    dp = Dispatcher()
    dp.callback_query.outer_middleware(GroupChatMiddleware())
    dp.message.outer_middleware(GroupChatMiddleware())
    dp.callback_query.outer_middleware(PlayerActivityMiddleware())
    dp.message.outer_middleware(PlayerActivityMiddleware())
    dp.callback_query.outer_middleware(DeadPlayerCallbackMiddleware())
    dp.message.outer_middleware(DeadPlayerMenuMiddleware())
    dp.include_router(router)
    try:
        await dp.start_polling(
            bot,
            allowed_updates=[
                "message",
                "edited_message",
                "callback_query",
                "pre_checkout_query",
                "my_chat_member",
                "chat_member",
            ],
        )
    finally:
        sync_task.cancel()
        zone_task.cancel()
        travel_eta_task.cancel()
        tactical_task.cancel()
        for task in (sync_task, zone_task, travel_eta_task, tactical_task):
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception:
                logger.exception("Background task finished with error")
        try:
            get_storage().save_snapshot(force=True)
        except Exception:
            logger.exception("Final snapshot save failed during shutdown")


def main() -> None:
    asyncio.run(run_bot())


if __name__ == "__main__":
    main()
