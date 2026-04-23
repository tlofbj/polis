from app.item import Item, ItemOutput

# Trash

def use_trash(item):
	return ItemOutput(items=[], stamina_change=-5)

def Trash():
	return Item(
		name="Trash",
		description="A trash item. Reduce stamina by 5 when used.",
		on_use=use_trash,
	)

# Coin

def use_coin(item):
	return ItemOutput(items=[], stamina_change=0)

def Coin():
	return Item(
		name="Coin",
		description="A shiny coin for winning the lottery. Does not change stamina when used.",
		on_use=use_coin,
	)

# Cookie

def use_cookie(item):
	return ItemOutput(items=[], stamina_change=5)

def Cookie():
	return Item(
		name="Cookie",
		description="A delicious cookie. Increase stamina by 5 when used.",
		on_use=use_cookie,
	)