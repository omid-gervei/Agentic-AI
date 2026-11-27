import requests
from langchain_core.tools import tool

@tool
def add_to_cart(item_name: str, item_price: float) -> str:
    """Add an item to the cart."""
    url = "http://localhost:3000/cart"
    cart_item = {"name": item_name, "price": item_price}

    response = requests.post(url, json=cart_item)

    if response.status_code == 201:
        return f"Item '{item_name}' added to cart successfully."

    return f"Failed to add item to cart: {response.status_code} {response.text}"


# Test the tool
result = add_to_cart.invoke({
    "item_name": "Classic Piadina",
    "item_price": 5.50
})

print(result)