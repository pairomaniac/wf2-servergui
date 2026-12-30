"""`car restriction`: which cars a race or a cup allows."""

from typing import Any

from .files import ListFile, drop_count

ALL, ONLY, EXCEPT = "all", "only", "except"
BANNED = "reverse rule"


class CarRules(ListFile):
    """A file whose items can each limit the cars."""

    def cars(self, index: int) -> tuple[str, set[str]] | None:
        """(ALL, ONLY or EXCEPT, car ids), or None for a rule this program does not know."""
        return self._rules(self.items[index].get("car restriction", []))

    def item_meaning(self, item: dict) -> tuple[dict, dict]:
        """The order of the cars does not count."""
        fields, rest = super().item_meaning(item)
        entries = rest.get("car restriction", [])
        if rules := self._rules(entries):
            known = {"flags", "allowed car type", "bbmeta"}
            others = [
                (each["allowed car type"], more)
                for each in entries or []
                if (more := {key: each[key] for key in each.keys() - known})
            ]
            rest["car restriction"] = rules, others
        return fields, rest

    @staticmethod
    def _rules(entries: Any) -> tuple[str, set[str]] | None:
        if not entries:
            return ALL, set()
        try:
            rules = {entry["flags"].strip() for entry in entries}
            ids = {entry["allowed car type"] for entry in entries}
        except (TypeError, KeyError, AttributeError):
            return None
        if not all(isinstance(car, str) for car in ids):
            return None
        if rules == {""}:
            return ONLY, ids
        return (EXCEPT, ids) if rules == {BANNED} else None

    def set_cars(self, index: int, rule: str, cars: set[str]) -> None:
        """Entries that stay are kept as they are."""
        entries = self.items[index].get("car restriction") or []
        kept = {e["allowed car type"]: e for e in entries} if self.cars(index) else {}
        result = []
        if rule != ALL:
            for car in [*(c for c in kept if c in cars), *sorted(cars - kept.keys())]:
                flags = BANNED if rule == EXCEPT else ""
                result.append({**kept.get(car, {"allowed car type": car}), "flags": flags})
        drop_count(result)
        self.items[index]["car restriction"] = result
