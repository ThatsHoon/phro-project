from dataclasses import dataclass


@dataclass
class Product:
    sku: str
    name: str
    category: str
    price: float
    stock: int
    warehouse: str


@dataclass
class OrderLine:
    sku: str
    qty: int
    unit_price: float
