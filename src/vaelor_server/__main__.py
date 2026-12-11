import asyncio
import json

from aiohttp import web

clients = {}

tick = 0

players = {
    "fazzyt": {
        "id": "1",
        "username": "fazzyt",
        "password": "1234",
        "admin": True,
    },  # ну это один большой прикол )
    "test": {"id": "2", "username": "test", "password": "1234", "admin": False},
}

npcs = [
    {"npc_id": "npc_1", "x": -13, "y": 1.15, "z": 13},
    {"npc_id": "npc_2", "x": 10.0, "y": 1.25, "z": 10.0},
]

npc_path = {
    "npc_1": [
        {"x": -13, "y": 1.15, "z": 13},
        {"x": -7, "y": 1.15, "z": 13},
        {"x": 0, "y": 1.15, "z": 13},
        {"x": 2, "y": 1.15, "z": 7},
        {"x": 5, "y": 1.15, "z": 2},
        {"x": 0, "y": 1.15, "z": 2},
        {"x": -7, "y": 1.15, "z": 5},
        {"x": -13, "y": 1.15, "z": 13},
    ]
}

world_objects = {"shrine_01": {"x": 0.615, "y": 1.045, "z": 0.415, "active": True}}


async def game_loop(_app):
    global tick
    tick_rate = 20
    dt = 1 / tick_rate

    try:
        while True:
            tick += 1
            for npc in npcs:
                npc_id = npc["npc_id"]
                path = npc_path.get(npc_id)

                if path and len(path) > 1:
                    segment_index = tick % (len(path) - 1)
                    start = path[segment_index]
                    end = path[segment_index + 1]

                    progress = (tick % 10) / 10.0  # 10 тиков на сегмент

                    npc["x"] = start["x"] + (end["x"] - start["x"]) * progress
                    npc["y"] = start["y"] + (end["y"] - start["y"]) * progress
                    npc["z"] = start["z"] + (end["z"] - start["z"]) * progress

                    if clients:
                        await broadcast({
                            "type": "npc_move",
                            "tick": tick,
                            "npc": npc
                        })

            await asyncio.sleep(dt)
    except asyncio.CancelledError:
        print("Игровой цикл остановлен.")


async def start_background_tasks(app):
    app["game_loop"] = asyncio.create_task(game_loop(app))


async def websocket_handler(request):

    auth = request.headers.get("Authorization")

    valid_ids = {p["id"] for p in players.values()}
    if not auth or auth not in valid_ids:
        return web.Response(status=401, text="Unauthorized")

    ws = web.WebSocketResponse()
    await ws.prepare(request)

    player_id = auth
    clients[ws] = player_id
    print(f"Игрок {player_id} подключился.")

    for npc in npcs:
        await ws.send_json({"type": "npc_spawn", "npc": npc})

    await broadcast({"type": "player_joined", "player_id": player_id}, exclude_ws=ws)

    try:
        async for msg in ws:
            if msg.type == web.WSMsgType.TEXT:
                data = json.loads(msg.data)
                print(data)
                data["player_id"] = player_id

                if data.get("type") == "interact_request":
                    obj_id = data.get("object_id")
                    obj = world_objects.get(obj_id)

                    if not obj or not obj["active"]:
                        await ws.send_json(
                            {
                                "type": "interact_error",
                                "message": "Объект не найден или неактивен",
                            }
                        )
                        continue

                    obj["active"] = False
                    await broadcast(
                        {
                            "type": "interact_success",
                            "object_id": obj_id,
                            "message": "Древний алтарь активируется. Вы чувствуете холод.",
                        }
                    )
                    continue

                if data.get("type") == "chat_message":
                    player_id = data.get("player_id")
                    text = data.get("text")

                    players_by_id = {p["id"]: p for p in players.values()}

                    if players_by_id.get(player_id, {}).get(
                        "admin"
                    ) and text.startswith("/spawn"):
                        _, id, x, y, z = text.split()

                        npc_data = {
                            "npc_id": id,
                            "x": float(x),
                            "y": float(y),
                            "z": float(z),
                        }

                        npcs.append(npc_data)
                        await broadcast({"type": "npc_spawn", "npc": npc_data})

                await broadcast(data, exclude_ws=ws)
    finally:
        del clients[ws]
        print(f"Игрок {player_id} отключился.")
        await broadcast({"type": "player_left", "player_id": player_id})

    return ws


async def broadcast(message, exclude_ws=None):
    targets = [ws for ws in clients if ws != exclude_ws]
    if targets:
        msg = json.dumps(message)
        await asyncio.gather(
            *(ws.send_str(msg) for ws in targets), return_exceptions=True
        )


# мок потом переписать надо
async def login_handler(request):
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    username = data.get("username")
    password = data.get("password")

    player = players.get(username)
    if player and player["password"] == password:
        return web.json_response({"token": str(player["id"])}, status=200)

    return web.json_response({"error": "Неверный логин или пароль"}, status=401)


app = web.Application()
app.router.add_get("/ws", websocket_handler)
app.router.add_post("/api/login", login_handler)
app.on_startup.append(start_background_tasks)


def main():
    web.run_app(app, port=8080)


if __name__ == "__main__":
    main()
