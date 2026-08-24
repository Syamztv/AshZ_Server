"""
=============================================================================
 AshZ — Matchmaking & Lobby Server (aiohttp HTTP + WebSocket)
=============================================================================
Serveur tout-en-un optimisé pour Render.com, Railway et VPS.
Gère les health-checks HTTP de Render et le matchmaking WebSocket de AshZ.
=============================================================================
"""

import os
import json
import logging
from aiohttp import web, WSMsgType

logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s: %(message)s")

active_games = {}
connected_clients = {}
next_peer_id = 2

async def health_check(request):
    return web.Response(
        text=json.dumps({
            "status": "online",
            "service": "AshZ Lobby Server",
            "active_games": len(active_games),
            "connected_players": len(connected_clients)
        }),
        content_type="application/json"
    )

async def websocket_handler(request):
    global next_peer_id
    ws = web.WebSocketResponse()
    
    # If standard browser / Render health check GET without WS upgrade
    if not ws.can_prepare(request):
        return await health_check(request)
        
    await ws.prepare(request)

    peer_id = next_peer_id
    next_peer_id += 1
    client_ip = request.remote or "unknown"
    connected_clients[ws] = {"id": peer_id, "ip": client_ip, "hosted_game": None}
    logging.info(f"🟢 Joueur connecté au Lobby: Peer #{peer_id} depuis {client_ip}")

    try:
        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                try:
                    data = json.loads(msg.data)
                    await process_json_command(ws, peer_id, client_ip, data)
                except Exception as e:
                    logging.error(f"Erreur parsing JSON de #{peer_id}: {e}")
            elif msg.type == WSMsgType.BINARY:
                pass
            elif msg.type == WSMsgType.ERROR:
                logging.warning(f"Erreur WS #{peer_id}: {ws.exception()}")
    except Exception as e:
        logging.warning(f"Déconnexion joueur #{peer_id}: {e}")
    finally:
        client_info = connected_clients.get(ws)
        if client_info and client_info["hosted_game"]:
            game_name = client_info["hosted_game"]
            if game_name in active_games:
                del active_games[game_name]
                logging.info(f"🗑️ Partie '{game_name}' supprimée (hôte déconnecté).")
        if ws in connected_clients:
            del connected_clients[ws]
        logging.info(f"🔴 Joueur #{peer_id} déconnecté. Total connectés: {len(connected_clients)}")

    return ws

async def process_json_command(ws, peer_id, client_ip, data):
    cmd = data.get("cmd")
    
    if cmd == "register_game":
        game_name = data.get("game_name", f"Partie de #{peer_id}")
        map_path = data.get("map_path", "res://Scene/Main.tscn")
        password = data.get("password", "")
        max_players = data.get("max_players", 4)
        
        active_games[game_name] = {
            "host_id": peer_id,
            "host_ip": client_ip,
            "game_port": 9081,
            "map_path": map_path,
            "has_password": bool(password),
            "password": password,
            "max_players": max_players,
            "current_players": 1,
            "ws": ws
        }
        connected_clients[ws]["hosted_game"] = game_name
        logging.info(f"🎮 Partie enregistrée: '{game_name}' par #{peer_id} (Map: {map_path}, MDP: {'Oui' if password else 'Non'})")
        
        await ws.send_str(json.dumps({
            "event": "game_registered",
            "game_name": game_name,
            "host_id": peer_id
        }))

    elif cmd == "get_game_list":
        games_list = []
        for name, g in active_games.items():
            games_list.append({
                "name": name,
                "map": g["map_path"],
                "has_pwd": g["has_password"],
                "players": f"{g['current_players']}/{g['max_players']}"
            })
        await ws.send_str(json.dumps({
            "event": "game_list",
            "games": games_list
        }))

    elif cmd == "quick_match":
        found_game = None
        for name, g in active_games.items():
            if not g["has_password"] and g["current_players"] < g["max_players"]:
                found_game = g
                break
                
        if found_game:
            logging.info(f"⚡ Quick Match: #{peer_id} rejoint '{found_game['host_id']}'")
            await ws.send_str(json.dumps({
                "event": "match_found",
                "host_ip": found_game["host_ip"],
                "game_port": found_game["game_port"],
                "map_path": found_game["map_path"]
            }))
        else:
            await ws.send_str(json.dumps({
                "event": "no_match_found"
            }))

    elif cmd == "join_by_name":
        target_name = data.get("game_name", "")
        if target_name in active_games:
            g = active_games[target_name]
            await ws.send_str(json.dumps({
                "event": "match_found",
                "host_ip": g["host_ip"],
                "game_port": g["game_port"],
                "map_path": g["map_path"],
                "has_password": g["has_password"]
            }))
        else:
            await ws.send_str(json.dumps({
                "event": "game_not_found"
            }))

def create_app():
    app = web.Application()
    app.router.add_get("/", websocket_handler)
    app.router.add_get("/healthz", health_check)
    return app

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 9080))
    logging.info(f"🚀 AshZ Lobby Server démarré sur le port {port} (Compatible Render.com)")
    app = create_app()
    web.run_app(app, host="0.0.0.0", port=port)