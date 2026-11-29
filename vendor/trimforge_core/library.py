"""Material library: maps categories to .sbsar / .spsm / tileable texture sets,
and remembers trim sheets already built so they can be reused across assets."""
import json
import os
from typing import Dict, List, Optional

DEFAULT_LIBRARY = {
    "version": 1,
    "materials": {
        # category: {"sbsar": path, "sbsar_graph": optional, "params": {..},
        #            "spsm": path or Painter resource name, "textures": {channel: path}}
    },
    "trim_sheets": [
        # {"name": "TRIM_IndustrialMetal", "categories": [...], "layout": "path.json",
        #  "textures": {"BC": ..., "N": ..., "ORM": ...}}
    ],
}


class MaterialLibrary:
    def __init__(self, path: str = ""):
        self.path = path
        self.data = json.loads(json.dumps(DEFAULT_LIBRARY))
        if path and os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                self.data.update(json.load(f))

    # -------- materials --------
    def set_material(self, category: str, sbsar: str = "", spsm: str = "", textures: Optional[Dict[str, str]] = None,
                     params: Optional[dict] = None, graph: str = "") -> None:
        entry = self.data["materials"].setdefault(category, {})
        if sbsar:
            entry["sbsar"] = sbsar
        if graph:
            entry["sbsar_graph"] = graph
        if spsm:
            entry["spsm"] = spsm
        if textures:
            entry["textures"] = textures
        if params:
            entry["params"] = params

    def material_for(self, category: str) -> dict:
        m = self.data["materials"]
        if category in m:
            return m[category]
        family = category.split("_")[0]
        for k, v in m.items():
            if k.split("_")[0] == family:
                return v
        return m.get("generic", {})

    def scan_folder(self, folder: str) -> int:
        """Auto-register .sbsar/.spsm files whose filename contains a category keyword."""
        from .classify import KEYWORDS
        n = 0
        for root, _, files in os.walk(folder):
            for fn in files:
                ext = os.path.splitext(fn)[1].lower()
                if ext not in (".sbsar", ".spsm"):
                    continue
                low = fn.lower()
                for cat, words in KEYWORDS.items():
                    if any(w in low for w in words) or cat.replace("_", "") in low.replace("_", ""):
                        entry = self.data["materials"].setdefault(cat, {})
                        key = ext[1:]
                        if key not in entry:
                            entry[key] = os.path.join(root, fn)
                            n += 1
                        break
        return n

    # -------- trim sheet reuse --------
    def register_trim_sheet(self, name: str, categories: List[str], layout_path: str, textures: Dict[str, str]) -> None:
        self.data["trim_sheets"] = [t for t in self.data["trim_sheets"] if t["name"] != name]
        self.data["trim_sheets"].append({"name": name, "categories": sorted(set(categories)),
                                         "layout": layout_path, "textures": textures})

    def find_trim_sheet(self, categories: List[str], min_overlap: float = 0.75) -> Optional[dict]:
        """Existing sheet that covers most of the requested categories."""
        need = set(categories)
        best, best_score = None, 0.0
        for t in self.data["trim_sheets"]:
            have = set(t["categories"])
            score = len(need & have) / max(len(need), 1)
            if score > best_score:
                best, best_score = t, score
        return best if best_score >= min_overlap else None

    def save(self, path: str = "") -> str:
        path = path or self.path
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2)
        self.path = path
        return path
