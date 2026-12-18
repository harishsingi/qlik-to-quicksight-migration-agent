"""Typed data model for the Qlik inventory and the migration outputs."""
from dataclasses import dataclass, field


@dataclass
class Visual:
    id: str
    type: str
    title: str
    dimensions: list = field(default_factory=list)
    expressions: list = field(default_factory=list)


@dataclass
class Sheet:
    id: str
    name: str
    monthly_views: int
    criticality: str
    visuals: list = field(default_factory=list)


@dataclass
class QlikApp:
    id: str
    name: str
    data_connections: list = field(default_factory=list)
    fields: list = field(default_factory=list)
    sheets: list = field(default_factory=list)


@dataclass
class Inventory:
    apps: list = field(default_factory=list)
    quarantined: list = field(default_factory=list)

    @property
    def sheets(self):
        return [s for app in self.apps for s in app.sheets]

    def app_for_sheet(self, sheet_id):
        for app in self.apps:
            for sheet in app.sheets:
                if sheet.id == sheet_id:
                    return app
        return None


@dataclass
class Assessment:
    app_id: str
    sheet_id: str
    sheet_name: str
    score: int
    band: str
    disposition: str  # "migrate" or "retire"
    reasons: list = field(default_factory=list)
    counts: dict = field(default_factory=dict)


@dataclass
class ExpressionMapping:
    source: str
    translated: str | None
    status: str  # "translated", "partial" or "unsupported"
    notes: list = field(default_factory=list)


@dataclass
class VisualMapping:
    visual_id: str
    source_type: str
    target_type: str | None
    status: str  # "mapped" or "unsupported"
    notes: list = field(default_factory=list)


@dataclass
class SheetMapping:
    app_id: str
    sheet_id: str
    visuals: list = field(default_factory=list)
    expressions: list = field(default_factory=list)
    unsupported: list = field(default_factory=list)
    explanation: str = ""
