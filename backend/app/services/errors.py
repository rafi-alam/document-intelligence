"""Failures that services report. The API layer turns them into HTTP responses."""


class DocumentNotFoundError(Exception):
    pass


class ReprocessNotAllowedError(Exception):
    pass
