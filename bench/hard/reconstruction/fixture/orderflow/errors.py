class OrderflowError(Exception):
    pass


class NotFound(OrderflowError):
    pass


class ValidationError(OrderflowError):
    pass
