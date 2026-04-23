from abc import abstractmethod
from dataclasses import dataclass


@dataclass
class MachineOutput:
	items: list
	stamina_change: int


@dataclass
@abstractmethod
class Machine:
	name: str
	x: int
	description: str = ""
	on_tick: callable = None
	on_click: callable = None

	def click(self) -> MachineOutput:
		if self.on_click:
			return self.on_click(self)
		return MachineOutput(items=[], stamina_change=0)

	def tick(self) -> MachineOutput:
		if self.on_tick:
			return self.on_tick(self)
		return MachineOutput(items=[], stamina_change=0)