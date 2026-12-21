"""Barramento leve e síncrono de eventos internos de domínio."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, TypeVar
from uuid import uuid4


@dataclass(frozen=True, slots=True)
class DomainEvent:
    """Evento base emitido pelo núcleo da aplicação."""

    event_id: str = field(default_factory=lambda: str(uuid4()))
    occurred_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))
    payload: dict[str, Any] = field(default_factory=dict)


E = TypeVar("E", bound=DomainEvent)
EventHandler = Callable[[Any], None]


class EventBus:
    """Publicador/assinante em memória desacoplado da interface gráfica."""

    def __init__(self) -> None:
        self._subscribers: dict[type[DomainEvent], list[EventHandler]] = defaultdict(list)

    def subscribe(self, event_type: type[E], handler: Callable[[E], None]) -> None:
        """Inscreve um listener para um tipo específico de evento."""
        handlers = self._subscribers[event_type]
        if handler not in handlers:
            handlers.append(handler)

    def unsubscribe(self, event_type: type[E], handler: Callable[[E], None]) -> None:
        """Remove um listener previamente inscrito."""
        handlers = self._subscribers.get(event_type)
        if handlers and handler in handlers:
            handlers.remove(handler)

    def publish(self, event: DomainEvent) -> None:
        """Notifica listeners inscritos exatamente no tipo do evento."""
        for handler in list(self._subscribers.get(type(event), ())):
            handler(event)

    def clear(self) -> None:
        """Remove todas as inscrições registradas."""
        self._subscribers.clear()
