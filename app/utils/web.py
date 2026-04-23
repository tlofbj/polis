import copy
import html
import os
import socket
import threading
import uuid
import webbrowser
from collections import Counter
from time import sleep

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse


class Demo:
	def __init__(self, polis, host="127.0.0.1", port=6767):
		self.polis = polis
		self.host = host
		self.port = port
		self.ticks_run = 0

		self._app = FastAPI()
		self._server_thread = None
		self._browser_opened = False
		self._lock = threading.Lock()
		self._history = []
		self._entity_sprites = {}
		self._assets = {}
		self._tile_asset_id = None
		self._default_agent_sprite_id = None
		self._current_tick = 0

		self._original_tick = self.polis.tick
		self._patch_polis_tick()
		self._register_default_tile()
		self._register_default_agent_sprite()
		self._capture_state(tick=self._current_tick)
		self._configure_routes()

	def add_sprite(self, entity, sprite_path):
		asset_id = self._register_asset(sprite_path)
		entity_key = self._entity_key(entity)
		with self._lock:
			self._entity_sprites[entity_key] = asset_id
			self._apply_sprite_to_history(entity_key, asset_id)
		return self

	def run(self, ticks=12, delay_sec_per_tick=0, delay=None):
		if delay is not None:
			delay_sec_per_tick = delay
		self._ensure_server()
		for i in range(ticks):
			print(f"\nStep {i + 1}")
			self.polis.tick()
			self.ticks_run += 1
			if delay_sec_per_tick > 0:
				sleep(delay_sec_per_tick)

	def _entity_key(self, entity):
		if hasattr(entity, "name"):
			return str(entity.name)
		return str(entity)

	def _register_asset(self, sprite_path):
		full_path = os.path.abspath(os.path.expanduser(str(sprite_path)))
		if not os.path.exists(full_path):
			raise FileNotFoundError(f"Sprite not found: {full_path}")
		asset_id = str(uuid.uuid4())
		with self._lock:
			self._assets[asset_id] = full_path
		return asset_id

	def _register_default_tile(self):
		project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
		candidates = [os.path.join(project_root, "assets", "tiles", "default.png")]
		custom_tile = os.getenv("POLIS_TILE_PATH")
		if custom_tile:
			candidates.insert(0, custom_tile)
		for path in candidates:
			if os.path.exists(path):
				self._tile_asset_id = self._register_asset(path)
				return

	def _register_default_agent_sprite(self):
		project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
		candidates = [os.path.join(project_root, "assets", "agents", "default.png")]
		custom_agent_sprite = os.getenv("POLIS_AGENT_SPRITE_PATH")
		if custom_agent_sprite:
			candidates.insert(0, custom_agent_sprite)
		for path in candidates:
			if os.path.exists(path):
				self._default_agent_sprite_id = self._register_asset(path)
				return

	def _patch_polis_tick(self):
		def wrapped_tick(*args, **kwargs):
			result = self._original_tick(*args, **kwargs)
			with self._lock:
				self._current_tick += 1
				self._capture_state(tick=self._current_tick)
			return result

		self.polis.tick = wrapped_tick

	def _capture_state(self, tick):
		state = copy.deepcopy(self.polis.export_state())
		speeches = {entry["agent"]: entry["message"] for entry in state.get("speeches", [])}
		inventory_by_agent = {}
		stamina_by_agent = {}

		for agent in self.polis.agents:
			counts = Counter(item.name for item in agent.inventory)
			inventory = [f"{name} ({count})" for name, count in sorted(counts.items())]
			inventory_by_agent[agent.name] = inventory
			stamina_by_agent[agent.name] = agent.stamina

		for agent in state.get("agents", []):
			agent["inventory"] = inventory_by_agent.get(agent["name"], [])
			agent["stamina"] = stamina_by_agent.get(agent["name"])
			agent["speech"] = speeches.get(agent["name"])
			sprite_id = self._entity_sprites.get(agent["name"]) or self._default_agent_sprite_id
			agent["sprite_url"] = f"/asset/{sprite_id}" if sprite_id else None

		for machine in state.get("machines", []):
			sprite_id = self._entity_sprites.get(machine["name"])
			machine["sprite_url"] = f"/asset/{sprite_id}" if sprite_id else None

		state["tick"] = tick
		state["tile_url"] = f"/asset/{self._tile_asset_id}" if self._tile_asset_id else None
		self._history.append(state)

	def _apply_sprite_to_history(self, entity_name, asset_id):
		sprite_url = f"/asset/{asset_id}"
		for frame in self._history:
			for agent in frame.get("agents", []):
				if agent.get("name") == entity_name:
					agent["sprite_url"] = sprite_url
			for machine in frame.get("machines", []):
				if machine.get("name") == entity_name:
					machine["sprite_url"] = sprite_url

	def _ensure_server(self):
		if self._server_thread is not None:
			return
		self._assert_port_available()

		def run_server():
			import uvicorn
			config = uvicorn.Config(self._app, host=self.host, port=self.port, log_level="warning")
			server = uvicorn.Server(config)
			server.run()

		self._server_thread = threading.Thread(target=run_server, daemon=True)
		self._server_thread.start()

		if not self._browser_opened:
			self._browser_opened = True
			webbrowser.open(f"http://{self.host}:{self.port}/", new=2)

	def _assert_port_available(self):
		with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
			sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
			try:
				sock.bind((self.host, self.port))
			except OSError as err:
				raise RuntimeError(
					f"Demo server failed to start on {self.host}:{self.port}: {err}"
				) from err

	def _configure_routes(self):
		@self._app.get("/", response_class=HTMLResponse)
		def root():
			return self._html()

		@self._app.get("/state", response_class=JSONResponse)
		def state():
			with self._lock:
				latest_tick = self._history[-1]["tick"] if self._history else 0
				return {
					"latest_tick": latest_tick,
					"history": copy.deepcopy(self._history),
				}

		@self._app.get("/asset/{asset_id}")
		def asset(asset_id: str):
			with self._lock:
				path = self._assets.get(asset_id)
			if path is None:
				return JSONResponse(status_code=404, content={"error": "asset not found"})
			return FileResponse(path)

	def _html(self):
		polis_name = html.escape(str(self.polis.name))
		return """<!doctype html>
<html>
<head>
	<meta charset="utf-8"/>
	<meta name="viewport" content="width=device-width, initial-scale=1"/>
	<title>Welcome to the Polis</title>
	<link rel="preconnect" href="https://fonts.googleapis.com">
	<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
	<link href="https://fonts.googleapis.com/css2?family=Black+Ops+One&family=Inter:wght@400;600&family=Playfair+Display:wght@400&display=swap" rel="stylesheet">
	<style>
		:root {
			--bg: #fff;
			--fg: #000;
			--tile-size: 56px;
			--entity-size: 52px;
			--track-height: 10px;
		}
		* { box-sizing: border-box; }
		body {
			margin: 0;
			font-family: "Inter", sans-serif;
			background: var(--bg);
			color: var(--fg);
			min-height: 100vh;
			display: grid;
			grid-template-rows: auto 1fr auto;
			gap: 24px;
			padding: 36px 20px 28px;
		}
		h1 {
			margin: 0;
			text-align: center;
			font-family: "Black Ops One", sans-serif;
			font-size: clamp(2rem, 4vw, 3.4rem);
			letter-spacing: .04em;
		}
		.subtitle {
			text-align: center;
			margin-top: 8px;
			font-size: .95rem;
			letter-spacing: .08em;
			text-transform: uppercase;
		}
		.center {
			display: grid;
			place-items: center;
			min-height: 0;
		}
		.world-shell {
			width: min(100%, 1200px);
			display: grid;
			gap: 12px;
		}
		.tick-text {
			text-align: center;
			font-size: .9rem;
			font-weight: 600;
			letter-spacing: .08em;
			text-transform: uppercase;
		}
		.world-viewport {
			overflow-x: auto;
			padding: 64px 0 24px;
			mask-image: linear-gradient(to right, transparent 0%, black 10%, black 90%, transparent 100%);
			-webkit-mask-image: linear-gradient(to right, transparent 0%, black 10%, black 90%, transparent 100%);
		}
		.world {
			position: relative;
			min-height: 260px;
		}
		.tiles {
			display: flex;
			position: absolute;
			left: 0;
			bottom: 0;
		}
		.tile {
			width: var(--tile-size);
			height: var(--tile-size);
			display: block;
			flex: 0 0 var(--tile-size);
			image-rendering: pixelated;
			image-rendering: crisp-edges;
			object-fit: cover;
		}
		.tile-fallback {
			width: var(--tile-size);
			height: var(--tile-size);
			background: #f2f2f2;
			box-shadow: 0 4px 0 #000;
		}
		.layer {
			position: absolute;
			inset: 0;
			pointer-events: none;
		}
		.entity {
			position: absolute;
			width: var(--entity-size);
			height: var(--entity-size);
			transform: translateX(-50%);
			display: grid;
			place-items: center;
			pointer-events: auto;
		}
		.machine {
			z-index: 1;
			opacity: .7;
			bottom: var(--tile-size);
		}
		.agent {
			z-index: 2;
			bottom: var(--tile-size);
		}
		.sprite {
			width: 100%;
			height: 100%;
			image-rendering: pixelated;
			image-rendering: crisp-edges;
			object-fit: contain;
		}
		.fallback-entity {
			font-size: .65rem;
			font-weight: 600;
			letter-spacing: .02em;
			text-align: center;
			line-height: 1.2;
		}
		.speech {
			position: absolute;
			bottom: calc(100% + 8px);
			left: 50%;
			transform: translateX(-50%);
			background: #fff;
			border: 2px solid #000;
			border-radius: 8px;
			padding: 7px 9px;
			font-size: .72rem;
			font-family: "Playfair Display", serif;
			font-weight: 400;
			min-width: 92px;
			max-width: 190px;
			box-shadow: 4px 4px 0 #000;
			text-align: center;
		}
		.tooltip {
			position: absolute;
			left: 50%;
			top: calc(100% + 8px);
			transform: translateX(-50%);
			background: #fff;
			border: 2px solid #000;
			border-radius: 8px;
			padding: 7px 9px;
			font-size: .72rem;
			font-family: "Playfair Display", serif;
			font-weight: 400;
			white-space: nowrap;
			min-width: 92px;
			max-width: 190px;
			box-shadow: 4px 4px 0 #000;
			text-align: center;
			z-index: 4;
			opacity: 0;
			transition: opacity .12s ease;
			pointer-events: none;
		}
		.entity:hover .tooltip { opacity: 1; }
		.slider-wrap {
			position: relative;
			width: min(760px, 95vw);
			margin: 0 auto;
			padding: 16px 0 14px;
			border-bottom: 4px solid #000;
		}
		#tick-marks {
			position: absolute;
			left: 0;
			right: 0;
			top: 2px;
			height: 10px;
			pointer-events: none;
		}
		.tick-mark {
			position: absolute;
			top: 0;
			width: 2px;
			height: 10px;
			background: #000;
			transform: translateX(-1px);
		}
		#tick-slider {
			width: 100%;
			appearance: none;
			height: var(--track-height);
			background: #000;
			outline: none;
			border: 0;
			background-image: linear-gradient(to right, transparent 0%, transparent 100%);
			background-size: 100% 100%;
		}
		#tick-slider::-webkit-slider-thumb {
			appearance: none;
			width: 18px;
			height: 18px;
			background: #fff;
			box-shadow: 0 0 0 3px #000;
			cursor: pointer;
		}
		#tick-slider::-moz-range-thumb {
			width: 18px;
			height: 18px;
			background: #fff;
			box-shadow: 0 0 0 3px #000;
			border: 0;
			cursor: pointer;
		}
		#tick-slider::-moz-range-track {
			height: var(--track-height);
			background: #000;
		}
	</style>
</head>
<body>
	<header>
		<h1>Welcome to the Polis</h1>
		<div class="subtitle">Live demo of a 1-dimensional society</div>
	</header>
	<main class="center">
		<section class="world-shell">
			<div id="tick-label" class="tick-text">Tick 0</div>
			<div class="world-viewport">
				<div id="world" class="world"></div>
			</div>
		</section>
	</main>
	<footer class="slider-wrap">
		<div id="tick-marks"></div>
		<input id="tick-slider" type="range" min="0" max="0" value="0"/>
	</footer>
	<script>
		const TILE = 56;
		let history = [];
		let latest = 0;
		let selected = 0;
		let following = true;

		const world = document.getElementById("world");
		const label = document.getElementById("tick-label");
		const slider = document.getElementById("tick-slider");
		const marks = document.getElementById("tick-marks");
		let renderedTick = null;
		let renderedLatest = null;
		let renderedHistoryLen = null;
		let marksForMaxTick = null;

		slider.addEventListener("input", () => {
			selected = Number(slider.value);
			following = selected >= latest;
			render(selected);
		});

		function sliderMarks(maxTick) {
			marks.innerHTML = "";
			if (maxTick <= 0) return;
			for (let i = 0; i <= maxTick; i++) {
				const p = (i / maxTick) * 100;
				const mark = document.createElement("span");
				mark.className = "tick-mark";
				mark.style.left = `${p}%`;
				marks.appendChild(mark);
			}
		}

		function escapeHtml(text) {
			return text
				.replaceAll("&", "&amp;")
				.replaceAll("<", "&lt;")
				.replaceAll(">", "&gt;")
				.replaceAll('"', "&quot;")
				.replaceAll("'", "&#039;");
		}

		function entityNode(entity, kind, width) {
			const x = entity.x * TILE + TILE / 2;
			const el = document.createElement("div");
			el.className = `entity ${kind}`;
			el.style.left = `${x}px`;
			if (entity.sprite_url) {
				const img = document.createElement("img");
				img.className = "sprite";
				img.src = entity.sprite_url;
				img.alt = entity.name;
				el.appendChild(img);
			} else {
				const fallback = document.createElement("div");
				fallback.className = "fallback-entity";
				fallback.textContent = entity.name;
				el.appendChild(fallback);
			}

			if (kind === "agent") {
				const tip = document.createElement("div");
				const inventory = (entity.inventory || []).join(", ") || "None";
				const stamina = Number.isFinite(entity.stamina) ? entity.stamina : "N/A";
				tip.className = "tooltip";
				tip.innerHTML = `<strong>${escapeHtml(entity.name)}</strong><br>Stamina: ${escapeHtml(String(stamina))}<br>${escapeHtml(inventory)}`;
				el.appendChild(tip);

				if (entity.speech) {
					const speech = document.createElement("div");
					speech.className = "speech";
					speech.textContent = entity.speech;
					el.appendChild(speech);
				}
			}
			return el;
		}

		function render(tick) {
			const frame = history[tick];
			if (!frame) return;

			const width = frame.width * TILE;
			world.style.width = `${width}px`;
			world.innerHTML = "";
			label.textContent = `Tick ${frame.tick}`;

			const tiles = document.createElement("div");
			tiles.className = "tiles";
			for (let i = 0; i < frame.width; i++) {
				if (frame.tile_url) {
					const tile = document.createElement("img");
					tile.className = "tile";
					tile.src = frame.tile_url;
					tile.alt = "";
					tiles.appendChild(tile);
				} else {
					const tile = document.createElement("div");
					tile.className = "tile-fallback";
					tiles.appendChild(tile);
				}
			}

			const machines = document.createElement("div");
			machines.className = "layer";
			for (const m of frame.machines) {
				machines.appendChild(entityNode(m, "machine", width));
			}

			const agents = document.createElement("div");
			agents.className = "layer";
			for (const a of frame.agents) {
				agents.appendChild(entityNode(a, "agent", width));
			}

			world.appendChild(machines);
			world.appendChild(agents);
			world.appendChild(tiles);
		}

		async function refresh() {
			try {
				const res = await fetch("/state", { cache: "no-store" });
				const data = await res.json();
				history = data.history || [];
				latest = data.latest_tick || 0;
				slider.max = String(latest);
				if (following) selected = latest;
				selected = Math.max(0, Math.min(selected, latest));
				slider.value = String(selected);
				if (marksForMaxTick !== latest) {
					sliderMarks(latest);
					marksForMaxTick = latest;
				}
				const shouldRender =
					renderedTick !== selected ||
					renderedLatest !== latest ||
					renderedHistoryLen !== history.length;
				if (shouldRender) {
					render(selected);
					renderedTick = selected;
					renderedLatest = latest;
					renderedHistoryLen = history.length;
				}
			} catch (_) {}
		}

		refresh();
		setInterval(refresh, 250);
	</script>
</body>
</html>""".replace("Welcome to the Polis", f"Welcome to {polis_name}")