"""
╔══════════════════════════════════════════════════════════════╗
║   DAWA — Douala AI Waze Alternative                         ║
║   Serveur principal — Port 5000                             ║
║   IA 100% locale · NLP · LSTM · A* · 0 FCFA/mois           ║
╚══════════════════════════════════════════════════════════════╝

LANCEMENT :
  python app.py

PUIS (autre terminal) :
  ngrok http 5000
"""

import sys
import os
import time
import threading
import random

# ─── S'assurer que le dossier courant est dans le path ────────
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from datetime import datetime

from dawa_core import (
    dawa_tick, dawa_chat, dawa_route, dawa_state, dawa_predict,
    traffic_engine, router, predictor, incident_manager, anomaly_detector,
    dawa_nlp, ZONES, GRAPH
)

# ─── Application Flask ────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=BASE_DIR, static_url_path="")
CORS(app, resources={r"/api/*": {"origins": "*"}})

# ─── Simulation trafic en arrière-plan (tick toutes les 3s) ──
def _bg_loop():
    while True:
        try:
            dawa_tick()
        except Exception as e:
            print(f"[DAWA] Tick error: {e}")
        time.sleep(3)

threading.Thread(target=_bg_loop, daemon=True).start()
print("[DAWA] Simulation trafic démarrée (tick 3s)")

# ─── Helpers ─────────────────────────────────────────────────
def ts():
    return datetime.now().isoformat()

def ok(data, **kw):
    return jsonify({"success": True, "data": data, **kw})

def err(msg, code=400):
    return jsonify({"success": False, "error": msg}), code

def get_hour_label():
    h = datetime.now().hour
    if 7 <= h < 9:   return "pointe matin (7h-9h)"
    if 17 <= h < 20: return "pointe soir (17h-20h)"
    return "hors pointe"

# ════════════════════════════════════════════════════
#  INTERFACE — PAGE PRINCIPALE
# ════════════════════════════════════════════════════

@app.route("/")
@app.route("/index.html")
def index():
    return send_from_directory(BASE_DIR, "index.html")

# ════════════════════════════════════════════════════
#  SYSTÈME
# ════════════════════════════════════════════════════

@app.route("/api/init")
def api_init():
    """Single endpoint that returns ALL data needed for first load.
    Eliminates 5 round trips → 1 round trip. Critical for ngrok performance."""
    import random as _rnd
    s   = traffic_engine.get_summary()
    key_types = {"commercial", "administratif", "carrefour"}
    zones_data = []
    for z in traffic_engine.state.values():
        zone = dict(z)
        zone["congestion"] = round(zone["congestion"], 1)
        zone["isKey"]      = ZONES.get(zone["id"], {}).get("type") in key_types
        zone["district"]   = "Douala"
        zones_data.append(zone)

    pred = dawa_predict()

    cameras_out = []
    for c in CAMERAS:
        cam = dict(c)
        z   = traffic_engine.state.get(c["zone"], {})
        cam["vehicles"]   = int(z.get("vehicles", 0) * 0.15 + _rnd.randint(0, 8)) if cam["status"] == "ACTIVE" else 0
        cam["congestion"] = round(z.get("congestion", 0), 1)
        cam["lastFrame"]  = ts()
        cameras_out.append(cam)

    return jsonify({
        "success": True,
        "timestamp": ts(),
        "traffic": {
            "zones":   zones_data,
            "summary": s,
        },
        "predictions": pred,
        "incidents":   incident_manager.incidents[:20],
        "cameras":     cameras_out,
        "pois":        POIS,
        "anomalies":   anomaly_detector.detect(traffic_engine.state),
        "weather":     {"icon":"☀️","temp":33,"city":"Douala","impact":"Normal","humidity":72},
    })


@app.route("/api/health")
def health():
    s = traffic_engine.get_summary()
    return jsonify({
        "status":    "OK",
        "name":      "DAWA — Douala AI Waze Alternative",
        "version":   "3.0.0",
        "ia":        "DAWA-LSTM+NLP (100% local, gratuit, aucune API externe)",
        "city":      "Douala, Cameroun",
        "heure":     get_hour_label(),
        "timestamp": ts(),
        **s
    })

# ════════════════════════════════════════════════════
#  TRAFIC
# ════════════════════════════════════════════════════

@app.route("/api/traffic/current")
def traffic_current():
    state = dawa_state()
    # Enrichir chaque zone avec isKey et district
    key_types = {"commercial", "administratif", "carrefour"}
    enriched = []
    for z in state.get("zones", []):
        zone = dict(z)
        zone["congestion"] = round(zone.get("congestion", 0), 1)
        zone["isKey"] = ZONES.get(zone["id"], {}).get("type") in key_types
        zone["district"] = "Douala"
        enriched.append(zone)
    state["zones"] = enriched
    return ok(state)

@app.route("/api/traffic/predict")
@app.route("/api/traffic/predict/<zone_id>")
def traffic_predict(zone_id=None):
    return ok(dawa_predict())

@app.route("/api/traffic/history")
def traffic_history():
    hist = list(traffic_engine.history)
    return ok(hist, count=len(hist))

@app.route("/api/traffic/summary")
def traffic_summary():
    return ok(traffic_engine.get_summary())

# ════════════════════════════════════════════════════
#  ZONES
# ════════════════════════════════════════════════════

@app.route("/api/zones")
def zones():
    key_types = {"commercial", "administratif", "carrefour"}
    data = []
    for z in traffic_engine.state.values():
        zone = dict(z)
        zone["congestion"] = round(zone["congestion"], 1)
        zone["isKey"] = ZONES.get(zone["id"], {}).get("type") in key_types
        zone["district"] = "Douala"
        data.append(zone)
    return ok(data, count=len(data))

@app.route("/api/zones/key")
def zones_key():
    key_types = {"commercial", "administratif", "carrefour"}
    data = [z for z in traffic_engine.state.values()
            if ZONES.get(z["id"], {}).get("type") in key_types]
    return ok(data, count=len(data))

@app.route("/api/zones/<zone_id>")
def zone_detail(zone_id):
    z = traffic_engine.state.get(zone_id)
    if not z:
        return err(f"Zone '{zone_id}' introuvable", 404)
    pred = dawa_predict()
    neighbors = [
        {
            "id": nb,
            "name": ZONES.get(nb, {}).get("name", nb.upper()),
            "congestion": traffic_engine.state.get(nb, {}).get("congestion", 0)
        }
        for nb in GRAPH.get(zone_id, {})
    ]
    return ok({**z, "prediction": pred, "neighbors": neighbors})

# ════════════════════════════════════════════════════
#  ITINÉRAIRE A*
# ════════════════════════════════════════════════════

@app.route("/api/route")
def route_calc():
    frm = request.args.get("from", "").strip()
    to  = request.args.get("to",   "").strip()
    emg = request.args.get("emergency", "0") == "1"

    if not frm or not to:
        return err("Paramètres requis : ?from=zoneId&to=zoneId")
    if frm not in ZONES:
        return err(f"Zone de départ '{frm}' inconnue", 404)
    if to not in ZONES:
        return err(f"Zone d'arrivée '{to}' inconnue", 404)
    if frm == to:
        return err("Départ et arrivée identiques")

    result = dawa_route(frm, to)
    if not result:
        return err("Aucune route trouvée entre ces zones", 404)

    alts = router.find_alternatives(frm, to, result["path"])
    result["alternatives"] = alts
    result["from_name"]    = ZONES[frm]["name"]
    result["to_name"]      = ZONES[to]["name"]
    result["emergency"]    = emg

    if emg:
        result["time_min"] = max(2, int(result.get("time_min", 10) * 0.6))

    result["pathDetails"] = [{
        "id":         p["id"],
        "name":       p["name"],
        "congestion": p["congestion"],
        "status":     p["status"],
        "coords":     {"lat": p["lat"], "lng": p["lng"]},
    } for p in result.get("path_details", [])]

    return ok(result)

# ════════════════════════════════════════════════════
#  CHAT IA DAWA
# ════════════════════════════════════════════════════

@app.route("/api/chat", methods=["POST"])
def chat():
    body    = request.get_json() or {}
    message = body.get("message", "").strip()
    if not message:
        return err("Le champ 'message' est requis")

    response = dawa_chat(message)

    suggestions = ["Trafic global Douala ?", "Prévisions 30 min ?", "Conseils contre les bouchons"]
    state = traffic_engine.state
    blocked = [z["name"] for z in state.values() if z.get("congestion", 0) > 75]
    fluides = [z["name"] for z in state.values() if z.get("congestion", 0) < 30]
    if blocked:
        suggestions.insert(0, f"Alternative à {blocked[0]} ?")
    if fluides:
        suggestions.insert(1, f"Via {fluides[0]} c'est fluide ?")

    return jsonify({
        "success":     True,
        "response":    response,
        "ia":          "DAWA-NLP v3.0 (100% local · gratuit · aucune API externe)",
        "suggestions": suggestions[:4],
        "heure":       get_hour_label(),
        "timestamp":   ts(),
    })

# ════════════════════════════════════════════════════
#  INCIDENTS
# ════════════════════════════════════════════════════

@app.route("/api/incidents")
def get_incidents():
    return ok(incident_manager.incidents, count=len(incident_manager.incidents))

@app.route("/api/incidents/active")
def get_incidents_active():
    data = incident_manager.get_active()
    return ok(data, count=len(data))

@app.route("/api/incidents", methods=["POST"])
def create_incident():
    body  = request.get_json() or {}
    zone  = body.get("zone", "")
    type_ = body.get("type", "INCIDENT")
    desc  = body.get("description", "Signalement utilisateur")
    sev   = body.get("severity", "MEDIUM")
    if not zone:
        return err("Le champ 'zone' est requis")
    inc = incident_manager.add_manual(type_, zone, desc, sev)
    return ok(inc), 201

@app.route("/api/incidents/<inc_id>/resolve", methods=["PATCH"])
def resolve_incident(inc_id):
    inc = incident_manager.resolve(inc_id)
    if not inc:
        return err("Incident introuvable", 404)
    return ok(inc)

@app.route("/api/incidents/<inc_id>/upvote", methods=["POST"])
def upvote_incident(inc_id):
    for inc in incident_manager.incidents:
        if inc["id"] == inc_id:
            inc["upvotes"] = inc.get("upvotes", 0) + 1
            return ok(inc)
    return err("Incident introuvable", 404)

# ════════════════════════════════════════════════════
#  URGENCES
# ════════════════════════════════════════════════════

@app.route("/api/emergency/trigger", methods=["POST"])
def trigger_emergency():
    body     = request.get_json() or {}
    emg_type = body.get("type", "AMBULANCE")
    from_z   = body.get("fromZone", "ndokoti")
    to_z     = body.get("toZone",   "bonanjo")
    priority = body.get("priority", "HAUTE")

    route_res = dawa_route(from_z, to_z)
    eta = int((route_res["time_min"] if route_res else 10) * 0.6)
    eta = max(2, eta)

    emg = {
        "id":             f"EMG-{int(time.time()*1000)}",
        "type":           emg_type,
        "fromZone":       from_z,
        "toZone":         to_z,
        "fromName":       ZONES.get(from_z, {}).get("name", from_z.upper()),
        "toName":         ZONES.get(to_z,   {}).get("name", to_z.upper()),
        "priority":       priority,
        "status":         "ACTIVE",
        "etaMinutes":     eta,
        "route":          route_res,
        "policeNotified": True,
        "lightsCleared":  True,
        "startedAt":      ts(),
    }
    return ok(emg), 201

# ════════════════════════════════════════════════════
#  ANOMALIES
# ════════════════════════════════════════════════════

@app.route("/api/anomalies")
def anomalies():
    data = anomaly_detector.detect(traffic_engine.state)
    return ok(data, count=len(data))

# ════════════════════════════════════════════════════
#  CAMÉRAS
# ════════════════════════════════════════════════════

CAMERAS = [
    {"id":"CAM-01","name":"Akwa Centre",     "zone":"akwa",    "lat":4.0534,"lng":9.6985,"status":"ACTIVE",   "model":"RT-DETR v2","fps":30},
    {"id":"CAM-02","name":"Bonanjo Rue 1",   "zone":"bonanjo", "lat":4.0456,"lng":9.7023,"status":"ACTIVE",   "model":"YOLOv8",    "fps":25},
    {"id":"CAM-03","name":"Ndokoti Carref.", "zone":"ndokoti", "lat":4.0612,"lng":9.7210,"status":"ACTIVE",   "model":"RT-DETR v2","fps":30},
    {"id":"CAM-04","name":"Deido Nord",      "zone":"deido",   "lat":4.0680,"lng":9.7080,"status":"ACTIVE",   "model":"YOLOv8",    "fps":25},
    {"id":"CAM-05","name":"Bepanda Marché",  "zone":"bepanda", "lat":4.0720,"lng":9.7350,"status":"ACTIVE",   "model":"RT-DETR v2","fps":30},
    {"id":"CAM-06","name":"Bonabéri Pont",   "zone":"bonaberi","lat":4.0780,"lng":9.6580,"status":"INACTIVE", "model":"RT-DETR v2","fps":0},
]

@app.route("/api/cameras")
def cameras():
    out = []
    for c in CAMERAS:
        cam = dict(c)
        z   = traffic_engine.state.get(c["zone"], {})
        cam["vehicles"]   = int(z.get("vehicles", 0) * 0.15 + random.randint(0, 8)) if cam["status"] == "ACTIVE" else 0
        cam["congestion"] = z.get("congestion", 0)
        cam["lastFrame"]  = ts()
        out.append(cam)
    return ok(out, count=len(out))

# ════════════════════════════════════════════════════
#  POINTS D'INTÉRÊT
# ════════════════════════════════════════════════════

POIS = [
    {"id":"poi-1","name":"Hôpital Général de Douala",    "type":"hospital","lat":4.0512,"lng":9.7050,"zone":"akwa",    "phone":"+237233421234","hours":"24h/24"},
    {"id":"poi-2","name":"Commissariat Central Bonanjo", "type":"police",  "lat":4.0490,"lng":9.7010,"zone":"bonanjo", "phone":"+237233430000","hours":"24h/24"},
    {"id":"poi-3","name":"Station Total Akwa",            "type":"fuel",   "lat":4.0545,"lng":9.6995,"zone":"akwa",    "price_xaf":750,"hours":"06h-23h"},
    {"id":"poi-4","name":"Aéroport International Douala","type":"airport", "lat":4.0061,"lng":9.7193,"zone":"logbaba"},
    {"id":"poi-5","name":"Port Autonome de Douala",       "type":"port",   "lat":4.0403,"lng":9.6884,"zone":"bonanjo"},
    {"id":"poi-6","name":"Marché Central",                "type":"market", "lat":4.0580,"lng":9.7100,"zone":"akwa",    "hours":"06h-20h"},
]

@app.route("/api/pois")
def pois():
    return ok(POIS, count=len(POIS))

@app.route("/api/pois/<poi_type>")
def pois_by_type(poi_type):
    data = [p for p in POIS if p["type"] == poi_type]
    return ok(data, count=len(data))

# ════════════════════════════════════════════════════
#  MÉTÉO
# ════════════════════════════════════════════════════

@app.route("/api/weather/current")
def weather():
    h = datetime.now().hour
    if   6  <= h < 12: w = {"icon":"☀️", "temp":30,"humidity":70,"desc":"Ensoleillé","impact":"Normal","speedReduction":0}
    elif 12 <= h < 16: w = {"icon":"⛅", "temp":28,"humidity":78,"desc":"Partiellement nuageux","impact":"Faible","speedReduction":5}
    elif 16 <= h < 19: w = {"icon":"🌧️","temp":25,"humidity":88,"desc":"Risque pluie (typique Douala)","impact":"Élevé","speedReduction":20}
    else:               w = {"icon":"🌙","temp":24,"humidity":80,"desc":"Nuit fraîche","impact":"Normal","speedReduction":0}
    w.update({"city": "Douala", "timestamp": ts()})
    return ok(w)

# ════════════════════════════════════════════════════
#  STATS
# ════════════════════════════════════════════════════

@app.route("/api/stats")
def stats():
    s   = traffic_engine.get_summary()
    zs  = list(traffic_engine.state.values())
    bsy = max(zs, key=lambda z: z.get("congestion", 0))
    fst = max(zs, key=lambda z: z.get("speed", 0))
    return ok({
        **s,
        "busiestZone": bsy["name"],
        "fastestZone": fst["name"],
        "totalZones":  len(zs),
        "cameras":     {"total": len(CAMERAS), "active": sum(1 for c in CAMERAS if c["status"] == "ACTIVE")},
        "incidents":   {"total": len(incident_manager.incidents), "active": len(incident_manager.get_active())},
        "ia_model":    "DAWA-LSTM+NLP v3.0 — 100% local · 0 FCFA/mois · aucune API externe",
        "heure":       get_hour_label(),
        "timestamp":   ts(),
    })

# ════════════════════════════════════════════════════
#  AUTH DÉMO
# ════════════════════════════════════════════════════

USERS = [
    {"id":"u1","name":"Admin Système",  "email":"admin@dawa.cm",  "password":"admin123",  "role":"ADMIN",  "station":"Centre de Contrôle"},
    {"id":"u2","name":"Officier Kamga", "email":"police@dawa.cm", "password":"police123", "role":"POLICE", "badge":"CM-2847"},
]

@app.route("/api/auth/login", methods=["POST"])
def login():
    import base64
    import json as _json
    body = request.get_json() or {}
    user = next((u for u in USERS
                 if u["email"].lower() == body.get("email", "").lower()
                 and u["password"] == body.get("password", "")), None)
    if not user:
        return jsonify({"success": False, "error": "Identifiants incorrects", "hint": "admin@dawa.cm / admin123"}), 401
    token = "dst." + base64.b64encode(_json.dumps({"id": user["id"], "role": user["role"]}).encode()).decode() + ".sig"
    return jsonify({"success": True, "token": token,
                    "user": {k: user[k] for k in ("id", "name", "email", "role") if k in user}})

# ════════════════════════════════════════════════════
#  LANCEMENT
# ════════════════════════════════════════════════════

if __name__ == "__main__":
    print("""
    ╔══════════════════════════════════════════════════════════╗
    ║   🤖  DAWA — Douala AI Waze Alternative  v3.0          ║
    ║   IA 100% locale · NLP · LSTM · A* · Gratuit           ║
    ╠══════════════════════════════════════════════════════════╣
    ║   🌐  Local  : http://localhost:5000                    ║
    ║   🌍  Public : via ngrok (autre terminal)               ║
    ║   💬  POST   /api/chat   ← Chat IA DAWA                 ║
    ║   🗺️   GET    /api/route?from=akwa&to=yassa             ║
    ║   🔮  GET    /api/traffic/predict                       ║
    ║   🩺  GET    /api/health                                ║
    ╚══════════════════════════════════════════════════════════╝
    """)
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)