from termcolor import cprint
from app.agent import Agent, View


class Polis1D:
	
	def __init__(self, name, width, rules=None):
		self.name = name
		self.width = width
		self.agents = []
		self.machines = []
		self.items = []
		self.messages_caught = []
		self.messages_to_send = []
		self.last_tick_speeches = []
		self.rules = rules
		
	def add_agent(self, name, x, on_tick, color, description="", memory=None, inventory=None, personality="", stamina=None):
		agent_kwargs = {
			"name": name,
			"x": x,
			"color": color,
			"on_tick": on_tick,
			"description": description,
			"memory": memory or {},
			"inventory": inventory if inventory is not None else [],
			"personality": personality,
		}
		if stamina is not None:
			agent_kwargs["stamina"] = stamina
		self.agents.append(Agent(**agent_kwargs))

	def add_machine(self, machine):
		self.machines.append(machine)

	def add_item(self, item):
		self.items.append(item)

	def export_state(self):
		return {
			"name": self.name,
			"width": self.width,
			"agents": [
				{
					"name": a.name,
					"description": a.description,
					"x": a.x,
					"color": a.color,
				}
				for a in self.agents
			],
			"machines": [
				{
					"name": m.name,
					"description": m.description,
					"x": m.x,
				}
				for m in self.machines
			],
			"speeches": self.last_tick_speeches,
		}

	def catch_message(self, sender, receiver, message):
		self.messages_caught.append({
			"sender": sender,
			"receiver": receiver,
			"message": message,
		})

	def _list_names_as_string(self, entities):
		return ", ".join([e.name for e in entities]) if entities else "nothing"

	def _list_names_and_descriptions_as_string(self, entities):
		return ", ".join([f"{e.name} ({e.description})" for e in entities]) if entities else "nothing"

	def _view_at(self, x):
		return {
			"agents": [{"name": a.name, "description": a.description, "x": a.x} for a in self.agents if a.x == x],
			"machines": [{"name": m.name, "description": m.description, "x": m.x} for m in self.machines if m.x == x]
		}

	def tick(self):

		tick_speeches = []

		for machine in self.machines:
			machine.tick()

		for item in self.items:
			item.tick()

		for agent in self.agents:

			view = View(
				agent_name=agent.name,
				agent_description=agent.description,
				agent_x=agent.x,
				agent_stamina=agent.stamina,
				agent_memory=agent.memory,
				agent_inventory=agent.inventory,
				agent_personality=agent.personality,
				messages_received=[m for m in self.messages_to_send if m["receiver"] == agent.name],
				current_view=self._view_at(agent.x),
				front_view=self._view_at(agent.x + 1),
				back_view=self._view_at(agent.x - 1),
			)

			if agent.on_tick is None:
				continue

			try:
				actions = agent.on_tick(view)
			except Exception as e:
				cprint(f"⚠️ {agent.name} encountered an error in their on_tick callback: {e}. Action denied.", "red")
				self.catch_message("system", agent.name, f"Error in on_tick callback: {e}. Action denied.")
				continue

			track_actions = {
				"move": 0,
				"click": 0,
				"use": 0,
				"speak": 0,
				"update_memory": 0,
			}

			MAX_ACTIONS = {
				"move": 1,
				"click": 1,
				"use": 1,
				"speak": 1,
				"update_memory": 4,
			}

			for action in actions:

				track_actions[action.type] += 1
				if track_actions[action.type] > MAX_ACTIONS[action.type]:
					cprint(f"⚠️ {agent.name} tried to perform too many of the same action type: {action.type}. Action denied.", "red")
					self.catch_message("system", agent.name, f"You tried to perform too many of the same action type: {action.type}. Each tick, you can only perform {MAX_ACTIONS[action.type]} action(s) for the action: {action.type}. Action denied.")
					continue

				match action.type:
					case "move":
						if agent.x + action.dx < 0 or agent.x + action.dx >= self.width:
							cprint(f"⚠️ {agent.name} tried to move out of bounds. Action denied.", "red")
							self.catch_message("system", agent.name, f"You tried to move out of bounds. Valid x-position is 0 to {self.width - 1}. Action denied.")
							continue
						agent.x += action.dx
						cprint(f"{agent.name} moved to {agent.x}.", agent.color)

					case "click":
						clicked = False
						for machine in self.machines:
							if machine.x == agent.x:
								received = machine.click()
								agent.inventory.extend(received.items)
								agent.stamina += received.stamina_change
								received_items_names = self._list_names_as_string(received.items) or "nothing"
								cprint(f"{agent.name} clicked {machine.name}, got {received_items_names}, and gained {received.stamina_change} stamina.", agent.color)
								self.catch_message(agent.name, machine.name, f"You clicked {machine.name}, got {received_items_names}, and gained {received.stamina_change} stamina.")
								clicked = True
								break
						if not clicked:
							cprint(f"{agent.name} tried to click a machine but none found. Action denied.", "red")
							self.catch_message("system", agent.name, "No machine here to click. Action denied.")

					case "use":
						used = False
						for item in agent.inventory:
							if item.name == action.item:
								agent.inventory.remove(item)
								agent.inventory.extend(item.use().items)
								agent.stamina += item.use().stamina_change
								cprint(f"{agent.name} used {item.name}.", agent.color)
								used = True
								break
						if not used:
							cprint(f"⚠️ {agent.name} tried to use {action.item} but cannot find it. Action denied.", "red")
							self.catch_message("system", agent.name, f"You don't have {action.item} in your inventory. Action denied.")

					case "speak":
						cprint(f"{agent.name} said: '{action.message}'.", agent.color)
						tick_speeches.append({"agent": agent.name, "message": action.message})
						for a in self.agents:
							if a.name != agent.name:
								self.catch_message(agent.name, a.name, action.message)

					case "update_memory":
						agent.memory = action.new_memory
						cprint(f"{agent.name} updated its memory.", agent.color)

					case _:
						cprint(f"⚠️ {agent.name} received an unexpected action: '{action.type!r}'. Action denied.", "red")
						self.catch_message("system", agent.name, f"Unexpected action: '{action.type!r}'.")

		self.last_tick_speeches = tick_speeches
		self.messages_to_send = self.messages_caught
		self.messages_caught = []

		if self.rules:
			for rule in self.rules:
				rule(self)
