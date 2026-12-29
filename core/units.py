"""Quantities: what a unit measures, and whether two figures can mean the same. No library, only the units that films use."""
from __future__ import annotations

import re

# kind -> {words: factor to the base unit}. Speed, area and the like are built from these.
_LENGTH = {"nm nanometer nanometers nanometre nanometres": 1e-9, "µm micrometer micrometers micrometre micrometres": 1e-6, "mm millimeter millimeters millimetre millimetres": 1e-3,
           "cm centimeter centimeters centimetre centimetres zentimeter": 0.01, "m meter meters metre metres metern": 1, "km kilometer kilometers kilometre kilometres kilometern": 1e3,
           "mi mile miles meile meilen": 1609.344, "yd yard yards": 0.9144, "ft foot feet": 0.3048, "inch inches zoll": 0.0254}
_MASS = {"mg milligram milligrams milligramm": 1e-6, "g gram grams gramm": 1e-3, "kg kilogram kilograms kilogramm kilo kilos": 1, "tonne tonnes": 1e3, "lb lbs pound pounds pfund": 0.45359, "ounce ounces": 0.02835}
_TIME = {"ms millisecond milliseconds millisekunden": 1e-3, "s sec second seconds sekunde sekunden": 1, "min minute minutes minuten": 60, "h hour hours stunde stunden": 3600,
         "day days tag tage tagen": 86400, "week weeks woche wochen": 604800, "month months monat monate monaten": 2629746, "year years jahr jahre jahren": 31556952, "decade decades jahrzehnt jahrzehnte": 315569520,
         "century centuries jahrhundert jahrhunderte": 3155695200}
_OTHER = {"temperature": {"°c celsius": 1, "°f fahrenheit": 5 / 9, "kelvin": 1}, "volume": {"ml milliliter milliliters millilitre millilitres": 1e-3, "l liter liters litre litres litern": 1},
          "energy": {"j joule joules": 1, "kj kilojoule kilojoules": 1e3, "kcal kilocalorie kilocalories kilokalorien": 4184, "wh": 3600, "kwh": 3.6e6, "mwh": 3.6e9, "gwh": 3.6e12},
          "power": {"w watt watts": 1, "kw kilowatt kilowatts": 1e3, "megawatt megawatts": 1e6, "gigawatt gigawatts": 1e9}, "voltage": {"v volt volts": 1, "kv kilovolt kilovolts": 1e3},
          "current": {"amp amps ampere amperes": 1}, "frequency": {"hz hertz": 1, "khz kilohertz": 1e3, "mhz megahertz": 1e6, "ghz gigahertz": 1e9},
          "pressure": {"pa pascal pascals": 1, "hpa": 100, "kpa": 1e3, "bar": 1e5, "psi": 6894.76}, "data": {"kb kilobyte kilobytes": 1e3, "mb megabyte megabytes": 1e6, "gb gigabyte gigabytes": 1e9, "tb terabyte terabytes": 1e12},
          "share": {"% percent prozent": 1}, "multiple": {"× times mal": 1}, "euro": {"€ euro euros": 1}, "dollar": {"$ dollar dollars": 1}, "people": {"people menschen personen": 1}}
KINDS = {"length": _LENGTH, "mass": _MASS, "time": _TIME, **_OTHER}
BASE = {w: (kind, f) for kind, units in KINDS.items() for ws, f in units.items() for w in ws.split()}
# Words with more than one meaning: what they may stand for. Two of the same word agree; anything else a person has to decide.
AMBIGUOUS = {**dict.fromkeys(("ton", "tons", "tonnen"), [("mass", 1000), ("mass", 907.18), ("mass", 1016.05)]), **dict.fromkeys(("gallon", "gallons"), [("volume", 3.7854), ("volume", 4.5461)]),
             **dict.fromkeys(("degree", "degrees", "grad", "°"), [("angle", 1), ("temperature", 1, 273.15), ("temperature", 5 / 9, 255.372)])}
SPEED = {"kph": 1 / 3.6, "kmh": 1 / 3.6, "mph": 0.44704}
OFFSET = {"°c": 273.15, "celsius": 273.15, "°f": 255.372, "fahrenheit": 255.372}
_word = "|".join(sorted(map(re.escape, [*BASE, *AMBIGUOUS, *SPEED]), key=len, reverse=True))
# "km", "square metres", "m²", "km/h", "metres per second", "degrees Celsius"
UNIT = rf"(?:(?:square|cubic|quadrat|kubik)[ -]?)?(?:(?:degrees?|grad)[ ](?:celsius|fahrenheit|kelvin)|(?:{_word})[²³]?)(?:(?:[ ]?/[ ]?|[ ](?:per|pro)[ ])(?:{_word}))?"
SYMBOLS = {"m", "g", "l", "s", "h", "j", "w", "v"}  # single letters are units in this spelling only: "5G", "12 M" and "the 1960s" are not
UPPER = {"J", "W", "V"}


def is_unit(text: str, number: str, attached: bool) -> bool:
    """Is a short symbol after a number really a unit?"""
    t = text.strip()
    if t.casefold() not in SYMBOLS:
        return True
    return (t in UPPER or (t.islower() and t.upper() not in UPPER)) and not (t == "s" and attached and number.isdigit() and int(number) >= 10 and int(number) % 10 == 0)


def parse(unit: str) -> list[tuple]:
    """Every meaning of a unit: [(what it measures, factor, offset)]. More than one: ambiguous. None: unknown."""
    u = re.sub(r"\s+", " ", unit.casefold().strip())
    if not u:
        return []
    if u in SPEED:
        return [(("length", 1, "time"), SPEED[u], 0.0)]
    top, _, below = re.sub(r" (?:per|pro) | ?/ ?", "|", u).partition("|")
    power = 2 if re.match(r"square|quadrat", top) or "²" in top else 3 if re.match(r"cubic|kubik", top) or "³" in top else 1
    top = re.sub(r"^(?:square|cubic|quadrat|kubik)[ -]?|[²³]", "", top)
    top = re.sub(r"^(?:degrees?|grad) (?=c|f|k)", "", top)
    tops = AMBIGUOUS.get(top) or ([BASE[top]] if top in BASE else [])
    lows = (AMBIGUOUS.get(below) or ([BASE[below]] if below in BASE else [])) if below else [("", 1)]
    res = []
    for kind, f, *off in tops:
        for lk, lf, *_ in lows:
            k, p, fac = (kind, power, f ** power / lf)
            if (k, p) == ("length", 3):
                k, p, fac = "volume", 1, fac * 1000
            res.append(((k, p, lk), fac, (off[0] if off else OFFSET.get(top, 0.0)) if not below else 0.0))
    return res


def compare(a: float, unit_a: str, b: float, unit_b: str, tolerance: float) -> str:
    """Can the figure a (in the film) be the figure b (in the source)?  same | unclear | different | other kind"""
    def near(x, y):
        return abs(x - y) <= max(tolerance * abs(x), 1e-9)
    ua, ub = unit_a.casefold().strip(), unit_b.casefold().strip()
    if ua == ub:
        return "same" if near(a, b) else "different"
    ma, mb = parse(ua), parse(ub)
    if not ma or not mb:
        return "unclear" if near(a, b) else "different"  # one of them has no unit that is known here
    pairs = [(x, y) for x in ma for y in mb if x[0] == y[0]]
    if not pairs:
        return "other kind"
    hits = [near(a, (b * fb + ob - oa) / fa) for (_, fa, oa), (_, fb, ob) in pairs]
    alike = [x[:2] for x in ma] == [y[:2] for y in mb]  # singular and plural of the same ambiguous word
    if any(hits):
        return "same" if len(ma) == len(mb) == 1 or (alike and near(a, b)) else "unclear"
    return "different"
