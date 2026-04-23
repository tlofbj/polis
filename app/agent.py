from dataclasses import dataclass, field


@dataclass
class Action:
	type: str
	dx: int = None			# For 'move'
	message: str = None		# For 'speak'
	new_memory: dict = None	# For 'update_memory'
	item: str = None		# For 'use'

@dataclass
class View:
	agent_name: str
	agent_description: str
	agent_x: int
	agent_stamina: int
	agent_memory: dict
	agent_inventory: list
	agent_personality: str
	messages_received: list
	current_view: dict
	front_view: dict
	back_view: dict

@dataclass
class Agent:
	name: str
	x: int
	color: str
	on_tick: callable = None
	memory: dict = field(default_factory=dict)
	inventory: list = field(default_factory=list)
	description: str = ""
	personality: str = ""
	stamina: int = 100
