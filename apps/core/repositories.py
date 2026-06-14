"""
Repository pattern base class.

Repositories encapsulate persistence so the service layer never touches the
Django ORM directly. This keeps domain/business logic testable and lets us
swap or optimise queries in one place per aggregate.
"""
from __future__ import annotations

from typing import Generic, TypeVar
from uuid import UUID

from django.db import models

ModelT = TypeVar("ModelT", bound=models.Model)


class BaseRepository(Generic[ModelT]):
    """Generic CRUD repository over a single Django model."""

    model: type[ModelT]

    def __init__(self, model: type[ModelT] | None = None) -> None:
        if model is not None:
            self.model = model
        if not getattr(self, "model", None):
            raise TypeError(f"{type(self).__name__} requires a `model`.")

    def get(self, pk: UUID | int | str) -> ModelT | None:
        return self.model._default_manager.filter(pk=pk).first()

    def all(self) -> models.QuerySet[ModelT]:
        return self.model._default_manager.all()

    def filter(self, **kwargs: object) -> models.QuerySet[ModelT]:
        return self.model._default_manager.filter(**kwargs)

    def create(self, **kwargs: object) -> ModelT:
        return self.model._default_manager.create(**kwargs)

    def update(self, instance: ModelT, **kwargs: object) -> ModelT:
        for field, value in kwargs.items():
            setattr(instance, field, value)
        instance.save(update_fields=list(kwargs.keys()) or None)
        return instance

    def delete(self, instance: ModelT) -> None:
        instance.delete()

    def exists(self, **kwargs: object) -> bool:
        return self.model._default_manager.filter(**kwargs).exists()
