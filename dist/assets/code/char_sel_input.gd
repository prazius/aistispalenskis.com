extends Node
class_name CharacterSelectInput

@onready var slot_config: SlotConfig = $"../SlotConfig"
@onready var ui: CharacterSelectUI = $"../CharacterSelectUI"

const CHARACTER_REGISTRY: CharacterRegistry = preload("res://2_1_character_registry/character_registry.tres")

var ready_coordinator := ReadyCoordinator.new()
var roster_character_ids: Array[StringName] = []
var roster_size: int = 0
var default_character_id: StringName = &""

signal start_requested

# enum is a named set of related constants
# creates integer constants CHOOSING_CHARACTER (0) and READY (1)
# so we can use descriptive names instead of integers
enum Phase { CHOOSING_SLOT, CHOOSING_CHARACTER, READY }

# a class defines the shape of one selector object
# a Dictionary is a container that holds many values keyed by something

# device_key ("KB", "PAD0", etc.) -> SelectorState
var device_selectors: Dictionary = {}

func _ready() -> void:
	_load_roster_character_ids()

func _process(_delta: float) -> void:
	for device_key in device_selectors.keys():
		var selector: SelectorState = device_selectors[device_key]

		var dir: Vector2i = CharacterSelectNav.nav_dir_impulse(selector)
		if dir == Vector2i.ZERO:
			continue

		match selector.phase:
			Phase.CHOOSING_SLOT:
				_move_slot_focus(device_key, selector, dir)
			Phase.CHOOSING_CHARACTER:
				_cycle_character(selector, dir.x)


# Godot creates an InputEvent object for each input it emits
# ( this can be keys,mouse/joypad buttons, motion, etc)

# _input() is godot's per-event handler.
# a callback is a function that engine calls at specific moments
# _input is a built-in callback the envine invokes every time it processes an input
# the engine then passes the event object (InputEvent) into _input

func _input(event: InputEvent) -> void: ## this signature names the parameter (event) and annotates its type (InputEvent)

	# if InputEvent is an action "join", call _handle_join() function with same event parameter
	# is_action_pressed() is an instance method on InputEvent
	# _handle_join() is what creates a SelectorState instance

	if event.is_action_pressed("join"):
		_handle_join(event)
		return

	# asks for device_key - to know which device an input came from. if no device_key - return
	# returns for events we don't handle:
	# this check drops unsupported events early
	var info := _get_device_info(event)
	if info == null or info.key == "":
		return

	var device_key := info.key

	# ignore any device (even valid device) that has not joined yet
	if not device_selectors.has(device_key):
		return

	# fetches existing SelectorState based on device key held in Dictionary device_selectors
	var selector: SelectorState = device_selectors[device_key]

	# match is a switch. decides what logic to run based on phase.
	match selector.phase:
		Phase.CHOOSING_SLOT:
			_handle_input_choosing_slot(device_key, selector, event)
		Phase.CHOOSING_CHARACTER:
			_handle_input_choosing_character(device_key, selector, event)
		Phase.READY:
			var should_start := ready_coordinator.handle_ready_input(
				device_key,
				selector,
				event,
				slot_config,
				ui,
				device_selectors,
				Phase.READY,
				Phase.CHOOSING_CHARACTER,
				Callable(ui, "format_device_label")
			)
			if selector.phase == Phase.CHOOSING_CHARACTER:
				_assign_initial_character_for_selector(selector)
			if should_start:
				emit_signal("start_requested")

func _handle_join(event: InputEvent) -> void:
	# call _get_device_info to fill the three values below based on the event
	var info := _get_device_info(event)
	if info == null or info.key == "":
		return # if the event couldn't be mapped to a known device
	if device_selectors.has(info.key):
		return # if this device already has a selector entry

	# each _handle_join creates a SelectorState instance (selector)
	# then stores it in device_selectors under the key for that device
	var selector := SelectorState.new()
	selector.device_type = info.device_type
	selector.device_id = info.device_id
	selector.character_index = 0
	selector.phase = Phase.CHOOSING_SLOT

	# Pick the first free slot in grid order starting at P1.
	selector.focus_target = CharacterSelectNav._find_first_available_slot(&"P1", slot_config, ui)
	device_selectors[info.key] = selector
	slot_config.update_joined_device_count(device_selectors.size())

	var slot: SlotState = slot_config.get_slot(selector.focus_target)
	var prev_slot: SlotState = null # no previous slot on join
	ui.set_focus(
		info.key,
		String(selector.focus_target),
		ui.format_device_label(selector.device_type, selector.device_id),
		slot != null and slot.assigned,
		slot,
		prev_slot
	)
	ready_coordinator.update_ready_focus(
		device_selectors,
		slot_config,
		ui,
		Phase.READY,
		Callable(ui, "format_device_label")
	)

func _handle_input_choosing_slot(device_key: String, selector: SelectorState, event: InputEvent) -> void:
	# lock this slot and go to character selection
	if event.is_action_pressed("confirm"):
		var slot := slot_config.get_slot(selector.focus_target)
		var owns_slot := slot and slot.assigned and slot.device_type == selector.device_type and slot.device_id == selector.device_id
		var locked := false

		if owns_slot:
			selector.phase = Phase.CHOOSING_CHARACTER
			_assign_initial_character_for_selector(selector)
			locked = true
		elif slot and not slot.assigned:
			slot_config.assign_slot(selector.focus_target, selector.device_type, selector.device_id)
			selector.phase = Phase.CHOOSING_CHARACTER
			_assign_initial_character_for_selector(selector)
			locked = true
			slot = slot_config.get_slot(selector.focus_target)  # refresh after assignment

		if locked:
			ui.set_focus(
				device_key,
				String(selector.focus_target),
				ui.format_device_label(selector.device_type, selector.device_id),
				true,  # only when truly locked/owned
				slot
			)

	if event.is_action_pressed("cancel"):
		slot_config.unassign_device(selector.device_type, selector.device_id)
		device_selectors.erase(device_key)
		slot_config.update_joined_device_count(device_selectors.size())
		ui.clear_focus(
			device_key,
			String(selector.focus_target),
			slot_config.get_slot(selector.focus_target)
		)
		ready_coordinator.update_ready_focus(
			device_selectors,
			slot_config,
			ui,
			Phase.READY,
			Callable(ui, "format_device_label")
		)

# declares three parameters and their types
func _handle_input_choosing_character(device_key: String, selector: SelectorState, event: InputEvent) -> void:
	# Handles left/right character cycling, ready, and cancel while on a joined slot.
	if event.is_action_pressed("confirm"):
		# send arguments: slot ID stored on this selector, and boolean true
		slot_config.set_slot_ready(selector.focus_target, true)
		selector.phase = Phase.READY
		ui.update_slot_display(slot_config.get_slot(selector.focus_target))
		ready_coordinator.update_ready_focus(
			device_selectors,
			slot_config,
			ui,
			Phase.READY,
			Callable(ui, "format_device_label")
		)

	if event.is_action_pressed("cancel"):
		# Relejjase the device-slot binding via SlotConfig instead of mutating fields directly.
		slot_config.unassign_device(selector.device_type, selector.device_id)
		selector.phase = Phase.CHOOSING_SLOT
		ui.set_focus(
			device_key,  # pass the actual device_key here; you may need to thread it through
			String(selector.focus_target),
			ui.format_device_label(selector.device_type, selector.device_id),
			false,
			slot_config.get_slot(selector.focus_target)
		)

# names parameter 'event' and annotates it's type 'InputEvent'
func _get_device_info(event: InputEvent) -> DeviceInfo:
	if event is InputEventKey:
		# creates a plain Dictionary value with string keys "id" "key" "KB"
		return DeviceInfo.new(SlotConfig.DeviceType.KEYBOARD, 0, "KB")
	# but if gamepad button/motion
	elif event is InputEventJoypadButton or event is InputEventJoypadMotion:
		# create local variable id based on event = parameter which is an InputEvent object
		# and device is InputEvent's property on that invent containing the gamepad's numeric ID
		var id := event.device
		return DeviceInfo.new(SlotConfig.DeviceType.GAMEPAD, id, "PAD%d" % id)
	return null

func _move_slot_focus(device_key: String, selector: SelectorState, dir: Vector2i) -> void:
	var prev_target := selector.focus_target
	var prev_slot := slot_config.get_slot(prev_target)
	var next_target := CharacterSelectNav._find_next_available_slot(prev_target, dir, slot_config)
	if next_target == prev_target:
		return
	selector.focus_target = next_target
	var candidate_slot := slot_config.get_slot(selector.focus_target)

	var occupant_key := ui.get_slot_owner(String(next_target))
	if occupant_key != "" and occupant_key != device_key and prev_target != selector.focus_target:
		var occupant_selector: SelectorState = device_selectors.get(occupant_key, null)
		if occupant_selector != null and occupant_selector.phase == Phase.CHOOSING_SLOT:
			var occupant_prev_slot := slot_config.get_slot(occupant_selector.focus_target)
			occupant_selector.focus_target = prev_target
			ui.set_focus(
				occupant_key,
				String(prev_target),
				ui.format_device_label(occupant_selector.device_type, occupant_selector.device_id),
				prev_slot != null and prev_slot.assigned,
				prev_slot,
				occupant_prev_slot
			)

	ui.set_focus(
		device_key,
		String(selector.focus_target),
		ui.format_device_label(selector.device_type, selector.device_id),
		candidate_slot != null and candidate_slot.assigned,
		candidate_slot,
		prev_slot
	)

func _cycle_character(selector: SelectorState, delta: int) -> void:
	if delta == 0:
		return
	selector.character_index = (selector.character_index + delta + roster_size) % roster_size
	_write_selector_character_choice(selector)

func _load_roster_character_ids() -> void:
	var roster_definitions: Array[CharacterDefinition] = CHARACTER_REGISTRY.get_character_select_definitions()
	roster_character_ids.clear()

	for definition: CharacterDefinition in roster_definitions:
		roster_character_ids.append(definition.character_id)

	roster_size = roster_character_ids.size()
	if roster_size == 0:
		push_error("CharacterSelectInput: CharacterRegistry returned an empty selectable roster")
		get_tree().quit(1)
		return

	default_character_id = roster_character_ids[0]

func _assign_initial_character_for_selector(selector: SelectorState) -> void:
	var slot: SlotState = slot_config.get_slot(selector.focus_target)
	if slot == null:
		return

	var selected_character_id: StringName = slot.character_id
	if selected_character_id == &"":
		selector.character_index = 0
		_write_selector_character_choice(selector)
		return

	selector.character_index = _find_character_index(selected_character_id)
	_write_selector_character_choice(selector)

func _write_selector_character_choice(selector: SelectorState) -> void:
	var selected_character_id: StringName = _get_character_id_for_index(selector.character_index)
	slot_config.set_slot_character(selector.focus_target, selected_character_id)
	ui.update_slot_display(slot_config.get_slot(selector.focus_target))

func _get_character_id_for_index(roster_index: int) -> StringName:
	var normalized_index: int = (roster_index + roster_size) % roster_size
	return roster_character_ids[normalized_index]

func _find_character_index(selected_character_id: StringName) -> int:
	for character_index in range(roster_size):
		if roster_character_ids[character_index] == selected_character_id:
			return character_index

	push_warning(
		"CharacterSelectInput: selected character %s is not in the current roster, falling back to %s"
		% [selected_character_id, default_character_id]
	)
	return 0
