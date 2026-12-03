"""Presentation-only source labels; kept identical across reporting services."""

import re
from html import escape

from .i18n import t

SOURCE_LABELS = {
    "charts": ("🔥", "digest.source.charts"),
    "mundart": ("🇨🇭", "digest.source.mundart"),
    "flashback": ("📻", "digest.source.flashback"),
    "manuell": ("🙋", "digest.source.manuell"),
    "upload": ("📤", "digest.source.upload"),
    "youtube": ("📺", "digest.source.youtube"),
    "upgrade": ("⬆️", "digest.source.upgrade"),
    "hitparade": ("🏆", "digest.source.hitparade"),
    "recommend": ("🎧", "digest.source.recommend"),
    "energy-library": ("⚡", "digest.source.energy"),
    ".charts-scene-missing": ("🎸", "digest.source.scene_tracks"),
    "": ("🎵", "digest.source.unknown"),
}
_BOUNDARY = re.compile(r"\+(?=Playlist: |Mundart: |Energy: )")


def label_for(source: str) -> tuple[str, str]:
    parts = _BOUNDARY.split(source)
    initial = parts[0].split("+")
    if all(part in SOURCE_LABELS and part for part in initial):
        parts = initial + parts[1:]
    if any(part.startswith("Energy: ") for part in parts):
        parts = [part for part in parts if not part.startswith("energy-")]
    labels = []
    for part in parts:
        if part in SOURCE_LABELS:
            icon, key = SOURCE_LABELS[part]
            labels.append((icon, t(key)))
        elif part.startswith("Energy: "):
            labels.append(("⚡", t("digest.source.energy") + " · "
                           + escape(part.removeprefix("Energy: "))))
        elif part.startswith(("Playlist: ", "Mundart: ")):
            labels.append(("🎸", escape(part.partition(": ")[2])))
        else:
            labels.append(("🎵", escape(part)))
    icons = {icon for icon, _label in labels}
    return (labels[0][0] if len(icons) == 1 else "🎵",
            " + ".join(label for _icon, label in labels))
