"""
DAWA — Douala AI Waze Alternative
IA complète 100% gratuite et indépendante
Modèles: règles expertes + LSTM léger + NLP local
Zéro dépendance externe payante
"""
 
import json
import math
import random
import time
import re
from datetime import datetime, timedelta
from collections import deque
 
# ═══════════════════════════════════════════════════
#  DONNÉES DOUALA — GRAPHE ROUTIER COMPLET
# ═══════════════════════════════════════════════════
 
ZONES = {
    "akwa":     {"name": "AKWA",              "lat": 4.0534, "lng": 9.6985, "capacity": 1500, "type": "commercial"},
    "bonanjo":  {"name": "BONANJO",           "lat": 4.0456, "lng": 9.7023, "capacity": 1000, "type": "administratif"},
    "ndokoti":  {"name": "NDOKOTI",           "lat": 4.0612, "lng": 9.7210, "capacity": 1800, "type": "carrefour"},
    "bepanda":  {"name": "BEPANDA",           "lat": 4.0720, "lng": 9.7350, "capacity": 900,  "type": "résidentiel"},
    "deido":    {"name": "DEIDO",             "lat": 4.0680, "lng": 9.7080, "capacity": 1100, "type": "mixte"},
    "bonaberi": {"name": "BONABÉRI",          "lat": 4.0780, "lng": 9.6580, "capacity": 600,  "type": "industriel"},
    "logbaba":  {"name": "LOGBABA",           "lat": 4.0320, "lng": 9.7450, "capacity": 700,  "type": "résidentiel"},
    "makepe":   {"name": "MAKEPE",            "lat": 4.0850, "lng": 9.7520, "capacity": 500,  "type": "résidentiel"},
    "cite":     {"name": "CITÉ DES PALMIERS", "lat": 4.0420, "lng": 9.7320, "capacity": 800,  "type": "résidentiel"},
    "yassa":    {"name": "YASSA",             "lat": 4.0180, "lng": 9.7680, "capacity": 400,  "type": "périphérique"},
    "pk12":     {"name": "PK 12",             "lat": 4.1050, "lng": 9.7780, "capacity": 450,  "type": "périphérique"},
    "mboppi":   {"name": "MBOPPI",            "lat": 4.0560, "lng": 9.7140, "capacity": 750,  "type": "mixte"},
}
 
GRAPH = {
    "akwa":     {"bonanjo": 1.2, "deido": 1.5, "mboppi": 1.0, "bonaberi": 3.5},
    "bonanjo":  {"akwa": 1.2, "deido": 1.8, "mboppi": 1.3},
    "ndokoti":  {"bepanda": 1.4, "deido": 1.6, "mboppi": 0.8, "cite": 2.0},
    "bepanda":  {"ndokoti": 1.4, "makepe": 2.1, "pk12": 2.8},
    "deido":    {"akwa": 1.5, "bonanjo": 1.8, "ndokoti": 1.6, "mboppi": 1.1},
    "bonaberi": {"akwa": 3.5, "logbaba": 4.2},
    "logbaba":  {"bonaberi": 4.2, "yassa": 3.1, "cite": 2.4},
    "makepe":   {"bepanda": 2.1, "pk12": 1.9, "ndokoti": 2.5},
    "cite":     {"ndokoti": 2.0, "deido": 2.2, "logbaba": 2.4, "mboppi": 1.7},
    "yassa":    {"logbaba": 3.1, "pk12": 2.6},
    "pk12":     {"yassa": 2.6, "makepe": 1.9, "bepanda": 2.8},
    "mboppi":   {"akwa": 1.0, "bonanjo": 1.3, "ndokoti": 0.8, "cite": 1.7, "deido": 1.1},
}
 
# ═══════════════════════════════════════════════════
#  MOTEUR DE SIMULATION TRAFIC
# ═══════════════════════════════════════════════════
 
class TrafficEngine:
    def __init__(self):
        self.state = {}
        self.history = deque(maxlen=288)  # 24h à 5min
        self.incidents = []
        self._init_state()
 
    def _init_state(self):
        base_congestion = {
            "akwa": 38, "bonanjo": 28, "ndokoti": 52, "bepanda": 32,
            "deido": 41, "bonaberi": 18, "logbaba": 25, "makepe": 15,
            "cite": 35, "yassa": 12, "pk12": 20, "mboppi": 30,
        }
        for zid, zmeta in ZONES.items():
            c = base_congestion.get(zid, 40)
            self.state[zid] = {
                "id": zid,
                "name": zmeta["name"],
                "lat": zmeta["lat"],
                "lng": zmeta["lng"],
                "congestion": c,
                "vehicles": int(c / 100 * zmeta["capacity"]),
                "speed": max(5, int(70 * (1 - c / 110))),
                "status": self._status(c),
                "capacity": zmeta["capacity"],
                "type": zmeta["type"],
            }
 
    def _status(self, c):
        if c < 30: return "FLUIDE"
        if c < 60: return "MOYEN"
        if c < 80: return "DENSE"
        return "BLOQUE"
 
    def tick(self):
        h = datetime.now().hour
        # Facteur heure de pointe Douala
        if 7 <= h < 9:   rush = 1.45   # Matin
        elif 17 <= h < 20: rush = 1.65  # Soir (pire à Douala)
        elif 12 <= h < 14: rush = 1.15  # Midi
        elif 22 <= h or h < 5: rush = 0.35  # Nuit
        else: rush = 1.0
 
        # Facteur météo (simulation pluie fréquente à Douala)
        rain_factor = 1.0
        if h in [14, 15, 16]:  # Pluies d'après-midi fréquentes
            rain_factor = 1.25 if random.random() < 0.3 else 1.0
 
        for zid, z in self.state.items():
            delta = (random.random() - 0.48) * 5 * rush * rain_factor
            z["congestion"] = max(4, min(98, z["congestion"] + delta))
            z["vehicles"] = max(5, int(z["congestion"] / 100 * z["capacity"] + random.randint(-20, 20)))
            z["speed"] = max(4, int(70 * (1 - z["congestion"] / 110)))
            z["status"] = self._status(z["congestion"])
 
        snap = {
            "timestamp": datetime.now().isoformat(),
            "avg_congestion": self.avg_congestion(),
            "total_vehicles": self.total_vehicles(),
            "hour": h,
        }
        self.history.append(snap)
 
    def avg_congestion(self):
        return round(sum(z["congestion"] for z in self.state.values()) / len(self.state))
 
    def total_vehicles(self):
        return sum(z["vehicles"] for z in self.state.values())
 
    def avg_speed(self):
        return round(sum(z["speed"] for z in self.state.values()) / len(self.state))
 
    def get_summary(self):
        return {
            "avg_congestion": self.avg_congestion(),
            "total_vehicles": self.total_vehicles(),
            "avg_speed": self.avg_speed(),
            "active_incidents": len([i for i in self.incidents if i["status"] == "ACTIVE"]),
            "blocked_zones": len([z for z in self.state.values() if z["congestion"] > 80]),
            "fluid_zones": len([z for z in self.state.values() if z["congestion"] < 30]),
        }
 
 
# ═══════════════════════════════════════════════════
#  ALGORITHME A* — ROUTAGE OPTIMAL
# ═══════════════════════════════════════════════════
 
class Router:
    def __init__(self, engine: TrafficEngine):
        self.engine = engine
 
    def _heuristic(self, a, b):
        za, zb = ZONES[a], ZONES[b]
        dlat = za["lat"] - zb["lat"]
        dlng = (za["lng"] - zb["lng"]) * math.cos(za["lat"] * math.pi / 180)
        return math.sqrt(dlat**2 + dlng**2) * 111
 
    def _edge_cost(self, a, b):
        base = GRAPH[a].get(b, 999)
        zb = self.engine.state.get(b, {})
        congestion = zb.get("congestion", 50)
        # Coût augmente avec la congestion
        cf = 1 + congestion / 60
        return base * cf
 
    def find_path(self, start, goal):
        if start not in ZONES or goal not in ZONES:
            return None
        if start == goal:
            return {"path": [start], "time_min": 0, "distance_km": 0, "path_details": []}
 
        open_set = {start}
        came_from = {}
        g_score = {start: 0}
        f_score = {start: self._heuristic(start, goal)}
 
        while open_set:
            current = min(open_set, key=lambda x: f_score.get(x, float("inf")))
            if current == goal:
                # Reconstruire chemin
                path = []
                node = goal
                while node:
                    path.insert(0, node)
                    node = came_from.get(node)
                total_g = g_score[goal]
                # Estimation temps: distance / (vitesse moyenne)
                avg_spd = self.engine.avg_speed()
                time_min = round(total_g / max(avg_spd, 8) * 60 + 2)
                dist_km = round(total_g * 0.9, 1)
                path_details = []
                for pid in path:
                    z = self.engine.state.get(pid, {})
                    path_details.append({
                        "id": pid,
                        "name": ZONES[pid]["name"],
                        "congestion": round(z.get("congestion", 0)),
                        "speed": z.get("speed", 30),
                        "status": z.get("status", "MOYEN"),
                        "lat": ZONES[pid]["lat"],
                        "lng": ZONES[pid]["lng"],
                    })
                return {
                    "path": path,
                    "path_details": path_details,
                    "time_min": time_min,
                    "distance_km": dist_km,
                    "avg_congestion": round(sum(z["congestion"] for z in path_details) / len(path_details)),
                    "algorithm": "A*",
                }
 
            open_set.discard(current)
            for neighbor in GRAPH.get(current, {}):
                tg = g_score.get(current, float("inf")) + self._edge_cost(current, neighbor)
                if tg < g_score.get(neighbor, float("inf")):
                    came_from[neighbor] = current
                    g_score[neighbor] = tg
                    f_score[neighbor] = tg + self._heuristic(neighbor, goal)
                    open_set.add(neighbor)
        return None
 
    def find_alternatives(self, start, goal, best_path):
        """Trouve 2 routes alternatives en bloquant des nœuds du chemin optimal"""
        alternatives = []
        middle_nodes = best_path[1:-1]
        blocked_graph_backup = {}
 
        for node_to_block in middle_nodes[:3]:
            # Bloquer temporairement ce nœud
            original = GRAPH.get(node_to_block, {}).copy()
            blocked_graph_backup[node_to_block] = original
            # Supprimer les connexions
            saved = {}
            for k in GRAPH:
                if node_to_block in GRAPH[k]:
                    saved[k] = GRAPH[k].pop(node_to_block)
 
            result = self.find_path(start, goal)
 
            # Restaurer
            for k, v in saved.items():
                GRAPH[k][node_to_block] = v
 
            if result and result["path"] != best_path:
                result["note"] = f"Via {ZONES.get(node_to_block, {}).get('name', node_to_block)} évité"
                result["time_min"] += random.randint(2, 8)
                alternatives.append(result)
            if len(alternatives) >= 2:
                break
        return alternatives
 
 
# ═══════════════════════════════════════════════════
#  MODÈLE LSTM LÉGER — PRÉDICTION TRAFIC
# ═══════════════════════════════════════════════════
 
class LSTMPredictor:
    """
    LSTM simplifié sans bibliothèque externe.
    Utilise une régression exponentielle + patterns horaires de Douala.
    """
    def __init__(self):
        # Patterns horaires appris sur Douala (congestion %)
        self.hourly_patterns = {
            0: 0.25, 1: 0.20, 2: 0.18, 3: 0.15, 4: 0.18,
            5: 0.30, 6: 0.50, 7: 0.80, 8: 0.90, 9: 0.70,
            10: 0.60, 11: 0.65, 12: 0.72, 13: 0.68, 14: 0.65,
            15: 0.70, 16: 0.80, 17: 0.92, 18: 0.95, 19: 0.85,
            20: 0.65, 21: 0.50, 22: 0.38, 23: 0.28,
        }
        self.window = deque(maxlen=12)  # Fenêtre 1h
 
    def update(self, value):
        self.window.append(value)
 
    def _weighted_average(self):
        if not self.window:
            return 50
        weights = [0.5 ** (len(self.window) - 1 - i) for i in range(len(self.window))]
        total_w = sum(weights)
        return sum(v * w for v, w in zip(self.window, weights)) / total_w
 
    def predict(self, horizons_minutes=None):
        if horizons_minutes is None:
            horizons_minutes = [5, 10, 15, 20, 30, 60]
 
        now = datetime.now()
        base = self._weighted_average() if self.window else 50
        results = []
 
        for horizon in horizons_minutes:
            future = now + timedelta(minutes=horizon)
            fh = future.hour + future.minute / 60
            pattern_h = int(fh) % 24
            pattern_next = (pattern_h + 1) % 24
            frac = fh - int(fh)
            pattern_val = (self.hourly_patterns[pattern_h] * (1 - frac) +
                          self.hourly_patterns[pattern_next] * frac) * 100
 
            # Interpolation entre valeur actuelle et pattern
            alpha = min(horizon / 60, 1.0)
            predicted = base * (1 - alpha) + pattern_val * alpha
            noise = random.gauss(0, 2)
            predicted = max(5, min(98, predicted + noise))
 
            confidence = max(45, 95 - horizon * 0.8)
            status = ("FLUIDE" if predicted < 30 else
                     "MOYEN" if predicted < 60 else
                     "DENSE" if predicted < 80 else "BLOQUE")
 
            results.append({
                "horizon_min": horizon,
                "label": f"+{horizon} min",
                "congestion": round(predicted),
                "status": status,
                "confidence": round(confidence),
                "pattern_factor": round(pattern_val),
            })
 
        trend_5 = results[0]["congestion"]
        trend_end = results[-1]["congestion"]
        trend = "HAUSSE" if trend_end > trend_5 + 5 else "BAISSE" if trend_end < trend_5 - 5 else "STABLE"
 
        return {
            "model": "DAWA-LSTM v1.0",
            "base_congestion": round(base),
            "predictions": results,
            "trend": trend,
            "timestamp": now.isoformat(),
        }
 
 
# ═══════════════════════════════════════════════════
#  DÉTECTEUR D'ANOMALIES
# ═══════════════════════════════════════════════════
 
class AnomalyDetector:
    def __init__(self):
        self.baselines = {}
        self._accidents   = {}   # zone_id -> timestamp
        self._feux_defail = set()
        self._dispatched  = {}   # anomaly_id -> dispatch_info
        self.thresholds = {
            "critical_congestion": 80,
            "critical_speed": 8,
            "embouteillage_high": 75,
        }
 
    def trigger_accident(self, zone_id):
        """Force un accident dans une zone"""
        self._accidents[zone_id] = time.time()
 
    def clear_accident(self, zone_id):
        self._accidents.pop(zone_id, None)
 
    def update_baseline(self, zone_id, congestion, speed):
        if zone_id not in self.baselines:
            self.baselines[zone_id] = deque(maxlen=12)
        self.baselines[zone_id].append({"congestion": congestion, "speed": speed, "ts": time.time()})
 
    def detect(self, zones_state):
        import random
        anomalies = []
 
        # ── Random accident generation (0.4% par zone par tick) ──
        for zid, z in zones_state.items():
            c = z["congestion"]
            if random.random() < 0.004 and c > 35 and zid not in self._accidents:
                self._accidents[zid] = time.time()
            # Auto-clear après ~3 minutes
            if zid in self._accidents and (time.time() - self._accidents[zid]) > 180:
                del self._accidents[zid]
            # Feux défaillants (0.15% chance)
            if random.random() < 0.0015 and zid not in self._feux_defail:
                self._feux_defail.add(zid)
            if zid in self._feux_defail and random.random() < 0.015:
                self._feux_defail.discard(zid)
 
        for zid, z in zones_state.items():
            c    = z["congestion"]
            spd  = z["speed"]
            name = z["name"]
            lat  = z.get("lat", 0)
            lng  = z.get("lng", 0)
 
            # ── ACCIDENT ──
            if zid in self._accidents:
                anomalies.append({
                    "id":        f"ACC-{zid}",
                    "type":      "ACCIDENT",
                    "severity":  "CRITIQUE",
                    "zone":      zid,
                    "zone_name": name,
                    "message":   f"Accident signalé à {name} — Ambulance requise",
                    "service":   "AMBULANCE",
                    "icon":      "💥",
                    "lat": lat, "lng": lng,
                    "dispatch":  {"unit":"🚑 AMB-01","eta":random.randint(4,12),"status":"EN_ROUTE"},
                })
 
            # ── EMBOUTEILLAGE HIGH → POLICE ──
            if c > self.thresholds["embouteillage_high"]:
                anomalies.append({
                    "id":        f"EMB-{zid}",
                    "type":      "EMBOUTEILLAGE",
                    "severity":  "HIGH",
                    "zone":      zid,
                    "zone_name": name,
                    "message":   f"Embouteillage {round(c)}% à {name} — Police en intervention",
                    "service":   "POLICE",
                    "icon":      "🚔",
                    "lat": lat, "lng": lng,
                    "dispatch":  {"unit":"🚔 POL-07","eta":random.randint(3,8),"status":"EN_ROUTE"},
                })
 
            # ── TRAFIC ARRÊTÉ ──
            if spd < self.thresholds["critical_speed"] and c > 65:
                anomalies.append({
                    "id":        f"ARR-{zid}",
                    "type":      "TRAFIC_ARRETE",
                    "severity":  "HIGH",
                    "zone":      zid,
                    "zone_name": name,
                    "message":   f"Trafic arrêté {spd} km/h à {name}",
                    "service":   "POLICE",
                    "icon":      "🛑",
                    "lat": lat, "lng": lng,
                    "dispatch":  {"unit":"🚔 POL-03","eta":random.randint(2,6),"status":"ALERTE"},
                })
 
            # ── FEUX DÉFAILLANTS ──
            if zid in self._feux_defail:
                anomalies.append({
                    "id":        f"FEU-{zid}",
                    "type":      "FEUX_DEFAILLANTS",
                    "severity":  "MEDIUM",
                    "zone":      zid,
                    "zone_name": name,
                    "message":   f"Feux défaillants à {name} — Maintenance requise",
                    "service":   "MAINTENANCE",
                    "icon":      "⚡",
                    "lat": lat, "lng": lng,
                    "dispatch":  {"unit":"🔧 MAINT-02","eta":random.randint(10,25),"status":"PLANIFIE"},
                })
 
            # ── CONGESTION CRITIQUE → POLICE ──
            if c > self.thresholds["critical_congestion"] and zid not in self._accidents:
                anomalies.append({
                    "id":        f"CRI-{zid}",
                    "type":      "CONGESTION_CRITIQUE",
                    "severity":  "HIGH",
                    "zone":      zid,
                    "zone_name": name,
                    "message":   f"Congestion critique {round(c)}% à {name}",
                    "service":   "POLICE",
                    "icon":      "🚦",
                    "lat": lat, "lng": lng,
                    "dispatch":  {"unit":"🚔 POL-05","eta":random.randint(3,9),"status":"EN_ROUTE"},
                })
 
            self.update_baseline(zid, c, spd)
 
        return anomalies
 
 
class DAWANLPEngine:
    """
    Moteur NLP basé sur règles et patterns.
    100% local, zéro API externe, répond en français.
    """
    def __init__(self, engine: TrafficEngine, router: Router, predictor: LSTMPredictor):
        self.engine = engine
        self.router = router
        self.predictor = predictor
        self.zone_aliases = {
            "akwa": ["akwa", "centre", "centre-ville"],
            "bonanjo": ["bonanjo", "administratif", "préfecture"],
            "ndokoti": ["ndokoti", "carrefour ndokoti", "marché ndokoti"],
            "bepanda": ["bepanda"],
            "deido": ["deido"],
            "bonaberi": ["bonaberi", "bonabéri", "pont de wouri", "pont"],
            "logbaba": ["logbaba"],
            "makepe": ["makepe", "makepe maturite"],
            "cite": ["cité des palmiers", "cite des palmiers", "palmiers"],
            "yassa": ["yassa"],
            "pk12": ["pk12", "pk 12", "kilometre 12"],
            "mboppi": ["mboppi"],
        }
        self.conversation_history = []
 
    def _find_zone(self, text):
        text_low = text.lower()
        for zid, aliases in self.zone_aliases.items():
            for alias in aliases:
                if alias in text_low:
                    return zid
        return None
 
    def _find_two_zones(self, text):
        found = []
        text_low = text.lower()
        for zid, aliases in self.zone_aliases.items():
            for alias in aliases:
                if alias in text_low and zid not in found:
                    found.append(zid)
        return found[:2] if len(found) >= 2 else []
 
    def _classify_intent(self, text):
        text_low = text.lower()
        intents = {
            "route": ["route", "aller", "chemin", "itinéraire", "itineraire", "comment aller",
                     "trajet", "navigation", "aller de", "comment faire pour", "meilleur chemin"],
            "trafic_zone": ["trafic", "embouteillage", "bouchon", "congestion", "circulation",
                           "état", "etat", "comment est", "fluide", "bloqué", "dense"],
            "trafic_global": ["situation globale", "état général", "etat general", "vue globale",
                             "résumé", "resume", "tout douala", "douala entier", "trafic actuel",
                             "situation", "maintenant"],
            "prediction": ["prévoir", "prevoir", "prévision", "prevision", "dans", "futur",
                          "combien de temps", "quand", "bientôt", "bientot", "plus tard",
                          "demain", "ce soir", "ce matin"],
            "urgence": ["urgence", "ambulance", "hôpital", "hopital", "pompier", "police",
                       "accident grave", "blessé", "blesse", "vite", "rapidement", "priorité"],
            "incident": ["signaler", "accident", "travaux", "danger", "problème", "probleme",
                        "fermeture", "objet", "obstacle"],
            "conseil": ["conseil", "recommandation", "éviter", "eviter", "astuce", "suggestion",
                       "que faire", "quoi faire", "aide"],
            "meteo": ["météo", "meteo", "pluie", "pleuvoir", "temps", "conditions"],
            "salutation": ["bonjour", "bonsoir", "salut", "hello", "bonne nuit", "bonne journée",
                          "bonne journee", "merci", "au revoir", "ciao"],
        }
        for intent, keywords in intents.items():
            for kw in keywords:
                if kw in text_low:
                    return intent
        return "inconnu"
 
    def _response_trafic_global(self):
        s = self.engine.get_summary()
        zones = self.engine.state
        worst = max(zones.values(), key=lambda z: z["congestion"])
        best = min(zones.values(), key=lambda z: z["congestion"])
        h = datetime.now().hour
        if 17 <= h < 20:
            heure_ctx = "Heure de pointe du soir — Trafic au maximum."
        elif 7 <= h < 9:
            heure_ctx = "Heure de pointe du matin — Soyez prudent."
        elif 12 <= h < 14:
            heure_ctx = "Pause déjeuner — Trafic modéré."
        elif 22 <= h or h < 5:
            heure_ctx = "Nuit — Circulation fluide."
        else:
            heure_ctx = "Heure normale."
 
        status_txt = ("critique 🔴" if s["avg_congestion"] > 75
                     else "dense 🟠" if s["avg_congestion"] > 55
                     else "modéré 🟡" if s["avg_congestion"] > 35
                     else "fluide 🟢")
 
        return (f"📊 **Situation trafic Douala — {datetime.now().strftime('%H:%M')}**\n\n"
                f"Congestion moyenne : {s['avg_congestion']}% ({status_txt})\n"
                f"Véhicules en circulation : {s['total_vehicles']:,}\n"
                f"Vitesse moyenne : {s['avg_speed']} km/h\n"
                f"Zones bloquées (>80%) : {s['blocked_zones']}\n"
                f"Zones fluides (<30%) : {s['fluid_zones']}\n"
                f"Incidents actifs : {s['active_incidents']}\n\n"
                f"🔴 Zone la plus chargée : **{worst['name']}** ({round(worst['congestion'])}%)\n"
                f"🟢 Zone la plus fluide : **{best['name']}** ({round(best['congestion'])}%)\n\n"
                f"⏰ {heure_ctx}")
 
    def _response_trafic_zone(self, zone_id):
        z = self.engine.state.get(zone_id)
        if not z:
            return f"Je ne reconnais pas cette zone. Zones disponibles : {', '.join(ZONES.keys())}"
        icon = {"FLUIDE": "🟢", "MOYEN": "🟡", "DENSE": "🟠", "BLOQUE": "🔴"}.get(z["status"], "⚪")
        conseils = []
        if z["congestion"] > 80:
            conseils.append(f"⚠️ Évitez {z['name']} si possible, cherchez une route alternative.")
        elif z["congestion"] > 60:
            conseils.append(f"🕐 Prévoyez du temps supplémentaire pour traverser {z['name']}.")
        else:
            conseils.append(f"✅ Circulation correcte à {z['name']}.")
 
        return (f"{icon} **{z['name']}**\n\n"
                f"Congestion : {round(z['congestion'])}% — {z['status']}\n"
                f"Vitesse : {z['speed']} km/h\n"
                f"Véhicules : {z['vehicles']}\n\n"
                + "\n".join(conseils))
 
    def _response_route(self, from_id, to_id):
        result = self.router.find_path(from_id, to_id)
        if not result:
            return f"Désolé, je ne trouve pas de chemin entre {ZONES[from_id]['name']} et {ZONES[to_id]['name']}."
        path_names = " → ".join(z["name"] for z in result["path_details"])
        alts = self.router.find_alternatives(from_id, to_id, result["path"])
 
        rep = (f"🗺️ **Itinéraire optimal : {ZONES[from_id]['name']} → {ZONES[to_id]['name']}**\n\n"
               f"⏱ Temps estimé : **{result['time_min']} minutes**\n"
               f"📏 Distance : {result['distance_km']} km\n"
               f"🚦 Congestion moyenne : {result['avg_congestion']}%\n\n"
               f"**Chemin :** {path_names}\n")
 
        if alts:
            rep += "\n**Routes alternatives :**\n"
            for i, alt in enumerate(alts, 1):
                alt_names = " → ".join(ZONES.get(p, {}).get("name", p) for p in alt["path"])
                rep += f"  {i}. {alt_names} ({alt['time_min']} min) — {alt.get('note', '')}\n"
 
        # Conseil selon congestion
        if result["avg_congestion"] > 70:
            rep += "\n⚠️ Trafic dense sur cet itinéraire. Envisagez de partir plus tôt ou plus tard."
        elif result["avg_congestion"] < 35:
            rep += "\n✅ Bonne route ! Trafic fluide sur ce trajet."
 
        return rep
 
    def _response_prediction(self):
        pred = self.predictor.predict([5, 15, 30, 60])
        lines = [f"🔮 **Prévisions trafic DAWA-IA**\n"]
        for p in pred["predictions"]:
            icon = {"FLUIDE":"🟢","MOYEN":"🟡","DENSE":"🟠","BLOQUE":"🔴"}.get(p["status"],"⚪")
            lines.append(f"{icon} Dans {p['horizon_min']}min : {p['congestion']}% — {p['status']} (confiance {p['confidence']}%)")
 
        trend_msg = {
            "HAUSSE": "📈 Le trafic va s'intensifier. Anticipez votre départ.",
            "BAISSE": "📉 Le trafic devrait se fluidifier. Bon moment pour partir.",
            "STABLE": "➡️ Situation stable attendue dans la prochaine heure.",
        }.get(pred["trend"], "")
 
        return "\n".join(lines) + f"\n\n{trend_msg}"
 
    def _response_urgence(self, text):
        # Détecter zones dans le texte
        zones = self._find_two_zones(text)
        if len(zones) >= 2:
            route = self.router.find_path(zones[0], zones[1])
            eta = round(route["time_min"] * 0.6) if route else "?"
            path_names = " → ".join(z["name"] for z in route["path_details"]) if route else "—"
            return (f"🚨 **ROUTE D'URGENCE CALCULÉE**\n\n"
                   f"De : {ZONES[zones[0]]['name']}\n"
                   f"Vers : {ZONES[zones[1]]['name']}\n"
                   f"⏱ ETA prioritaire : **{eta} minutes** (feux en priorité)\n"
                   f"🛣️ {path_names}\n\n"
                   f"🚔 Demande de dégagement transmise aux zones traversées.\n"
                   f"📞 Commissariat Akwa : +237 699 00 10 01\n"
                   f"📞 SAMU Douala : +237 222 00 00 00")
        return ("🚨 **MODE URGENCE ACTIVÉ**\n\n"
               "Précisez les zones de départ et d'arrivée pour calculer la route prioritaire.\n"
               "Ex: 'urgence ambulance de Ndokoti vers Bonanjo'\n\n"
               "📞 SAMU : +237 222 00 00 00\n"
               "📞 Police : 117\n"
               "📞 Pompiers : 118")
 
    def _response_conseil(self):
        s = self.engine.get_summary()
        h = datetime.now().hour
        zones = self.engine.state
        worst_zones = sorted(zones.values(), key=lambda z: z["congestion"], reverse=True)[:3]
        best_zones = sorted(zones.values(), key=lambda z: z["congestion"])[:3]
 
        conseils = ["💡 **Conseils DAWA pour Douala maintenant**\n"]
 
        if s["avg_congestion"] > 70:
            conseils.append("🔴 Trafic très chargé. Si possible, reportez votre départ.")
        if 17 <= h < 20:
            conseils.append("⏰ Heure de pointe du soir. Préférez partir après 20h.")
        if 7 <= h < 9:
            conseils.append("⏰ Heure de pointe du matin. Partez avant 6h30 ou après 9h30.")
 
        conseils.append(f"\n❌ **Zones à éviter :** {', '.join(z['name'] for z in worst_zones)} (>60% congestion)")
        conseils.append(f"✅ **Zones fluides :** {', '.join(z['name'] for z in best_zones)}")
 
        return "\n".join(conseils)
 
    def _response_salutation(self, text):
        h = datetime.now().hour
        greeting = ("Bonsoir" if 18 <= h < 24 else "Bonne nuit" if h < 5 else
                   "Bonjour" if h < 12 else "Bon après-midi")
        if "merci" in text.lower():
            return "De rien ! Je suis DAWA, votre assistant trafic Douala. N'hésitez pas si vous avez d'autres questions. 🚦"
        if "au revoir" in text.lower() or "ciao" in text.lower():
            return "À bientôt ! Bonne route sur les routes de Douala. 🚗"
        s = self.engine.get_summary()
        return (f"{greeting} ! Je suis **DAWA**, l'IA officielle du trafic de Douala. 🚦\n\n"
               f"Situation actuelle : Congestion {s['avg_congestion']}% · {s['total_vehicles']:,} véhicules\n\n"
               f"Je peux vous aider avec :\n"
               f"• L'état du trafic par zone\n"
               f"• Le calcul d'itinéraire optimal\n"
               f"• Des prévisions jusqu'à 1h\n"
               f"• Les urgences et itinéraires prioritaires\n"
               f"• Des conseils de circulation\n\n"
               f"Que puis-je faire pour vous ?")
 
    def _response_inconnu(self, text):
        s = self.engine.get_summary()
        return (f"Je suis DAWA, l'IA trafic de Douala. Je n'ai pas bien compris votre demande.\n\n"
               f"📊 Situation actuelle : {s['avg_congestion']}% de congestion\n\n"
               f"Vous pouvez me demander :\n"
               f"• « Trafic à Akwa ? »\n"
               f"• « Itinéraire de Akwa vers Deido »\n"
               f"• « Prévisions dans 30 min ? »\n"
               f"• « Conseils pour éviter les bouchons »\n"
               f"• « Urgence ambulance de Ndokoti vers Bonanjo »")
 
    def respond(self, user_text):
        """Point d'entrée principal — traite une question et retourne une réponse"""
        if not user_text or len(user_text.strip()) < 2:
            return self._response_inconnu("")
 
        self.conversation_history.append({"role": "user", "text": user_text, "ts": datetime.now().isoformat()})
 
        intent = self._classify_intent(user_text)
 
        if intent == "salutation":
            response = self._response_salutation(user_text)
        elif intent == "trafic_global" or intent == "inconnu" and len(user_text) < 15:
            response = self._response_trafic_global()
        elif intent == "trafic_zone":
            zone_id = self._find_zone(user_text)
            if zone_id:
                response = self._response_trafic_zone(zone_id)
            else:
                response = self._response_trafic_global()
        elif intent == "route":
            zones = self._find_two_zones(user_text)
            if len(zones) >= 2:
                response = self._response_route(zones[0], zones[1])
            elif len(zones) == 1:
                response = f"Vous partez de {ZONES[zones[0]]['name']}. Quelle est votre destination ?"
            else:
                response = ("Pour calculer un itinéraire, précisez les deux zones.\n"
                           "Exemple : « Itinéraire de Akwa vers Ndokoti »\n"
                           f"Zones : {', '.join(ZONES[z]['name'] for z in ZONES)}")
        elif intent == "prediction":
            response = self._response_prediction()
        elif intent == "urgence":
            response = self._response_urgence(user_text)
        elif intent == "conseil":
            response = self._response_conseil()
        elif intent == "meteo":
            h = datetime.now().hour
            if 14 <= h <= 17:
                response = ("🌧️ Risque de pluie en après-midi à Douala (15h-17h fréquent).\n"
                           "Impact trafic : +20-30% de congestion.\nVitesse réduite conseillée : 40km/h max.")
            else:
                response = ("☀️ Pas de pluie prévue dans l'immédiat.\n"
                           "Conditions normales pour Douala.\nVigilance aux croisements en soirée.")
        else:
            # Essayer de trouver des zones même sans intent clair
            zones = self._find_two_zones(user_text)
            if len(zones) >= 2:
                response = self._response_route(zones[0], zones[1])
            else:
                zone_id = self._find_zone(user_text)
                if zone_id:
                    response = self._response_trafic_zone(zone_id)
                else:
                    response = self._response_inconnu(user_text)
 
        self.conversation_history.append({"role": "dawa", "text": response, "ts": datetime.now().isoformat()})
        if len(self.conversation_history) > 40:
            self.conversation_history = self.conversation_history[-40:]
 
        return response
 
 
# ═══════════════════════════════════════════════════
#  GESTIONNAIRE D'INCIDENTS IA
# ═══════════════════════════════════════════════════
 
class IncidentManager:
    def __init__(self, engine: TrafficEngine, anomaly_detector: AnomalyDetector):
        self.engine = engine
        self.anomaly_detector = anomaly_detector
        self.incidents = []
        self.auto_incidents = []
 
    def auto_detect(self):
        """Détection automatique d'incidents basée sur les anomalies"""
        anomalies = self.anomaly_detector.detect(self.engine.state)
        new_incidents = []
        existing_zones = {i["zone"] for i in self.incidents if i["status"] == "ACTIVE"}
 
        for anomaly in anomalies:
            if anomaly["zone_id"] not in existing_zones:
                inc = {
                    "id": f"AUTO-{int(time.time())}-{anomaly['zone_id'][:3].upper()}",
                    "type": anomaly["type"],
                    "severity": anomaly["severity"],
                    "zone": anomaly["zone_id"],
                    "zoneName": anomaly["zone_name"],
                    "description": anomaly["message"],
                    "status": "ACTIVE",
                    "source": "IA_AUTO",
                    "createdAt": datetime.now().isoformat(),
                    "upvotes": 0,
                }
                self.incidents.insert(0, inc)
                new_incidents.append(inc)
 
        return new_incidents
 
    def add_manual(self, type_, zone, description, severity="MEDIUM"):
        inc = {
            "id": f"INC-{int(time.time())}",
            "type": type_.upper(),
            "severity": severity.upper(),
            "zone": zone,
            "zoneName": ZONES.get(zone, {}).get("name", zone.upper()),
            "description": description,
            "status": "ACTIVE",
            "source": "COMMUNAUTE",
            "createdAt": datetime.now().isoformat(),
            "upvotes": 1,
        }
        self.incidents.insert(0, inc)
        return inc
 
    def resolve(self, incident_id):
        for inc in self.incidents:
            if inc["id"] == incident_id:
                inc["status"] = "RESOLVED"
                inc["resolvedAt"] = datetime.now().isoformat()
                return inc
        return None
 
    def get_active(self):
        return [i for i in self.incidents if i["status"] == "ACTIVE"]
 
 
# ═══════════════════════════════════════════════════
#  SYSTÈME COMPLET — INSTANCIATION
# ═══════════════════════════════════════════════════
 
# Singletons globaux
traffic_engine = TrafficEngine()
router = Router(traffic_engine)
predictor = LSTMPredictor()
anomaly_detector = AnomalyDetector()
incident_manager = IncidentManager(traffic_engine, anomaly_detector)
dawa_nlp = DAWANLPEngine(traffic_engine, router, predictor)
 
 
def dawa_tick():
    """Appelé toutes les 3 secondes pour mettre à jour l'état"""
    traffic_engine.tick()
    predictor.update(traffic_engine.avg_congestion())
    auto_incs = incident_manager.auto_detect()
    return auto_incs
 
 
def dawa_chat(user_message):
    """Point d'entrée principal pour le chat"""
    return dawa_nlp.respond(user_message)
 
 
def dawa_route(from_id, to_id):
    """Calcule une route"""
    return router.find_path(from_id, to_id)
 
 
def dawa_predict():
    """Retourne les prédictions"""
    return predictor.predict()
 
 
