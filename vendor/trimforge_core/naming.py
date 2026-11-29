"""Naming helpers: sanitising Tripo names, prefix conventions, batch rename patterns."""
import re
from typing import Dict, Iterable, List

TEXTURE_SUFFIXES = {
    "basecolor": "BC", "albedo": "BC", "diffuse": "BC", "color": "BC",
    "normal": "N", "roughness": "R", "metallic": "M", "metalness": "M",
    "ao": "AO", "ambientocclusion": "AO", "height": "H", "displacement": "H",
    "emissive": "E", "emission": "E", "opacity": "A", "orm": "ORM", "id": "ID",
}

_JUNK = re.compile(r"(tripo|_?mesh_?\d*|_?geometry_?\d*|_?obj_?\d*|_?default|_?untitled|\.\d{3})", re.I)


def split_words(name: str) -> List[str]:
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    return [w for w in re.split(r"[^A-Za-z0-9]+", name) if w]


def apply_case(words: Iterable[str], case: str = "Pascal", sep: str = "_") -> str:
    words = list(words)
    if case == "Pascal":
        return "".join(w[:1].upper() + w[1:].lower() for w in words)
    if case == "camel":
        s = "".join(w[:1].upper() + w[1:].lower() for w in words)
        return s[:1].lower() + s[1:]
    if case == "snake":
        return sep.join(w.lower() for w in words)
    if case == "UPPER":
        return sep.join(w.upper() for w in words)
    return sep.join(words)


def clean_name(raw: str, case: str = "Pascal") -> str:
    """'tripo_mesh_0 rusty-barrel.001' -> 'RustyBarrel'."""
    s = _JUNK.sub(" ", raw)
    words = split_words(s) or ["Asset"]
    return apply_case(words, case)


def with_prefix(name: str, prefix: str) -> str:
    return name if name.startswith(prefix) else prefix + name


def asset_name(raw: str, kind: str, conv: Dict[str, str]) -> str:
    key = {"mesh": "mesh_prefix", "skeletal": "skeletal_prefix", "material": "material_prefix",
           "texture": "texture_prefix", "trim": "trim_prefix"}.get(kind, "mesh_prefix")
    base = clean_name(raw, conv.get("case", "Pascal"))
    return with_prefix(base, conv.get(key, ""))


def texture_name(asset: str, channel: str, conv: Dict[str, str]) -> str:
    sfx = TEXTURE_SUFFIXES.get(channel.lower().replace("_", ""), channel.upper())
    base = re.sub(r"^(SM_|SK_|M_|MI_|T_)", "", asset)
    return "{}{}{}{}".format(conv.get("texture_prefix", "T_"), base, conv.get("separator", "_"), sfx)


def pattern_rename(names: List[str], pattern: str, start: int = 1, find: str = "", replace: str = "") -> List[str]:
    """Batch rename. Tokens: {name} {clean} {index} {index:03} {orig}.

    e.g. pattern 'SM_Crate_{index:02}' -> SM_Crate_01, SM_Crate_02...
    find/replace is applied to the original name first (plain text, not regex).
    """
    out = []
    for i, n in enumerate(names):
        src = n.replace(find, replace) if find else n
        out.append(pattern.format(name=src, clean=clean_name(src), orig=n, index=start + i))
    return out


def unique(names: List[str]) -> List[str]:
    seen: Dict[str, int] = {}
    out = []
    for n in names:
        if n not in seen:
            seen[n] = 0
            out.append(n)
        else:
            seen[n] += 1
            out.append("{}_{:02d}".format(n, seen[n]))
    return out
