from orderflow import settings
from orderflow.errors import NotFound
from orderflow.models import Product
from orderflow.storage import read_csv


def load_products():
    return [
        Product(
            sku=row["sku"],
            name=row["name"],
            category=row["category"],
            price=float(row["price"]),
            stock=int(row["stock"]),
            warehouse=row["warehouse"],
        )
        for row in read_csv("products.csv")
    ]


def product_index():
    return {product.sku: product for product in load_products()}


def get_product(sku):
    try:
        return product_index()[sku]
    except KeyError:
        raise NotFound("product %s not found" % sku) from None


def low_stock(threshold=None):
    if threshold is None:
        threshold = settings.get_int("low_stock_threshold")
    found = [product for product in load_products() if product.stock < threshold]
    return sorted(found, key=lambda product: (product.stock, product.sku))
