"""
=============================================================================
 AshZ — Matchmaking & Lobby Server (WebSocket)
=============================================================================
Ce serveur gère la liste des parties en ligne, les codes de salons privés,
le Quick Play (Recherche Rapide) et le routage des joueurs vers les hôtes de jeu.

Pour lancer le serveur localement ou sur un VPS (Linux / Windows) :
  pip install websockets
  python lobby_server.py
=============================================================================
"""

import asyncio
import json
import logging

logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s: %(message)s")

PORT = int(os.environ.get('PORT', 9080))
HOST = "0.0.0.0"

active_games = {}
connected_clients = {}
next_peer_id = 2

async def handle_client(websocket):
    global next_peer_id
    peer_id = next_peer_id
    next_peer_id += 1
    
    client_ip = websocket.remote_address[0]
    connected_clients[websocket] = {"id": peer_id, "ip": client_ip, "hosted_game": None}
    logging.info(f"🟢 Nouveau joueur connecté: Peer #{peer_id} depuis {client_ip}")

    try:
        async for message in websocket:
            try:
                if isinstance(message, str):
                    data = json.loads(message)
                    await process_json_command(websocket, peer_id, client_ip, data)
            except Exception as e:
                logging.error(f"Erreur traitement message de #{peer_id}: {e}")

    except Exception as e:
        logging.warning(f"Connexion fermée avec #{peer_id}: {e}")
    finally:
        client_info = connected_clients.get(websocket)
        if client_info and client_info["hosted_game"]:
            game_name = client_info["hosted_game"]
            if game_name in active_games:
                del active_games[game_name]
                logging.info(f"🗑️ Partie '{game_name}' supprimée (hôte déconnecté).")
        if websocket in connected_clients:
            del connected_clients[websocket]
        logging.info(f"🔴 Joueur #{peer_id} déconnecté. Total connectés: {len(connected_clients)}")

async def process_json_command(websocket, peer_id, client_ip, data):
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
            "ws": websocket
        }
        connected_clients[websocket]["hosted_game"] = game_name
        logging.info(f"🎮 Partie enregistrée: '{game_name}' par #{peer_id} (Map: {map_path}, MDP: {'Oui' if password else 'Non'})")
        
        await websocket.send(json.dumps({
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
        await websocket.send(json.dumps({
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
            await websocket.send(json.dumps({
                "event": "match_found",
                "host_ip": found_game["host_ip"],
                "game_port": found_game["game_port"],
                "map_path": found_game["map_path"]
            }))
        else:
            await websocket.send(json.dumps({
                "event": "no_match_found"
            }))

    elif cmd == "join_by_name":
        target_name = data.get("game_name", "")
        if target_name in active_games:
            g = active_games[target_name]
            await websocket.send(json.dumps({
                "event": "match_found",
                "host_ip": g["host_ip"],
                "game_port": g["game_port"],
                "map_path": g["map_path"],
                "has_password": g["has_password"]
            }))
        else:
            await websocket.send(json.dumps({
                "event": "game_not_found"
            }))

async def main():
    try:
        import websockets
    except ImportError:
        print("Installation du module websockets...")
        import subprocess, sys
        subprocess.check_call([sys.executable, "-m", "pip", "install", "websockets"])
        import websockets

    logging.info(f"🚀 AshZ Matchmaking Lobby Server démarré sur {HOST}:{PORT}")
    logging.info(f"👉 En attente des connexions des joueurs AshZ...")
    
    async with websockets.serve(handle_client, HOST, PORT):
        await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())