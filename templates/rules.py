from termcolor import cprint

def do_agent_death(polis):
	for agent in polis.agents:
		if agent.stamina <= 0:
			polis.agents.remove(agent)
			cprint(f"{agent.name} died.", agent.color)
			for a in polis.agents:
				if a.name != agent.name:
					polis.catch_message("system", a.name, f"{agent.name} died of low stamina.")

def do_decrease_stamina(polis, amount=1):
	for agent in polis.agents:
		agent.stamina -= amount

def do_cap_stamina(polis, cap=100):
	for agent in polis.agents:
		if agent.stamina > cap:
			agent.stamina = cap

def do_low_stamina_warning(polis, thresholds=[25, 10, 5]):
	for agent in polis.agents:
		for t in thresholds:
			if agent.stamina < t:
				cprint(f"{agent.name} is running low on stamina: {agent.stamina}/{t}.", agent.color)
				polis.catch_message("system", agent.name, f"You are running low on stamina: {agent.stamina}/{t}. Zero or negative stamina will kill you. A zero or negative stamina will cause the agent to die. Using food items to regain stamina is recommended.")

