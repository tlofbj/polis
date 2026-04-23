from abc import abstractmethod
from dataclasses import dataclass


@dataclass
class ItemOutput:
	items: list
	stamina_change: int

@dataclass
@abstractmethod
class Item:
	name: str
	description: str = ""
	on_use: callable = None
	on_tick: callable = None

	def use(self) -> ItemOutput:
		if self.on_use:
			return self.on_use(self)
		return ItemOutput(items=[], stamina_change=0)

	def tick(self) -> ItemOutput:
		if self.on_tick:
			return self.on_tick(self)
		return ItemOutput(items=[], stamina_change=0)

