import re

from orderflow.constants import ORDER_STATUSES
from orderflow.errors import ValidationError

SKU_PATTERN = re.compile(r"^[A-Z]{3}-\d{2}$")


def check_status(status):
    if status not in ORDER_STATUSES:
        raise ValidationError("unknown status: %s (expected one of %s)" % (status, ", ".join(ORDER_STATUSES)))
    return status


def check_sku(sku):
    if not SKU_PATTERN.match(sku):
        raise ValidationError("bad sku: %s" % sku)
    return sku


def check_qty(qty):
    value = int(qty)
    if value <= 0:
        raise ValidationError("quantity must be positive: %s" % qty)
    return value
