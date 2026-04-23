from app.machine import Machine, MachineOutput
from templates.items import *
import random


def lottery_on_click(machine):
	chance = random.random()
	if chance < 0.1:
		return MachineOutput(items=[Coin()], stamina_change=0)
	elif chance < 0.4:
		return MachineOutput(items=[Cookie()], stamina_change=0)
	else:
		return MachineOutput(items=[Trash()], stamina_change=0)

def LotteryMachine(x):
	return Machine(
		name="Lottery Machine",
		x=x,
		description="Click to get a chance to win a coin, a cookie, or a trash item.",
		on_click=lottery_on_click,
	)
