"""Inventory agent: reads Qlik app metadata through the read_inventory
tool and normalises it into the typed model. Malformed sheets are
quarantined with a reason instead of failing the whole run; a malformed
top-level structure raises InventoryError.
"""
from ..exceptions import InventoryError
from ..models import Inventory, QlikApp, Sheet, Visual
from .base import BaseAgent


class InventoryAgent(BaseAgent):
    name = "inventory"

    def run(self, context):
        raw = self.tools.call("read_inventory", {"path": str(context["inventory_path"])})
        if not isinstance(raw, dict) or not isinstance(raw.get("apps"), list):
            raise InventoryError("inventory JSON must be an object with an 'apps' list")
        inventory = Inventory()
        seen_sheet_ids = set()
        for app_raw in raw["apps"]:
            app = QlikApp(id=app_raw.get("id", ""), name=app_raw.get("name", ""),
                          data_connections=list(app_raw.get("data_connections", [])),
                          fields=list(app_raw.get("fields", [])))
            for sheet_raw in app_raw.get("sheets", []):
                sheet, problem = self._parse_sheet(sheet_raw, seen_sheet_ids)
                if problem:
                    inventory.quarantined.append(
                        {"app_id": app.id, "sheet": sheet_raw.get("id"),
                         "reason": problem})
                    self.log.warning("quarantined sheet %s: %s",
                                     sheet_raw.get("id"), problem)
                    continue
                seen_sheet_ids.add(sheet.id)
                app.sheets.append(sheet)
            inventory.apps.append(app)
        self.log.info("inventory: %d apps, %d sheets, %d quarantined",
                      len(inventory.apps), len(inventory.sheets),
                      len(inventory.quarantined))
        context["inventory"] = inventory
        return context

    @staticmethod
    def _parse_sheet(raw, seen_ids):
        if not raw.get("id") or not raw.get("name"):
            return None, "sheet is missing id or name"
        if raw["id"] in seen_ids:
            return None, f"duplicate sheet id: {raw['id']}"
        if not isinstance(raw.get("visuals"), list) or not raw["visuals"]:
            return None, "sheet has no visuals"
        visuals = []
        for v in raw["visuals"]:
            if not v.get("id") or not v.get("type"):
                return None, f"visual on sheet {raw['id']} is missing id or type"
            visuals.append(Visual(id=v["id"], type=v["type"],
                                  title=v.get("title", ""),
                                  dimensions=list(v.get("dimensions", [])),
                                  expressions=list(v.get("expressions", []))))
        return Sheet(id=raw["id"], name=raw["name"],
                     monthly_views=int(raw.get("monthly_views", 0)),
                     criticality=str(raw.get("criticality", "low")),
                     visuals=visuals), None
