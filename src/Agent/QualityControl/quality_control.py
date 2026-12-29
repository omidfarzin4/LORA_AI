"""Intensity and defect analysis of Lumina waveguide images.

Adapted from https://github.com/omidfarzin4/DigitalTechnologyGraduation
(src/Main_process_dev.py): same YOLO models, safe zones, seeded sampling and critical zones.

    python -m Vision.quality_control <image> [rows] [cols]
"""
import hashlib
import json
import os
import sys
from functools import lru_cache
from pathlib import Path

# Must be set before ultralytics is imported: no network calls, no pip installs at run
# time, and nothing printed on stdout (the MCP server talks to its client over stdout).
os.environ.setdefault("YOLO_OFFLINE", "true")
os.environ.setdefault("YOLO_AUTOINSTALL", "false")
os.environ.setdefault("YOLO_VERBOSE", "false")
# The trained models need albumentations to load; stop it checking online for updates.
os.environ.setdefault("NO_ALBUMENTATIONS_UPDATE", "1")

import numpy as np
from PIL import Image, ImageDraw
from ultralytics import YOLO

import config

MODEL_DIR = config.PROJECT_ROOT / "models"

COMPONENTS = ("Incoupler", "Expander", "Outcoupler")

# Samples are drawn from a centered zone covering this fraction of the component's box,
# because the components are not rectangular.
SAFE_ZONE_FRACTION = {"Incoupler": 0.3, "Expander": 0.3, "Outcoupler": 0.5}

# Area of one sample (fraction of the safe zone) and number of samples.
SAMPLING = {"Incoupler": (0.3, 50), "Expander": (0.3, 50), "Outcoupler": (0.4, 100)}

# Physical outcoupler width: gives the mm-per-pixel scale for the defect areas.
OUTCOUPLER_WIDTH_MM = 18.3

# Substrate position of each waveguide on a 3x3 grid (WG0 = top left).
GRID_LABELS_3X3 = ("3C", "3B", "3A", "2C", "2B", "2A", "1C", "1B", "1A")

COMPONENT_COLORS = {"Incoupler": "cyan", "Expander": "yellow", "Outcoupler": "lime"}


@lru_cache(maxsize=None)
def _model(name):
    path = MODEL_DIR / f"{name}.pt"
    if not path.exists():
        raise FileNotFoundError(f"Model file is missing: {path}")
    return YOLO(path)


def _detect(name, image):
    """Boxes found by a model, as an Nx4 array (x1, y1, x2, y2), most confident first."""
    return _model(name)(image, verbose=False)[0].boxes.xyxy.cpu().numpy()


def _centered_box(box, fraction):
    """Centered box with the same shape, covering `fraction` of the area."""
    x1, y1, x2, y2 = box
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    w, h = (x2 - x1) * np.sqrt(fraction), (y2 - y1) * np.sqrt(fraction)
    return np.array([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2])


def _centers_inside(zone, boxes):
    """Mask of the boxes whose center lies inside the zone."""
    cx = (boxes[:, 0] + boxes[:, 2]) / 2
    cy = (boxes[:, 1] + boxes[:, 3]) / 2
    return (cx >= zone[0]) & (cx <= zone[2]) & (cy >= zone[1]) & (cy <= zone[3])


class QualityControl:
    """All boxes are in full-image pixel coordinates."""

    def __init__(self, image_path, grid_rows=3, grid_cols=3):
        if grid_rows < 1 or grid_cols < 1:
            raise ValueError("grid_rows and grid_cols must be at least 1.")
        image = Image.open(image_path)
        if image.mode.startswith(("I", "F")):
            raise ValueError("Export the image as 8-bit (0-255): 16-bit images aren't supported.")
        self.image = image.convert("L")
        self.grid = (grid_rows, grid_cols)
        self.waveguides = self._find_waveguides()   # {name: {...} or None if not found}
        if not any(self.waveguides.values()):
            raise ValueError("No waveguides were found. The models expect a Lumina "
                             "reflective-channel image of a waveguide substrate.")

    # ---------- detection ----------
    def _name(self, cell):
        label = f" ({GRID_LABELS_3X3[cell]})" if self.grid == (3, 3) else ""
        return f"WG{cell}{label}"

    def _find_waveguides(self):
        """Give each detected waveguide to its nearest grid cell, then find its components."""
        rows, cols = self.grid
        width, height = self.image.size
        expected = np.array([[(c + 0.5) * width / cols, (r + 0.5) * height / rows]
                             for r in range(rows) for c in range(cols)])
        nearest = {}   # cell -> (distance, box)
        for box in _detect("Waveguide", self.image):
            center = [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2]
            distances = np.linalg.norm(expected - center, axis=1)
            cell = int(distances.argmin())
            if cell not in nearest or distances[cell] < nearest[cell][0]:
                nearest[cell] = (distances[cell], box)

        waveguides = {}
        for cell in range(rows * cols):
            if cell not in nearest:
                waveguides[self._name(cell)] = None
                continue
            box = nearest[cell][1]
            crop = self.image.crop(tuple(box))
            offset = np.array([box[0], box[1], box[0], box[1]])
            waveguide = {"box": box, "crop": crop, "offset": offset}
            for component in COMPONENTS:
                found = _detect(component, crop)
                waveguide[component] = found[0] + offset if len(found) else None
            waveguides[self._name(cell)] = waveguide
        return waveguides

    # ---------- intensity ----------
    def _component_intensity(self, box, component, seed=0):
        """Brightness (0-255) over random samples. The same seed gives the same relative
        positions on every waveguide, so the waveguides are comparable."""
        fraction, n = SAMPLING[component]
        x1, y1, x2, y2 = _centered_box(box, SAFE_ZONE_FRACTION[component])
        w, h = (x2 - x1) * np.sqrt(fraction), (y2 - y1) * np.sqrt(fraction)
        patches = []
        for fx, fy in np.random.default_rng(seed).uniform(0, 1, size=(n, 2)):
            left, top = x1 + fx * (x2 - x1 - w), y1 + fy * (y2 - y1 - h)
            patches.append(np.asarray(self.image.crop((left, top, left + w, top + h)),
                                      dtype=np.float64))
        means = np.array([p.mean() for p in patches])
        return {"mean": round(float(means.mean()), 2),
                "std_between_samples": round(float(means.std()), 2),
                "std_within_samples": round(float(np.mean([p.std() for p in patches])), 2)}

    def intensity(self):
        """{waveguide: {component: stats, or None if not detected}}"""
        return {name: wg and {c: None if wg[c] is None else self._component_intensity(wg[c], c)
                              for c in COMPONENTS}
                for name, wg in self.waveguides.items()}

    # ---------- defects ----------
    def _critical_zones(self, wg):
        """The coupling regions, from the incoupler and outcoupler boxes."""
        ic, oc = wg["Incoupler"], wg["Outcoupler"]
        if ic is None or oc is None:
            return None
        return {"zone1": np.array([ic[0], min(ic[1], oc[1]), ic[2], max(ic[3], oc[3])]),
                "zone2": np.array([ic[0], oc[1], oc[2], oc[3]])}

    def _mm_per_px(self):
        widths = [wg["Outcoupler"][2] - wg["Outcoupler"][0] for wg in self.waveguides.values()
                  if wg and wg["Outcoupler"] is not None]
        return OUTCOUPLER_WIDTH_MM / float(np.mean(widths)) if widths else None

    def defects(self):
        """Defects per waveguide, and the yield. A waveguide passes when it was fully
        inspected and has no defect in a critical zone."""
        scale = self._mm_per_px()
        per_waveguide = {}
        for name, wg in self.waveguides.items():
            if wg is None:
                per_waveguide[name] = {"status": "not inspected (waveguide not detected)"}
                continue
            boxes = _detect("Defect", wg["crop"]) + wg["offset"]
            wg["defects"] = boxes
            zones = self._critical_zones(wg)
            if zones is None:
                per_waveguide[name] = {
                    "status": "not inspected (incoupler or outcoupler not detected)",
                    "total_defects": len(boxes)}
                continue

            masks = {zone: _centers_inside(box, boxes) for zone, box in zones.items()}
            # The zones overlap: count a defect that lies in both only once.
            critical = masks["zone1"] | masks["zone2"]
            wg["critical"] = critical
            areas = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1]) * scale ** 2
            per_waveguide[name] = {
                "status": "fail" if critical.any() else "pass",
                "total_defects": len(boxes),
                "critical_defects": int(critical.sum()),
                "zone1_defects": int(masks["zone1"].sum()),
                "zone2_defects": int(masks["zone2"].sum()),
                "largest_defect_mm2": round(float(areas.max()), 4) if len(areas) else 0,
                "largest_critical_defect_mm2":
                    round(float(areas[critical].max()), 4) if critical.any() else 0,
            }

        passed = sum(d["status"] == "pass" for d in per_waveguide.values())
        failed = sum(d["status"] == "fail" for d in per_waveguide.values())
        total = len(per_waveguide)
        return {"yield_percent": round(100 * passed / total, 1),
                "passed": passed, "failed": failed,
                "not_inspected": total - passed - failed,
                "waveguides": per_waveguide}

    # ---------- pictures ----------
    def _draw_names(self, draw):
        size = self.image.width // 60
        for name, wg in self.waveguides.items():
            if wg:
                draw.text((wg["box"][0], wg["box"][1]), name, fill="white", font_size=size,
                          stroke_width=max(1, size // 12), stroke_fill="black")

    def draw_components(self):
        """The detected components and the zones the intensity is sampled from."""
        img = self.image.convert("RGB")
        draw = ImageDraw.Draw(img)
        line = max(2, self.image.width // 600)
        for wg in filter(None, self.waveguides.values()):
            for component, color in COMPONENT_COLORS.items():
                if wg[component] is not None:
                    draw.rectangle(list(wg[component]), outline=color, width=line)
                    safe = _centered_box(wg[component], SAFE_ZONE_FRACTION[component])
                    draw.rectangle(list(safe), outline=color, width=max(1, line // 2))
        self._draw_names(draw)
        return img

    def draw_defects(self):
        """Critical zones (shaded), critical defects (red) and other defects (white).
        Call defects() first."""
        base = self.image.convert("RGBA")
        overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
        shade = ImageDraw.Draw(overlay)
        line = max(2, self.image.width // 600)
        for wg in filter(None, self.waveguides.values()):
            zones = self._critical_zones(wg)
            if zones:
                shade.rectangle(list(zones["zone1"]), fill=(255, 165, 0, 50),
                                outline=(255, 165, 0, 220), width=line)
                shade.rectangle(list(zones["zone2"]), fill=(80, 140, 255, 50),
                                outline=(80, 140, 255, 220), width=line)
        img = Image.alpha_composite(base, overlay).convert("RGB")
        draw = ImageDraw.Draw(img)
        for wg in filter(None, self.waveguides.values()):
            critical = wg.get("critical", np.zeros(len(wg["defects"]), dtype=bool))
            for box, is_critical in zip(wg["defects"], critical):
                draw.rectangle(list(box), outline="red" if is_critical else "white", width=line)
        self._draw_names(draw)
        return img


def analyze(image_path, analysis="both", grid_rows=3, grid_cols=3):
    """Run the analysis and save the annotated pictures in the annotated/
    folder of config.UPLOADS_DIR (the system's temporary folder).
    analysis: "intensity", "defects" or "both"."""
    path = Path(image_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"There is no image at {path}")

    qc = QualityControl(path, grid_rows, grid_cols)
    out_dir = config.UPLOADS_DIR / "annotated"
    out_dir.mkdir(parents=True, exist_ok=True)
    # Two images can have the same name in different folders.
    stem = f"{path.stem}_{hashlib.sha1(str(path).encode()).hexdigest()[:6]}"
    suffix = f"{grid_rows}x{grid_cols}"
    result = {"image": path.name, "grid": suffix,
              "waveguides_detected": sum(wg is not None for wg in qc.waveguides.values()),
              "annotated_images": []}

    def save(img, kind):
        file = out_dir / f"{stem}_{kind}_{suffix}.jpg"
        img.save(file, quality=90)
        result["annotated_images"].append(str(file))

    if analysis in ("intensity", "both"):
        result["intensity_0_to_255"] = qc.intensity()
        save(qc.draw_components(), "components")
    if analysis in ("defects", "both"):
        result["defects"] = qc.defects()
        save(qc.draw_defects(), "defects")
    return result


if __name__ == "__main__":
    print(json.dumps(analyze(sys.argv[1], "both", *map(int, sys.argv[2:4])), indent=2))
