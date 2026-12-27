"""Question-to-source planning for the conversational traffic analyst.

This selects evidence sources only; the language model still interprets natural
language and composes the answer. It never supplies numeric answers itself.
"""
from __future__ import annotations

import re

from app.core.config import settings


SOURCE_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("routing_api", (r"\b(route\w*|routing|distance|how far|travel time|eta|fastest|shortest|alternative|between .+ and)\b", r"தூரம்|பாதை")),
    ("ml_models", (r"\b(predict\w*|forecast\w*|future|model\w*|accuracy|precision|recall|f1|risk score|congestion risk|expected)\b", r"முன்கணிப்பு|மாதிரி")),
    ("accident_csv", (r"\b(accident\w*|crash\w*|collision\w*|incident\w*|severity|injur\w*|fatal|prone)\b", r"விபத்து")),
    ("weather_csv", (r"\b(weather|rain\w*|fog|visibility|snow|temperature|wind|storm)\b", r"வானிலை|மழை|மூடுபனி")),
    ("vehicle_csv", (r"\b(vehicle\w*|car\w*|bus\w*|bike\w*|truck\w*|auto\w*|motorcycle\w*|fleet|emission\w*|speed)\b", r"வாகனம்|கார்|பேருந்து|வேகம்")),
    ("signal_and_road_csv", (r"\b(signal\w*|junction\w*|intersection\w*|lane\w*|road\w*|highway\w*|capacity|width|condition|urban|rural|connectivity|arterial\w*|collector\w*|expressway\w*)\b", r"சாலை|சிக்னல்|சந்திப்பு")),
    ("traffic_csv_and_sql", (r"\b(traffic\w*|volume|count|density|flow|congestion\w*|peak|historical|history|period\w*|trend|compare|average)\b", r"போக்குவரத்து|நெரிசல்|அளவு")),
    ("official_regulations", (r"\b(rule\w*|regulation\w*|law|legal|speed limit|traffic sign|road mark\w*|fine|license|right of way|which side|drive on)\b", r"விதி|சட்டம்|அபராதம்")),
    ("knowledge_base", (r"\b(why|what is|what does|explain|how does|sign|marking|safety|recommend\w*|management|diversion|parking|pedestrian|signal optimization|signal timing|coordinat\w*|improve\w*)\b", r"ஏன்|என்ன|விளக்கு|பாதுகாப்பு")),
    ("reports_and_dataset", (r"\b(dataset|report|analysis|correlation|anomal\w*|statistic\w*|record\w*|upload|column|duplicate\w*)\b",)),
)

COMMON_TYPO_CORRECTIONS = {
    "traffc": "traffic", "conjestion": "congestion", "accidnt": "accident",
    "weathe": "weather", "weathr": "weather", "vechile": "vehicle",
    "distnace": "distance", "predicton": "prediction", "sigal": "signal",
    "averge": "average", "histroical": "historical", "roaad": "road",
}


def plan_sources(question: str) -> dict:
    text = re.sub(r"\s+", " ", question.casefold()).strip()
    text = re.sub(r"\b[\w']+\b", lambda match: COMMON_TYPO_CORRECTIONS.get(match.group(0), match.group(0)), text)
    selected = []
    for source, patterns in SOURCE_RULES:
        if any(re.search(pattern, text) for pattern in patterns):
            selected.append(source)
    if not selected:
        selected = ["knowledge_base", "traffic_csv_and_sql"]
    current_words = r"\b(now|right now|currently|today|live|current)\b|\u0b87\u0baa\u0bcd\u0baa\u0bcb\u0ba4\u0bc1|\u0b87\u0ba9\u0bcd\u0bb1\u0bc1|\u0ba4\u0bb1\u0bcd\u0baa\u0bcb\u0ba4\u0bc1"
    current_request = bool(re.search(current_words, text))
    unavailable = []
    if "routing_api" in selected and not settings.google_maps_api_key.strip():
        unavailable.append({"source": "routing_api", "reason": "Google Routes is not configured; no road distance or travel duration can be verified."})
    if "weather_csv" in selected and current_request:
        unavailable.append({"source": "live_weather_provider", "reason": "No live weather provider is configured. The available weather CSV contains historical records only."})
    if current_request and ("traffic_csv_and_sql" in selected or "accident_csv" in selected or "signal_and_road_csv" in selected):
        unavailable.append({"source": "live_traffic_provider", "reason": "No live traffic, closure, or incident provider is configured."})
    if "official_regulations" in selected:
        unavailable.append({"source": "official_regulations", "reason": "No official government regulation source is connected. A jurisdiction-specific legal answer cannot be verified."})
    return {"requested_sources": selected, "unavailable_sources": unavailable}
