"""Provenance records shown in every object's Sources drawer.

Every visual and every number in the workbench points at one of these items.
The validator is deliberately strict: an item without a licence, access date,
source URL and content kind does not load, so the drawer cannot show an
uncredited asset.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from urllib.parse import urlsplit

KINDS = (
    "observation",     # measured or recorded, e.g. the EHT radio image
    "reconstruction",  # derived image product, e.g. an interferometric map
    "measurement",     # a number from a catalogue or fact sheet
    "ephemeris",       # computed positions from a named model
    "simulation",      # physics computation run by this app
    "illustration",    # artist or procedural depiction, not data
)


class ProvenanceError(ValueError):
    pass


def _valid_date(text: str) -> bool:
    try:
        value = date.fromisoformat(str(text))
    except ValueError:
        return False
    return value <= date.today()


@dataclass(frozen=True)
class Item:
    """One credited piece of evidence."""

    id: str
    title: str
    publisher: str
    url: str
    accessed: str
    kind: str
    rights: str
    note: str = ""
    asset: str | None = None

    def validate(self) -> None:
        if not self.id or not self.id.strip():
            raise ProvenanceError("Every evidence item needs an id.")
        if self.kind not in KINDS:
            raise ProvenanceError(f"{self.id}: unknown kind {self.kind!r}.")
        if not self.title.strip() or not self.publisher.strip():
            raise ProvenanceError(f"{self.id}: title and publisher are required.")
        if not self.rights.strip():
            raise ProvenanceError(f"{self.id}: rights statement is required.")
        if not _valid_date(self.accessed):
            raise ProvenanceError(f"{self.id}: access date must be ISO YYYY-MM-DD and not in the future.")
        try:
            parts = urlsplit(self.url)
            hostname = parts.hostname
        except ValueError:
            raise ProvenanceError(f"{self.id}: source URL is malformed.") from None
        if parts.scheme != "https" or not hostname:
            raise ProvenanceError(f"{self.id}: source URL must be https.")
        if self.asset and ("/" in self.asset or "\\" in self.asset):
            raise ProvenanceError(f"{self.id}: asset must be a bare file name in assets/images.")

    def lines(self) -> list[str]:
        lines = [
            f"[{self.kind}] {self.title}",
            f"  {self.publisher} - accessed {self.accessed}",
            f"  Rights: {self.rights}",
            f"  {self.url}",
        ]
        if self.note:
            lines.insert(2, f"  {self.note}")
        return lines


def item_from_dict(raw: dict) -> Item:
    if not isinstance(raw, dict):
        raise ProvenanceError("Each evidence item must be a JSON object.")
    return Item(
        id=str(raw.get("id", "")).strip(),
        title=str(raw.get("title", "")).strip(),
        publisher=str(raw.get("publisher", "")).strip(),
        url=str(raw.get("url", "")).strip(),
        accessed=str(raw.get("accessed", "")).strip(),
        kind=str(raw.get("kind", "")).strip().lower(),
        rights=str(raw.get("rights", "")).strip(),
        note=str(raw.get("note", "")).strip(),
        asset=(str(raw["asset"]).strip() if raw.get("asset") else None),
    )


def drawer_text(title: str, subtitle: str, items: list[Item], unknowns: list[str] | None = None) -> list[str]:
    lines = [title, subtitle, ""]
    for item in items:
        lines.extend(item.lines())
        lines.append("")
    if unknowns:
        lines.append("Not established by the pinned records:")
        lines.extend(f"  ? {text}" for text in unknowns)
    return lines
