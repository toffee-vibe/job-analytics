class DomainError(Exception):
    """Нарушение правил предметной области."""


class NotFoundError(DomainError):
    pass
