from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command

from bot.legacy.game_handlers import (
    ScenarioWizard,
    cb_return_back_to_chat,
    cb_return_pick,
    cb_scenario_buy_preview,
    cb_scenario_confirm,
    cb_scenario_confirm_preview,
    cb_scenario_custom_create,
    cb_scenario_custom_edit_list,
    cb_scenario_custom_start,
    cb_scenario_custom_stub,
    cb_scenario_enter_name,
    cb_scenario_page,
    cb_scenario_select,
    cb_scenario_set_anon,
    cb_scenario_tab,
    cb_scenario_tab_noop,
    cb_scen_menu,
    cb_toggle_answers,
    cb_toggle_link,
    cb_wizard_back,
    cb_wizard_creativity,
    cb_wizard_edit_start,
    cb_wizard_exit,
    cb_wizard_finish_private,
    cb_wizard_media,
    cb_wizard_pick,
    cb_wizard_step,
    cmd_return,
    cmd_scenario,
    wizard_step_input,
)

router = Router()

router.message.register(cmd_scenario, Command("roles", ignore_case=True))
router.callback_query.register(cb_scenario_tab_noop, F.data == "scenario_tab_noop")
router.callback_query.register(cb_scen_menu, F.data == "scenario_menu")
router.callback_query.register(cb_toggle_link, F.data == "toggle_link")
router.callback_query.register(cb_toggle_answers, F.data == "toggle_answers")
router.callback_query.register(cb_scenario_page, F.data.startswith("scenario_page:"))
router.callback_query.register(cb_scenario_tab, F.data.startswith("scenario_tab:"))
router.callback_query.register(cb_scenario_custom_create, F.data == "scenario_custom_create")
router.callback_query.register(cb_scenario_custom_edit_list, F.data == "scenario_custom_edit_list")
router.callback_query.register(cb_wizard_edit_start, F.data.startswith("wizard_edit_start:"))
router.callback_query.register(cb_wizard_step, F.data.startswith("wizard_step_"))
router.callback_query.register(cb_wizard_finish_private, F.data == "wizard_finish:private")
router.callback_query.register(cb_wizard_creativity, F.data.startswith("wizard_creativity:"))
router.callback_query.register(cb_wizard_media, F.data.startswith("wizard_media:"))
router.callback_query.register(cb_scenario_custom_stub, F.data.startswith("scenario_custom_stub:"))
router.callback_query.register(cb_wizard_back, F.data == "wizard_back")
router.callback_query.register(cb_wizard_exit, F.data == "wizard_exit")
router.callback_query.register(cb_wizard_pick, F.data.startswith("wizard_pick:"))
router.message.register(wizard_step_input, ScenarioWizard.name)
router.message.register(wizard_step_input, ScenarioWizard.char_name)
router.message.register(wizard_step_input, ScenarioWizard.appearance)
router.message.register(wizard_step_input, ScenarioWizard.clothing)
router.message.register(wizard_step_input, ScenarioWizard.personality)
router.message.register(wizard_step_input, ScenarioWizard.bio)
router.message.register(wizard_step_input, ScenarioWizard.preferences)
router.message.register(wizard_step_input, ScenarioWizard.first_msg)
router.message.register(wizard_step_input, ScenarioWizard.player_actions)
router.message.register(wizard_step_input, ScenarioWizard.world)
router.message.register(wizard_step_input, ScenarioWizard.scene_desc)
router.message.register(wizard_step_input, ScenarioWizard.memory_fact)
router.message.register(wizard_step_input, ScenarioWizard.location)
router.message.register(wizard_step_input, ScenarioWizard.creativity)
router.message.register(wizard_step_input, ScenarioWizard.media)
router.message.register(wizard_step_input, ScenarioWizard.preview)
router.message.register(wizard_step_input, ScenarioWizard.privacy)
router.callback_query.register(cb_scenario_custom_start, F.data.startswith("scenario_custom_start:"))
router.callback_query.register(cb_scenario_select, F.data.startswith("scenario_select:"))
router.callback_query.register(cb_scenario_buy_preview, F.data.startswith("scenario_buy_preview:"))
router.callback_query.register(cb_scenario_confirm_preview, F.data.startswith("scenario_confirm:"))
router.callback_query.register(cb_scenario_confirm, F.data == "scenario:confirm")
router.callback_query.register(cb_scenario_set_anon, F.data == "scenario:set_anon")
router.callback_query.register(cb_scenario_enter_name, F.data == "scenario:enter_name")
router.message.register(cmd_return, Command("chats", ignore_case=True))
router.callback_query.register(cb_return_back_to_chat, F.data == "return_back_to_chat")
router.callback_query.register(cb_return_pick, F.data.startswith("return:"))
