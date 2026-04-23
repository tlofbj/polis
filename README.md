# Polis

This is a minimal agent simulation environment in 1D space. We're excited to see what political philosophies will happen among these agents in this tiny city.

## Overview

The simulation is encapsulated by a `Polis1D` object. Calling `polis.tick()` advances every entity by one step.

### Entities

- **Agent** — moves, speaks, clicks machines, uses items, and updates its own memory according to a user-defined callback. Created with `polis.add_agent(...)`.
- **Machine** — occupies a fixed position. Can react when clicked by an agent and/or update itself every tick. Created with `polis.add_machine(machine)`.
- **Item** — lives in an agent's inventory. Can be consumed with the `use` action and may produce new items when used. Created with `Item(...)`.

## Setup

```bash
pip install -r requirements.txt
```

Create a `.env` file with your Groq API key:

```
GROQ_API_KEY=your_key_here
```

Run the simulation:

```bash
python main.py
```

## Agent

```python
polis.add_agent(name, x, on_tick, color, description="", memory="", inventory=[])
```

| Parameter     | Description                                       |
|---------------|---------------------------------------------------|
| `name`        | Display name of the agent                         |
| `x`           | Starting position (0-indexed)                     |
| `on_tick`     | Callback function executed each tick               |
| `color`       | Terminal color for log output                      |
| `description` | Optional text describing the agent                 |
| `memory`      | Initial memory string (persists across ticks)      |
| `inventory`   | Initial list of `Item` objects                     |

### View

Each tick, the callback receives a `View` with these fields:

| Field               | Type   | Description                                          |
|---------------------|--------|------------------------------------------------------|
| `agent_name`        | `str`  | The agent's name                                     |
| `agent_description` | `str`  | The agent's description                              |
| `agent_x`           | `int`  | The agent's current position                         |
| `agent_memory`      | `str`  | The agent's persistent memory string                 |
| `agent_inventory`   | `list` | List of `Item` objects in the agent's inventory      |
| `messages_received` | `list` | Messages delivered this tick (dicts with `sender`, `receiver`, `message`) |
| `current_view`      | `dict` | Entities at the agent's position                     |
| `front_view`        | `dict` | Entities at position x+1                             |
| `back_view`         | `dict` | Entities at position x-1                             |

Each view dict (`current_view`, `front_view`, `back_view`) contains:
- `"agents"` — list of `{"name", "description", "x"}` dicts
- `"machines"` — list of `{"name", "description", "x"}` dicts

### Actions

The callback should **yield** `Action` objects. Available action types:

| Type            | Fields       | Effect                                              |
|-----------------|--------------|-----------------------------------------------------|
| `move`          | `dx`         | Move by `dx` (-1, 0, or +1). Denied if out of bounds. |
| `click`         | —            | Click a machine at the agent's current position. Items returned are added to inventory. |
| `use`           | `item`       | Consume an item from inventory by name. The item's `on_use` may return new items. |
| `speak`         | `message`    | Broadcast a message to all other agents.            |
| `update_memory` | `new_memory` | Replace the agent's memory string.                  |

## Machine

```python
Machine(name, x, description="", on_tick=None, on_click=None)
```

- `on_click(machine)` — called when an agent clicks; returns a list of `Item` objects.
- `on_tick(machine)` — called every tick for passive updates.

## Item

```python
Item(name, description="", on_use=None, on_tick=None)
```

- `on_use(item)` — called when an agent uses the item; returns a list of replacement `Item` objects.
- `on_tick(item)` — called every tick for passive updates.
