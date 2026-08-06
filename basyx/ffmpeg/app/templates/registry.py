from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from app.core.exceptions import TemplateNotFoundError, TemplateValidationError
from app.templates.loader import TemplateLoader
from app.templates.models import PreparedTemplate, TemplateReference
from app.templates.schema import TemplateDefinition
from app.templates.validator import TemplateValidator


class TemplateRegistry:
    """Immutable version-aware registry populated exclusively from YAML files."""

    def __init__(self, loader: TemplateLoader, validator: TemplateValidator) -> None:
        self.validator = validator
        versions: dict[str, dict[int, TemplateDefinition]] = {}
        for definition in loader.load():
            by_version = versions.setdefault(definition.id, {})
            if definition.version in by_version:
                raise TemplateValidationError(
                    f"Duplicate template '{definition.id}@{definition.version}'"
                )
            by_version[definition.version] = definition
        self._templates = MappingProxyType(
            {
                template_id: MappingProxyType(dict(sorted(by_version.items())))
                for template_id, by_version in sorted(versions.items())
            }
        )

    @property
    def count(self) -> int:
        """Return the number of registered template versions."""
        return sum(len(versions) for versions in self._templates.values())

    def get(self, reference: str) -> TemplateDefinition:
        """Resolve an ID, explicit version, or latest-version reference."""
        parsed = TemplateReference.parse(reference)
        versions = self._templates.get(parsed.template_id)
        if not versions:
            raise TemplateNotFoundError(f"Template '{parsed.template_id}' was not found")
        version = parsed.version if parsed.version is not None else max(versions)
        template = versions.get(version)
        if template is None:
            raise TemplateNotFoundError(f"Template '{parsed.template_id}@{version}' was not found")
        return template

    def prepare(
        self, reference: str, parameters: Mapping[str, Any] | None = None
    ) -> PreparedTemplate:
        """Resolve a template and render its validated runtime pipeline."""
        return self.validator.prepare(self.get(reference), parameters)

    def list_templates(self, category: str | None = None) -> list[dict[str, Any]]:
        """Return discoverable metadata for all registered versions."""
        items: list[dict[str, Any]] = []
        normalized_category = category.strip().lower() if category else None
        for versions in self._templates.values():
            latest = max(versions)
            for version, template in versions.items():
                if normalized_category and template.category != normalized_category:
                    continue
                items.append(self._metadata(template, latest == version, details=False))
        return items

    def template_details(self, reference: str) -> dict[str, Any]:
        """Return complete metadata and rendered-independent pipeline documentation."""
        template = self.get(reference)
        latest = max(self._templates[template.id]) == template.version
        return self._metadata(template, latest, details=True)

    def categories(self) -> list[str]:
        """Return categories discovered from registered YAML definitions."""
        return sorted(
            {
                template.category
                for versions in self._templates.values()
                for template in versions.values()
            }
        )

    @staticmethod
    def _metadata(template: TemplateDefinition, latest: bool, *, details: bool) -> dict[str, Any]:
        payload = template.model_dump(mode="json")
        if not details:
            payload.pop("pipeline", None)
            payload.pop("output", None)
        return {
            **payload,
            "reference": f"{template.id}@{template.version}",
            "latest": latest,
        }
