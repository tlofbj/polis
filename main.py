import json
import re

from app.polis import Polis1D
from app.agent import Action
from app.utils.llm import ask
from app.utils.web import Demo
from templates.machines import LotteryMachine
from templates.rules import do_agent_death, do_decrease_stamina, do_cap_stamina, do_low_stamina_warning


def agent_act(view):
	name = view.agent_name
	my_pos = view.agent_x
	world_width = 32

	# ── Restore or bootstrap memory ──────────────────────────────────
	mem = view.agent_memory or None

	if not mem:
		personality = view.agent_personality or ask(
			f"In exactly two vivid sentences, define the personality and core values "
			f"of a character named {name} who just appeared at position {my_pos} in a "
			f"one-dimensional world (0–{world_width - 1}). Be specific and colorful.",
			temperature=0.9,
		)
		mem = {
			"tick": 0,
			"personality": personality.strip(),
			"home": my_pos,
			"mood": "curious",
			"goals": [
				"explore toward the center",
				"find and befriend others",
				"discover and use machines",
			],
			"relationships": {},
			"conversation": [],
			"event_log": [],
			"last_action": None,
			"pos_history": [my_pos],
			"known_machines": {},
			"inventory_log": [],
		}

	tick = mem["tick"]

	# ── Snapshot of THIS tick's observations ─────────────────────────
	now_agents_here = []
	now_agents_nearby = []
	now_machines_here = []
	now_machines_nearby = []
	now_events = []

	# ── Check last action outcome ────────────────────────────────────
	last_action = mem.get("last_action")
	if last_action:
		intended = last_action.get("intended_pos")
		if intended is not None and intended != my_pos:
			now_events.append(f"Move FAILED: intended pos {intended}, actually at {my_pos}")
			mem["event_log"].append({"t": tick, "e": "move_failed", "d": f"wanted {intended}, at {my_pos}"})

	# ── Perception: agents ───────────────────────────────────────────
	here_agents   = [a for a in view.current_view["agents"] if a["name"] != name]
	ahead_agents  = view.front_view["agents"]
	behind_agents = view.back_view["agents"]

	for a in here_agents:
		now_agents_here.append(a["name"])
	for a in ahead_agents + behind_agents:
		now_agents_nearby.append(a["name"])

	for a in here_agents + ahead_agents + behind_agents:
		other = a["name"]
		rel = mem["relationships"].setdefault(
			other, {"trust": 0.5, "familiarity": 0, "sentiment": "unknown", "first_seen": tick}
		)
		rel["familiarity"] += 1
		rel["last_seen"] = tick
		if a.get("description"):
			rel["description"] = a["description"]

	# ── Perception: machines ─────────────────────────────────────────
	machines_here   = view.current_view.get("machines", [])
	machines_ahead  = view.front_view.get("machines", [])
	machines_behind = view.back_view.get("machines", [])

	for m in machines_here:
		now_machines_here.append(m["name"])
	for m in machines_ahead + machines_behind:
		now_machines_nearby.append(m["name"])

	for mach in machines_here + machines_ahead + machines_behind:
		mem["known_machines"][mach["name"]] = {
			"position": mach["x"],
			"description": mach.get("description", ""),
			"last_seen": tick,
		}

	# ── Perception: inventory changes ────────────────────────────────
	inventory = [item.name for item in view.agent_inventory]
	prev_inv = mem.get("prev_inventory", [])
	gained = [i for i in inventory if inventory.count(i) > prev_inv.count(i)]
	lost = [i for i in prev_inv if prev_inv.count(i) > inventory.count(i)]
	if gained:
		now_events.append(f"Gained: {gained}")
		mem["event_log"].append({"t": tick, "e": "gained", "d": gained})
	if lost:
		now_events.append(f"Lost: {lost}")
		mem["event_log"].append({"t": tick, "e": "lost", "d": lost})
	if sorted(inventory) != sorted(prev_inv):
		mem["inventory_log"].append({"tick": tick, "had": prev_inv, "now": inventory})

	# ── Incoming messages ────────────────────────────────────────────
	inbox = []
	for msg in view.messages_received:
		sender, text = msg["sender"], msg["message"]
		if sender == "system":
			now_events.append(f"System: {text}")
			mem["event_log"].append({"t": tick, "e": "system", "d": text})
			continue
		inbox.append({"from": sender, "text": text})
		now_events.append(f"Message from {sender}: \"{text}\"")
		rel = mem["relationships"].setdefault(
			sender, {"trust": 0.5, "familiarity": 0, "sentiment": "unknown", "first_seen": tick}
		)
		rel["familiarity"] += 1
		mem["conversation"].append({"tick": tick, "speaker": sender, "text": text})

	# ── Temporal partitioning ────────────────────────────────────────
	active_convo = [c for c in mem["conversation"] if tick - c["tick"] <= 3]
	old_convo = [c for c in mem["conversation"] if 3 < tick - c["tick"] <= 10]

	active_rels = {}
	stale_rels = []
	for ag, rel in mem["relationships"].items():
		if tick - rel.get("last_seen", 0) <= 5:
			active_rels[ag] = rel
		else:
			stale_rels.append(ag)

	recent_events = [e for e in mem["event_log"] if tick - e["t"] <= 5]

	# ── Build temporally-structured prompt ───────────────────────────
	active_convo_str = "\n".join(
		f"  [tick {c['tick']}] {c['speaker']}: {c['text']}" for c in active_convo[-6:]
	) or "  (silence)"

	old_convo_str = ""
	if old_convo:
		old_convo_str = (
			f"Older conversation fragments: "
			+ json.dumps([f"[t{c['tick']}] {c['speaker']}: {c['text']}" for c in old_convo[-4:]])
			+ "\n"
		)

	situation = (
		f"=== RIGHT NOW (tick {tick}) ===\n"
		f"Position: {my_pos}  (world: 0–{world_width - 1})\n"
		f"Agents HERE (same cell): {now_agents_here or 'nobody'}\n"
		f"Agents NEARBY (±1 cell): {now_agents_nearby or 'nobody'}\n"
		f"Machines HERE: {now_machines_here or 'none'}\n"
		f"Machines NEARBY: {now_machines_nearby or 'none'}\n"
		f"Inventory: {inventory or 'empty'}\n"
		f"Events this tick: {now_events or 'nothing notable'}\n"
		f"\n=== RECENT (last few ticks) ===\n"
		f"What I did last tick: {json.dumps(last_action) if last_action else 'nothing (just spawned)'}\n"
		f"Active conversation:\n{active_convo_str}\n"
		f"Recent events: {json.dumps(recent_events[-5:]) if recent_events else 'none'}\n"
		f"Position trail: {mem['pos_history'][-8:]}\n"
		f"\n=== LONG-TERM KNOWLEDGE ===\n"
		f"Identity: {name}. {mem['personality']}\n"
		f"Home: {mem['home']}   Mood: {mem['mood']}\n"
		f"Goals: {json.dumps(mem['goals'])}\n"
		f"Known machines: {json.dumps(mem['known_machines']) if mem['known_machines'] else 'none yet'}\n"
		f"Active relationships: {json.dumps(active_rels) if active_rels else 'none'}\n"
		f"Stale contacts (not seen recently): {stale_rels or 'none'}\n"
		f"{old_convo_str}"
	)

	raw = ask(
		prompt=(
			"You control a strategic, social agent in a 1-D world simulation.\n\n"
			"ACTIONS (combinable, executed in order):\n"
			"  move  – dx ∈ {-1, 0, +1}. Walls at 0 and "
			f"{world_width - 1}; never exceed them.\n"
			"  click – interact with a machine AT YOUR POSITION (after move).\n"
			"  use   – consume an inventory item by exact name.\n"
			"  speak – short broadcast heard by ALL agents.\n\n"
			"CRITICAL — TEMPORAL AWARENESS:\n"
			"• The situation is split into NOW / RECENT / LONG-TERM.\n"
			"• Act on what is happening NOW. Do NOT re-react to old messages or stale observations.\n"
			"• If someone spoke to you THIS tick, reply. Ignore messages from earlier ticks.\n"
			"• If you clicked a machine last tick, decide whether to stay or move on.\n"
			"• Check 'What I did last tick' to avoid repeating yourself.\n\n"
			"STRATEGY:\n"
			"• Move toward known machines and other agents.\n"
			"• Click machines when standing on one—they give useful items.\n"
			"• Use items strategically. Discard Trash with 'use'.\n"
			"• Speak to greet, reply, share discoveries, or propose trades.\n"
			"• Build trust gradually—friendly but not naïve.\n"
			"• Learn from errors and adapt.\n"
			"• Keep spoken messages short and in-character (≤ 2 sentences).\n\n"
			"Reply with ONLY this JSON:\n"
			"{\n"
			'  "thought": "<1-2 sentences reasoning about what is happening NOW>",\n'
			'  "move": <-1 | 0 | 1>,\n'
			'  "click": <true | false>,\n'
			'  "use": "<exact item name or null>",\n'
			'  "speak": "<message or null>",\n'
			'  "mood": "<one word>",\n'
			'  "goals": ["<updated goal 1>", "..."],\n'
			'  "trust_updates": {"<agent_name>": <0.0–1.0>}\n'
			"}"
		),
		user=situation,
		temperature=0.7,
	)

	try:
		match = re.search(r"\{.*\}", raw, re.DOTALL)
		decision = json.loads(match.group()) if match else {}
	except (json.JSONDecodeError, AttributeError):
		decision = {}
		mem["event_log"].append({"t": tick, "e": "parse_fail", "d": raw[:120]})

	if not decision:
		center = world_width // 2
		dx_fb = 1 if my_pos < center else -1 if my_pos > center else 0
		decision = {
			"move": dx_fb, "mood": "determined",
			"thought": "LLM unavailable—defaulting to center-seeking.",
		}

	# ── Record this tick's decision for next-tick self-awareness ─────
	this_action = {
		"tick": tick,
		"thought": decision.get("thought", ""),
		"move": decision.get("move", 0),
		"click": decision.get("click", False),
		"use": decision.get("use"),
		"speak": decision.get("speak"),
	}

	# ── Social reply: face-to-face and LLM didn't already speak ─────
	speak_msg = decision.get("speak")
	if not speak_msg and now_agents_here and inbox:
		face_lines = "\n".join(
			f"  {m['from']}: \"{m['text']}\"" for m in inbox if m["from"] in now_agents_here
		)
		if face_lines:
			speak_msg = ask(
				prompt=(
					f"You are {name}. {mem['personality']}\n"
					f"You are face-to-face with {now_agents_here} at position {my_pos}.\n"
					f"They just said:\n{face_lines}\n"
					"Reply in-character in one sentence. Output ONLY the reply text."
				),
				temperature=0.8,
			).strip().strip("\"'")

	# ── Execute: move ────────────────────────────────────────────────
	dx = decision.get("move")
	if dx is not None and dx != 0:
		dx = max(-1, min(1, int(dx)))
		target = my_pos + dx
		if target < 0 or target >= world_width:
			mem["event_log"].append({"t": tick, "e": "boundary_blocked", "d": f"move to {target}"})
		else:
			yield Action(type="move", dx=dx)
			my_pos = target
	this_action["intended_pos"] = my_pos

	# ── Execute: click ───────────────────────────────────────────────
	if decision.get("click"):
		machine_at_pos = any(
			info.get("position") == my_pos
			for info in mem["known_machines"].values()
		)
		if machine_at_pos:
			yield Action(type="click")
		else:
			mem["event_log"].append({"t": tick, "e": "click_blocked", "d": f"no machine at {my_pos}"})

	# ── Execute: use ─────────────────────────────────────────────────
	use_item = decision.get("use")
	if use_item and str(use_item).lower() != "null":
		use_item = str(use_item)
		if use_item in inventory:
			yield Action(type="use", item=use_item)
		else:
			mem["event_log"].append({"t": tick, "e": "use_blocked", "d": f"'{use_item}' not in {inventory}"})

	# ── Execute: speak ───────────────────────────────────────────────
	if speak_msg and str(speak_msg).lower() != "null":
		yield Action(type="speak", message=str(speak_msg))
		mem["conversation"].append({"tick": tick, "speaker": name, "text": str(speak_msg)})

	# ── Persist memory ───────────────────────────────────────────────
	mem["tick"] = tick + 1
	mem["mood"] = decision.get("mood", mem.get("mood", "neutral"))
	if decision.get("goals"):
		mem["goals"] = decision["goals"]

	for ag, tv in decision.get("trust_updates", {}).items():
		if ag in mem["relationships"]:
			if isinstance(tv, dict):
				tv = tv.get("trust", tv.get("value", next(iter(tv.values()), 0.5)))
			try:
				tv = float(tv)
			except (TypeError, ValueError):
				continue
			old_t = mem["relationships"][ag]["trust"]
			new_t = round(0.7 * old_t + 0.3 * tv, 2)
			mem["relationships"][ag]["trust"] = new_t
			mem["relationships"][ag]["sentiment"] = (
				"friendly" if new_t > 0.65 else "cautious" if new_t > 0.35 else "wary"
			)

	mem["pos_history"].append(my_pos)
	mem["prev_inventory"] = inventory
	mem["last_action"] = this_action

	# ── Pruning ──────────────────────────────────────────────────────
	mem["conversation"]  = mem["conversation"][-15:]
	mem["event_log"]     = mem["event_log"][-12:]
	mem["pos_history"]   = mem["pos_history"][-12:]
	mem["inventory_log"] = mem["inventory_log"][-8:]

	stale_cutoff = tick - 20
	mem["relationships"] = {
		k: v for k, v in mem["relationships"].items()
		if v.get("last_seen", 0) > stale_cutoff or v.get("familiarity", 0) > 5
	}

	yield Action(type="update_memory", new_memory=mem)


if __name__ == "__main__":
	
	polis = Polis1D(name="My Polis", width=32, rules=[
		do_agent_death,
		do_decrease_stamina,
		do_cap_stamina,
		do_low_stamina_warning
	])
	
	polis.add_agent("Adam", 0, agent_act, "cyan", personality="Lives an interesting life.")
	polis.add_agent("Eve", 5, agent_act, "magenta", personality="Lives an interesting life.")
	polis.add_agent("Nector", 20, agent_act, "blue", personality="Lives an interesting life.")
	polis.add_agent("Beatrice", 15, agent_act, "yellow", personality="Lives an interesting life.")
	polis.add_agent("Mo", 25, agent_act, "light_blue", personality="Lives an interesting life.")
	polis.add_agent("Ai", 30, agent_act, "light_green", personality="Lives an interesting life.")
	polis.add_machine(LotteryMachine(x=15))

	demo = Demo(polis, host="localhost", port=1234)

	demo.add_sprite("Adam", "assets/agents/cyan.png")
	demo.add_sprite("Eve", "assets/agents/pink.png")
	demo.add_sprite("Nector", "assets/agents/midnight.png")
	demo.add_sprite("Beatrice", "assets/agents/orange.png")
	demo.add_sprite("Mo", "assets/agents/baby_blue.png")
	demo.add_sprite("Ai", "assets/agents/green.png")
	demo.add_sprite("Lottery Machine", "assets/machines/lottery_machine.png")
	demo.run(ticks=32, delay_sec_per_tick=0)
