import asyncio
import json
import uuid
from aiohttp import web
import math

clients = {}

npcs = [
    {"npc_id": "1", "x": 5,"y": 1.25, "z": 5},
    {"npc_id": "2", "x": 10,"y": 1.25, "z": 10}
]

world_objects = {
    "shrine_01": {"x": 0.615, "y": 1.045, "z": 0.415, "active": True}
}

async def game_loop(_app):
    tick_rate = 20
    dt = 1 / tick_rate

    try:
        while True:
            for npc in npcs:
                npc["x"] += 1.0
                if npc["x"] > 20:
                    npc["x"] = 0

                if clients:
                    await broadcast({"type": "npc_move", "npc": npc})
            await asyncio.sleep(dt)
    except asyncio.CancelledError:
        print("Игровой цикл остановлен.")

async def start_background_tasks(app):
  app["game_loop"] = asyncio.create_task(game_loop(app))

async def websocket_handler(request):
    ws = web.WebSocketResponse()
    await ws.prepare(request)

    player_id = str(uuid.uuid4())[:8]
    clients[ws] = player_id
    print(f"Игрок {player_id} подключился.")

    await ws.send_json({"type": "assign_id", "player_id": player_id})
    for npc in npcs:
      await ws.send_json({"type": "npc_spawn", "npc": npc})

    await broadcast({"type": "player_joined", "player_id": player_id})

    try:
        async for msg in ws:
            if msg.type == web.WSMsgType.TEXT:
                data = json.loads(msg.data)
                data["player_id"] = player_id

                if data.get("type") == "interact_request":
                    obj_id = data.get("object_id")
                    obj = world_objects.get(obj_id)

                    if not obj or not obj["active"]:
                        await ws.send_json({"type": "interact_error", "message": "Объект не найден или неактивен"})
                        continue

                    obj["active"] = False
                    await broadcast({
                        "type": "interact_success",
                        "object_id": obj_id,
                        "message": "Древний алтарь активируется. Вы чувствуете холод."
                    })
                await broadcast(data)
    finally:
        del clients[ws]
        print(f"Игрок {player_id} отключился.")
        await broadcast({"type": "player_left", "player_id": player_id})

    return ws

async def broadcast(message):
    if clients:
        msg = json.dumps(message)
        await asyncio.gather(*(ws.send_str(msg) for ws in clients))

app = web.Application()
app.router.add_get('/ws', websocket_handler)
app.on_startup.append(start_background_tasks)

if __name__ == '__main__':
    web.run_app(app, port=8080)
