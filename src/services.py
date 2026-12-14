"""Accès réseau et fonctions de présentation météo (stdlib, certifi facultatif)."""
from __future__ import annotations

import difflib
import json
import ssl
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# Codes WMO (Open-Meteo) et libellés adaptés à l’application.
WEATHER = {
    0: ("Ciel dégagé", "☀️"),
    1: ("Principalement dégagé", "🌤️"),
    2: ("Partiellement nuageux", "⛅"),
    3: ("Couvert", "☁️"),
    45: ("Brouillard", "🌫️"),
    48: ("Brouillard givrant", "🌫️"),
    51: ("Bruine légère", "🌦️"),
    53: ("Bruine modérée", "🌦️"),
    55: ("Bruine dense", "🌧️"),
    56: ("Bruine verglaçante légère", "🌧️"),
    57: ("Bruine verglaçante dense", "🌧️"),
    61: ("Pluie faible", "🌦️"),
    63: ("Pluie modérée", "🌧️"),
    65: ("Forte pluie", "🌧️"),
    66: ("Pluie verglaçante faible", "🌧️"),
    67: ("Forte pluie verglaçante", "🌧️"),
    71: ("Faible neige", "🌨️"),
    73: ("Neige modérée", "🌨️"),
    75: ("Forte neige", "❄️"),
    77: ("Grains de neige", "🌨️"),
    80: ("Averses faibles", "🌦️"),
    81: ("Averses modérées", "🌧️"),
    82: ("Fortes averses", "🌧️"),
    85: ("Averses de neige", "🌨️"),
    86: ("Fortes averses de neige", "❄️"),
    95: ("Orage", "⛈️"),
    96: ("Orage et grêle", "⛈️"),
    99: ("Orage violent et grêle", "⛈️"),
}


def condition(code):
    """Retourne (libellé français, emoji) pour un code WMO."""
    try:
        return WEATHER.get(int(code), ("Conditions variables", "🌡️"))
    except (TypeError, ValueError):
        return ("Conditions variables", "🌡️")


def _ssl_context():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _get_json(url, params=None, timeout=12):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": "MeteoEdmon/1.0"})
    with urllib.request.urlopen(request, timeout=timeout, context=_ssl_context()) as response:
        return json.loads(response.read().decode("utf-8"))


def _normalise(text):
    text = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(c for c in text if not unicodedata.combining(c)).casefold().strip()


def _geocode(text, count=10):
    payload = _get_json(GEOCODING_URL, {
        "name": text, "count": count, "language": "fr", "format": "json"
    })
    return payload.get("results", [])


def _city_rank(result):
    """Classe par similarité textuelle, puis population en cas d’égalité."""
    return (result.get("_match_ratio", 0), result.get("population", 0) or 0)


def search_cities(text, limit=6):
    """Recherche directe, ville + pays, puis tolérance aux fautes de frappe."""
    query = str(text or "").strip()
    if len(query) < 2:
        return []
    normalized_query = _normalise(query)
    try:
        direct = _geocode(query, max(10, limit))
    except Exception:
        direct = []
    parts = query.split()
    if len(parts) == 1 and direct:
        exactish = []
        for result in direct:
            ratio = difflib.SequenceMatcher(
                None, normalized_query, _normalise(result.get("name", ""))).ratio()
            if ratio >= 0.85:
                result = dict(result)
                result["_match_ratio"] = ratio
                exactish.append(result)
        if exactish:
            return sorted(exactish, key=_city_rank, reverse=True)[:limit]
    elif len(parts) > 1 and direct:
        tokens = {_normalise(part) for part in parts}
        country_hits = [r for r in direct if _normalise(r.get("country")) in tokens or
                        _normalise(r.get("country_code")) in tokens]
        if country_hits:
            return country_hits[:limit]

    # Si la saisie contient un pays, interroger le nom de ville seul et
    # filtrer sur le pays/code pays, sans dépendre d’une liste statique.
    if len(parts) >= 2:
        splits = [(" ".join(parts[:i]), " ".join(parts[i:]))
                  for i in range(1, len(parts))]
        splits += [(" ".join(parts[i:]), " ".join(parts[:i]))
                   for i in range(1, len(parts))]
        for city, country in splits:
            try:
                country_candidates = _geocode(city, 100)
            except Exception:
                country_candidates = []
            country_key = _normalise(country)
            filtered = [r for r in country_candidates if any(
                country_key == candidate or candidate in country_key or
                (len(country_key) >= 3 and country_key in candidate)
                for candidate in (_normalise(r.get("country")),
                                  _normalise(r.get("country_code"))))]
            if filtered:
                return filtered[:limit]

    # Requête réduite d’un caractère (ex. « pariss » -> « paris ») et
    # préfixes : le géocodeur retrouve alors les candidats malgré une faute.
    if len(normalized_query) < 3:
        return []
    variants = [normalized_query]
    if len(normalized_query) >= 4:
        variants.append(normalized_query[:-1])
    variants.extend(normalized_query[:size] for size in (4, 3)
                    if size < len(normalized_query))
    variants = list(dict.fromkeys(v for v in variants if len(v) >= 3))
    candidates = {}
    for variant in variants:
        try:
            found = _geocode(variant, 100)
        except Exception:
            found = []
        for result in found:
            name = _normalise(result.get("name", ""))
            # Score against both the original spelling and recovery variants;
            # exact recovery variants can elevate the intended city.
            ratio = max(difflib.SequenceMatcher(None, term, name).ratio()
                        for term in variants)
            if ratio >= 0.6:
                result = dict(result)
                result["_match_ratio"] = ratio
                key = result.get("id", (name, result.get("country_code")))
                if key not in candidates or _city_rank(result) > _city_rank(candidates[key]):
                    candidates[key] = result
    return sorted(candidates.values(), key=_city_rank, reverse=True)[:limit]


def get_forecast(latitude, longitude):
    """Récupère météo actuelle, horaire (24h) et quotidienne (6 jours)."""
    return _get_json(FORECAST_URL, {
        "latitude": latitude,
        "longitude": longitude,
        "timezone": "auto",
        "forecast_days": 6,
        "current": ("temperature_2m,apparent_temperature,relative_humidity_2m,"
                    "wind_speed_10m,weather_code,is_day"),
        "hourly": "temperature_2m,precipitation_probability,weather_code,is_day",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min",
    })


def locate():
    """Estime une localisation via l’adresse IP (aucune permission GPS)."""
    return _get_json("https://ipwho.is/", timeout=10)


def next_24h(data):
    """Découpe les données horaires de l’heure locale courante aux 24 h suivantes."""
    hourly = data.get("hourly", {})
    times = hourly.get("time", [])
    if not times:
        return {key: [] for key in ("time", "temperature_2m", "precipitation_probability")}
    current = data.get("current", {}).get("time")
    try:
        now = datetime.fromisoformat(current).replace(minute=0, second=0, microsecond=0)
        start = next((i for i, value in enumerate(times)
                      if datetime.fromisoformat(value) >= now), 0)
    except (TypeError, ValueError):
        start = 0
    return {key: values[start:start + 24] for key, values in hourly.items()
            if isinstance(values, list)}


def alerts(data):
    """Crée des alertes simples à partir des conditions actuelles et du jour."""
    messages = []
    current = data.get("current", {})
    daily = data.get("daily", {})
    code = current.get("weather_code")
    if code is not None and int(code) >= 95:
        messages.append("⛈️ Risque d’orage : restez vigilant et mettez-vous à l’abri.")
    wind = current.get("wind_speed_10m")
    if wind is not None and float(wind) >= 60:
        messages.append(f"💨 Vent fort ({wind} km/h) : limitez vos déplacements exposés.")
    highs = daily.get("temperature_2m_max", [])
    lows = daily.get("temperature_2m_min", [])
    if highs and highs[0] is not None and float(highs[0]) >= 35:
        messages.append(f"🥵 Forte chaleur prévue ({highs[0]} °C) : hydratez-vous régulièrement.")
    if lows and lows[0] is not None and float(lows[0]) <= -5:
        messages.append(f"🥶 Gel marqué prévu ({lows[0]} °C) : protégez-vous du froid.")
    probabilities = next_24h(data).get("precipitation_probability", [])
    if probabilities and max((p for p in probabilities if p is not None), default=0) >= 80:
        messages.append("☔ Forte probabilité de pluie : pensez à prendre un parapluie.")
    return messages
