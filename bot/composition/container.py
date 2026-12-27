"""Builds an object from the types and names in its constructor."""

import inspect
from collections.abc import Mapping
from types import NoneType, UnionType
from typing import Any, get_args

_MISSING = object()


class UnavailableError(LookupError):
    """Raised when something an object can't work without is turned off."""


class Container:
    def __init__(self, instances: Mapping[type, object], values: Mapping[str, object]) -> None:
        self._instances = dict(instances)
        self._values = values

    def build[T](self, cls: type[T]) -> T:
        arguments = {}
        for name, parameter in inspect.signature(cls).parameters.items():
            if parameter.kind is parameter.VAR_KEYWORD:
                continue
            value = self._value(name, parameter)
            if value is not _MISSING:
                arguments[name] = value
        return cls(**arguments)

    def _value(self, name: str, parameter: inspect.Parameter) -> object:
        kind, optional = self._unwrap(parameter.annotation)
        if kind in self._instances:
            instance = self._instances[kind]
            if instance is None and not optional:
                raise UnavailableError(name)
            return instance
        if name in self._values:
            return self._values[name]
        has_default = parameter.default is not parameter.empty
        if has_default or not inspect.isclass(kind) or kind.__module__ == 'builtins':
            return _MISSING
        # Shared, so everyone who asks for it also shares its cache.
        self._instances[kind] = self.build(kind)
        return self._instances[kind]

    @staticmethod
    def _unwrap(annotation: Any) -> tuple[Any, bool]:
        if not isinstance(annotation, UnionType):
            return annotation, False
        [kind, *_] = [member for member in get_args(annotation) if member is not NoneType]
        return kind, NoneType in get_args(annotation)
