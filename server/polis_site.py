import html
from dataclasses import dataclass
from math import sqrt
from typing import Iterable

from fastapi import FastAPI
from fastapi.responses import HTMLResponse


@dataclass(frozen=True)
class PolisEntry:
	name: str
	agents_active: int
	tick: int
	page_url: str
	monochrome_color: str = "#DCDCDC"


@dataclass(frozen=True)
class PolisBubble:
	name: str
	agents_active: int
	tick: int
	page_url: str
	monochrome_color: str
	diameter_px: int


class PolisCatalog:
	def __init__(self, entries: Iterable[PolisEntry]):
		self.entries = list(entries)

	@staticmethod
	def _to_light_monochrome(color: str) -> str:
		value = (color or "").strip().lstrip("#")
		if len(value) != 6:
			return "#E2E2E2"
		try:
			red = int(value[0:2], 16)
			green = int(value[2:4], 16)
			blue = int(value[4:6], 16)
		except ValueError:
			return "#E2E2E2"

		gray = round((red + green + blue) / 3)
		gray = max(205, min(245, gray))
		channel = f"{gray:02X}"
		return f"#{channel}{channel}{channel}"

	def to_bubbles(self) -> list[PolisBubble]:
		if not self.entries:
			return []

		agents_values = [max(1, entry.agents_active) for entry in self.entries]
		min_agents = min(agents_values)
		max_agents = max(agents_values)
		min_size = 130
		max_size = 300

		bubbles = []
		for entry in self.entries:
			agents = max(1, entry.agents_active)
			if max_agents == min_agents:
				size = (min_size + max_size) // 2
			else:
				progress = (sqrt(agents) - sqrt(min_agents)) / (sqrt(max_agents) - sqrt(min_agents))
				size = round(min_size + (max_size - min_size) * progress)

			bubbles.append(
				PolisBubble(
					name=entry.name,
					agents_active=entry.agents_active,
					tick=entry.tick,
					page_url=entry.page_url,
					monochrome_color=self._to_light_monochrome(entry.monochrome_color),
					diameter_px=size,
				)
			)
		return bubbles


class PolisServer:
	def __init__(self, catalog: PolisCatalog, title: str, subtitle: str):
		self.catalog = catalog
		self.title = title
		self.subtitle = subtitle
		self.app = FastAPI()
		self._configure_routes()

	def _configure_routes(self):
		@self.app.get("/", response_class=HTMLResponse)
		def root():
			return self._render_html()

	def _render_html(self):
		circles_html = []
		for bubble in self.catalog.to_bubbles():
			escaped_name = html.escape(bubble.name)
			escaped_url = html.escape(bubble.page_url, quote=True)
			escaped_color = html.escape(bubble.monochrome_color, quote=True)
			circles_html.append(
				f"""
				<article class="polis-card">
					<a class="polis-link" href="{escaped_url}">
						<div class="polis-circle" style="--bubble-size:{bubble.diameter_px}px; --bubble-color:{escaped_color};">
							<div class="polis-name">{escaped_name}</div>
							<div class="polis-meta">{bubble.agents_active} AGENTS ACTIVE. TICK {bubble.tick}.</div>
						</div>
					</a>
				</article>
				"""
			)

		empty_state = ""
		if not circles_html:
			empty_state = """
				<div class="empty-state">
					NO POLISES CONFIGURED. ADD ENTRIES IN server.py.
				</div>
			"""

		return f"""<!doctype html>
<html>
<head>
	<meta charset="utf-8"/>
	<meta name="viewport" content="width=device-width, initial-scale=1"/>
	<title>{html.escape(self.title)}</title>
	<link rel="preconnect" href="https://fonts.googleapis.com">
	<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
	<link href="https://fonts.googleapis.com/css2?family=Black+Ops+One&family=Inter:wght@400;600&display=swap" rel="stylesheet">
	<style>
		:root {{
			--bg: #fff;
			--fg: #000;
		}}
		* {{ box-sizing: border-box; }}
		body {{
			margin: 0;
			font-family: "Inter", sans-serif;
			background: var(--bg);
			color: var(--fg);
			min-height: 100vh;
			overflow-x: hidden;
			display: grid;
			grid-template-rows: auto 1fr;
			gap: 20px;
			padding: 36px 20px 28px;
		}}
		header {{
			width: min(100%, 1300px);
			justify-self: center;
		}}
		h1 {{
			margin: 0;
			text-align: center;
			font-family: "Black Ops One", sans-serif;
			font-size: clamp(2rem, 4vw, 3.4rem);
			letter-spacing: .04em;
		}}
		.subtitle {{
			text-align: center;
			margin-top: 8px;
			font-size: .95rem;
			letter-spacing: .08em;
			text-transform: uppercase;
			font-family: "Inter", sans-serif;
		}}
		.center {{
			display: grid;
			place-items: center;
			min-height: 0;
			width: 100%;
			overflow: hidden;
		}}
		.polis-shell {{
			width: min(100%, 1300px);
			overflow: hidden;
		}}
		.polis-viewport {{
			width: 100%;
			overflow-x: auto;
			overflow-y: hidden;
			padding: 16px 0 20px;
			mask-image: linear-gradient(to right, transparent 0%, black 10%, black 90%, transparent 100%);
			-webkit-mask-image: linear-gradient(to right, transparent 0%, black 10%, black 90%, transparent 100%);
		}}
		.polis-row {{
			display: flex;
			align-items: flex-end;
			gap: 26px;
			padding: 12px 42px;
			width: max-content;
		}}
		.polis-card {{
			flex: 0 0 auto;
		}}
		.polis-link {{
			display: inline-block;
			text-decoration: none;
			color: inherit;
			outline: none;
		}}
		.polis-circle {{
			width: var(--bubble-size);
			height: var(--bubble-size);
			border-radius: 50%;
			background: var(--bubble-color);
			border: 3px solid #000;
			box-shadow: 6px 6px 0 #000;
			color: #111;
			padding: 16px;
			display: grid;
			align-content: center;
			justify-items: center;
			text-align: center;
			transition: transform .12s ease, box-shadow .12s ease;
		}}
		.polis-link:hover .polis-circle,
		.polis-link:focus-visible .polis-circle {{
			transform: translate(-2px, -2px);
			box-shadow: 8px 8px 0 #000;
		}}
		.polis-name {{
			font-size: clamp(.9rem, 1vw + .5rem, 1.3rem);
			font-weight: 600;
			line-height: 1.2;
			margin-bottom: 6px;
			font-family: "Inter", sans-serif;
		}}
		.polis-meta {{
			font-size: clamp(.62rem, .55vw + .38rem, .85rem);
			letter-spacing: .06em;
			line-height: 1.35;
			text-transform: uppercase;
			font-family: "Inter", sans-serif;
		}}
		.empty-state {{
			padding: 24px 10px;
			text-align: center;
			font-size: .9rem;
			letter-spacing: .08em;
			text-transform: uppercase;
			font-weight: 600;
		}}
	</style>
</head>
<body>
	<header>
		<h1>{html.escape(self.title)}</h1>
		<div class="subtitle">{html.escape(self.subtitle)}</div>
	</header>
	<main class="center">
		<section class="polis-shell">
			<div class="polis-viewport">
				<div class="polis-row">
					{"".join(circles_html)}
				</div>
			</div>
			{empty_state}
		</section>
	</main>
</body>
</html>"""
