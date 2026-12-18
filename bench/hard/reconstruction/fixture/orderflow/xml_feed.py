import xml.etree.ElementTree as ET

from orderflow.inventory import load_products


def build_product_feed(products=None):
    if products is None:
        products = load_products()
    root = ET.Element("feed", version="2")
    for product in products:
        item = ET.SubElement(root, "item", sku=product.sku)
        ET.SubElement(item, "title").text = product.name
        ET.SubElement(item, "price", currency="USD").text = "%.2f" % product.price
        ET.SubElement(item, "availability").text = "in stock" if product.stock > 0 else "out of stock"
    return ET.tostring(root, encoding="unicode")


def write_feed(path):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(build_product_feed())
    return path
