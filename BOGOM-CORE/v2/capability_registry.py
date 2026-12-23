"""Resolve declared capabilities from trusted local providers; never import a plugin."""
from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class Need:
    capability: str
    major: int = 1
    component: Optional[str] = None


@dataclass(frozen=True)
class Provider:
    component: str
    provides: Need
    package: Optional[str] = None
    dependencies: tuple[Need, ...] = ()
    permissions: frozenset[str] = field(default_factory=frozenset)
    resources: tuple[tuple[str, int], ...] = ()
    probe_ok: bool = False

    @property
    def key(self):
        return self.package, self.component, self.provides.capability

    @property
    def label(self):
        return f"{self.package or 'shared'}/{self.component}:{self.provides.capability}"


@dataclass(frozen=True)
class Binding:
    provider: Provider
    dependencies: tuple["Binding", ...]


@dataclass(frozen=True)
class Rejection:
    provider: str
    reason: str


@dataclass(frozen=True)
class Resolution:
    binding: Optional[Binding]
    rejected: tuple[Rejection, ...] = ()


class Registry:
    """A snapshot of what this process has independently verified and allowed."""

    def __init__(self, providers, *, permissions=(), resources=None):
        items = tuple(providers)
        keys = set()
        for item in items:
            if (not item.component or not item.provides.capability
                    or item.provides.component is not None
                    or type(item.provides.major) is not int or item.provides.major < 1
                    or any(type(amount) is not int or amount < 0 for _, amount in item.resources)):
                raise ValueError(f"Invalid provider description: {item.label}")
            if item.key in keys:
                raise ValueError(f"Duplicate provider: {item.label}")
            keys.add(item.key)
        capacity = dict(resources or {})
        if any(type(n) is not int or n < 0 for n in capacity.values()):
            raise ValueError("Invalid resource snapshot")
        self._providers = items
        self._permissions = frozenset(permissions)
        self._resources = capacity

    def _candidates(self, need, package):
        eligible = (p for p in self._providers if p.provides.capability == need.capability)
        if need.component is None:
            # An unnamed request does not override package ordering and never leaves this package.
            return sorted((p for p in eligible if p.package is None or p.package == package),
                          key=lambda p: (p.package is None, p.component))
        return sorted(
            (p for p in eligible if p.package is None or
             (p.package == package and p.component == need.component)),
            key=lambda p: (p.package is None, p.component != need.component, p.component),
        )

    def resolve(self, need, *, package=None):
        return self._resolve(need, package, frozenset())

    def _resolve(self, need, package, ancestors):
        denied = []
        for candidate in self._candidates(need, package):
            reason = None
            if candidate.key in ancestors:
                reason = "dependency_cycle"
            elif candidate.provides.major != need.major:
                reason = "incompatible_contract"
            elif candidate.probe_ok is not True:
                reason = "probe_unavailable"
            elif not candidate.permissions <= self._permissions:
                reason = "permission_missing"
            elif any(self._resources.get(resource, 0) < amount
                     for resource, amount in candidate.resources):
                reason = "resource_unavailable"
            bindings = []
            if reason is None:
                # A shared provider resolves its own children from shared scope, not the caller's package.
                for dependency in candidate.dependencies:
                    resolution = self._resolve(dependency, candidate.package, ancestors | {candidate.key})
                    if resolution.binding is None:
                        reason = f"dependency_unavailable:{dependency.capability}"
                        denied.extend(resolution.rejected)
                        break
                    bindings.append(resolution.binding)
            if reason is None:
                return Resolution(Binding(candidate, tuple(bindings)), tuple(denied))
            denied.append(Rejection(candidate.label, reason))
        return Resolution(None, tuple(denied) or (Rejection("", "no_provider"),))
