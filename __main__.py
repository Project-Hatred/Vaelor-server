import asyncio
import json
import uuid
from aiohttp import web

clients = {}

async def websocket_handler(request):
    ws = web.WebSocketResponse()
    await ws.prepare(request)

    player_id = str(uuid.uuid4())[:8]
    clients[ws] = player_id
    print(f"Игрок {player_id} подключился.")

    await ws.send_json({"type": "assign_id", "player_id": player_id})

    await broadcast({"type": "player_joined", "player_id": player_id})

    try:
        async for msg in ws:
            if msg.type == web.WSMsgType.TEXT:
                data = json.loads(msg.data)
                data["player_id"] = player_id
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

if __name__ == '__main__':
    web.run_app(app, port=8080)
