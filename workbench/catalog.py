"""Object catalogue: pinned records, evidence items, facts and search."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from workbench.provenance import Item, ProvenanceError, item_from_dict
from workbench.units import ECLIPTIC_J2000

DATA = Path(__file__).resolve().parent / "data"
DEFAULT_CATALOG = DATA / "objects.json"


class CatalogError(ValueError):
    pass


@dataclass
class ObjectRecord:
    id: str
    name: str
    group: str
    kind: str
    summary: str
    items: list[Item]
    facts: dict = field(default_factory=dict)
    unknown: list[str] = field(default_factory=list)
    radius_km: float | None = None
    color: str = "#8fb7ff"
    texture: str | None = None
    ra_deg: float | None = None
    dec_deg: float | None = None
    distance_ly: float | None = None
    frame: str = ECLIPTIC_J2000.name
    model: str | None = None

    def item(self, ident: str) -> Item:
        for entry in self.items:
            if entry.id == ident:
                return entry
        raise CatalogError(f"{self.name} has no source {ident!r}.")

    def drawer(self) -> list[str]:
        from workbench.provenance import drawer_text
        subtitle = f"{self.group} - {self.kind} - frame {self.frame}"
        return drawer_text(self.name, subtitle, self.items, self.unknown)


class Catalog:
    def __init__(self, path: Path | str = DEFAULT_CATALOG):
        self.path = Path(path)
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise CatalogError(f"Cannot read catalogue {self.path}: {exc}") from None
        rows = raw.get("objects") if isinstance(raw, dict) else raw
        if not isinstance(rows, list) or not rows:
            raise CatalogError("Catalogue must hold a non-empty list of objects.")
        self.pinned = raw.get("pinned", {}) if isinstance(raw, dict) else {}
        self.objects: list[ObjectRecord] = []
        self.by_id: dict[str, ObjectRecord] = {}
        for row in rows:
            record = self._parse(row)
            if record.id in self.by_id:
                raise CatalogError(f"Duplicate object id {record.id!r}.")
            self.objects.append(record)
            self.by_id[record.id] = record

    def _parse(self, raw: dict) -> ObjectRecord:
        required = ("id", "name", "group", "kind", "summary")
        missing = [key for key in required if not str(raw.get(key, "")).strip()]
        if missing:
            raise CatalogError(f"Object record misses {missing}.")
        items = [item_from_dict(entry) for entry in raw.get("items", [])]
        if not items:
            raise CatalogError(f"{raw['id']}: at least one evidence item is required.")
        seen_items: set[str] = set()
        assets = Path(__file__).resolve().parent.parent / "assets" / "images"
        for entry in items:
            try:
                entry.validate()
            except ProvenanceError as exc:
                raise CatalogError(str(exc)) from None
            if entry.id in seen_items:
                raise CatalogError(f"{raw['id']}: duplicate evidence id {entry.id!r}.")
            seen_items.add(entry.id)
            if entry.asset and not (assets / entry.asset).is_file():
                raise CatalogError(f"{entry.id}: asset {entry.asset!r} is missing from assets/images.")
        known = seen_items
        for source in raw.get("facts", {}).values():
            if isinstance(source, dict) and source.get("item") and source["item"] not in known:
                raise CatalogError(f"{raw['id']}: fact points at missing item {source['item']!r}.")
        radius = raw.get("radius_km")
        try:
            radius_value = None if radius in (None, "") else float(radius)
            ra = None if raw.get("ra_deg") is None else float(raw["ra_deg"])
            dec = None if raw.get("dec_deg") is None else float(raw["dec_deg"])
            distance = None if raw.get("distance_ly") is None else float(raw["distance_ly"])
        except (TypeError, ValueError):
            raise CatalogError(f"{raw['id']}: radius and sky values must be numbers.") from None
        return ObjectRecord(
            id=str(raw["id"]).strip(),
            name=str(raw["name"]).strip(),
            group=str(raw["group"]).strip(),
            kind=str(raw["kind"]).strip().lower(),
            summary=str(raw["summary"]).strip(),
            items=items,
            facts=dict(raw.get("facts", {})),
            unknown=[str(v) for v in raw.get("unknown", [])],
            radius_km=radius_value,
            color=str(raw.get("color", "#8fb7ff")),
            texture=raw.get("texture"),
            ra_deg=ra,
            dec_deg=dec,
            distance_ly=distance,
            frame=str(raw.get("frame", ECLIPTIC_J2000.name)),
            model=raw.get("model"),
        )

    def get(self, ident: str) -> ObjectRecord:
        try:
            return self.by_id[ident]
        except KeyError:
            raise CatalogError(f"Unknown object id {ident!r}.") from None

    def search(self, query: str, limit: int = 12) -> list[ObjectRecord]:
        q = (query or "").strip().casefold()
        if not q:
            return self.objects[:limit]
        scored = []
        for record in self.objects:
            name = record.name.casefold()
            if name.startswith(q):
                score = 3
            elif q in name or q in record.id.casefold():
                score = 2
            elif all(word in f"{name} {record.summary.casefold()}" for word in q.split()):
                score = 1
            else:
                continue
            scored.append((score, record.name, record))
        scored.sort(key=lambda row: (-row[0], row[1]))
        return [row[2] for row in scored[:limit]]

    def groups(self) -> list[str]:
        seen: list[str] = []
        for record in self.objects:
            if record.group not in seen:
                seen.append(record.group)
        return seen

    def evidence(self, ident: str) -> list[Item]:
        return list(self.get(ident).items)
