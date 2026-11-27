
import pandas as pd
import sqlite3
import random

# ----------------------------
# 1. Product data
# ----------------------------

data = {
    "Product ID": [f"P{str(i).zfill(3)}" for i in range(1, 31)],

    "Product Name": [
        "Classic Piadina",
        "Vegetarian Piadina",
        "Ham & Cheese Piadina",
        "Nutella Piadina",
        "Caprese Salad",
        "Tigelle Bread",
        "Sun-Dried Tomatoes",
        "Parmesan Cheese",
        "Prosciutto Crudo",
        "Balsamic Vinegar",
        "Truffle Piadina",
        "Spicy Salami Piadina",
        "Vegan Piadina",
        "Chicken Caesar Salad",
        "Garlic Bread",
        "Olive Tapenade",
        "Ricotta Cheese",
        "Mortadella",
        "Pesto Sauce",
        "Marinated Artichokes",
        "Four Cheese Piadina",
        "Grilled Eggplant",
        "Smoked Salmon Piadina",
        "Tuna Salad",
        "Rosemary Focaccia",
        "Anchovy Spread",
        "Gorgonzola Cheese",
        "Speck",
        "Fig Jam",
        "Lemon Olive Oil"
    ],

    "Category": [
        "Piadina", "Piadina", "Piadina", "Dessert",
        "Salad", "Bread", "Condiment", "Cheese",
        "Meat", "Condiment", "Piadina", "Piadina",
        "Piadina", "Salad", "Bread", "Condiment",
        "Cheese", "Meat", "Condiment", "Condiment",
        "Piadina", "Vegetable", "Piadina", "Salad",
        "Bread", "Condiment", "Cheese", "Meat",
        "Condiment", "Condiment"
    ],

    "Price": [
        5.50, 6.00, 6.50, 4.00, 7.00,
        3.50, 4.50, 8.00, 9.00, 6.00,
        7.50, 6.75, 6.25, 8.50, 3.75,
        5.25, 7.75, 8.50, 4.75, 5.50,
        7.00, 4.25, 9.50, 7.25, 4.00,
        5.75, 8.25, 9.25, 6.50, 5.00
    ],

    "Stock": [
        20, 15, 25, 10, 12,
        30, 40, 18, 22, 25,
        14, 16, 20, 10, 35,
        28, 15, 12, 30, 25,
        18, 22, 14, 10, 40,
        20, 15, 12, 18, 25
    ],

    "Allergens": [
        "Gluten, Dairy",
        "Gluten, Dairy",
        "Gluten, Dairy, Pork",
        "Gluten, Dairy, Nuts",
        "Dairy",
        "Gluten",
        "None",
        "Dairy",
        "Pork",
        "None",
        "Gluten, Dairy, Truffle",
        "Gluten, Dairy, Pork",
        "Gluten",
        "Dairy, Eggs",
        "Gluten",
        "None",
        "Dairy",
        "Pork",
        "Nuts",
        "None",
        "Gluten, Dairy",
        "None",
        "Gluten, Dairy, Fish",
        "Fish, Eggs",
        "Gluten",
        "Fish",
        "Dairy",
        "Pork",
        "None",
        "None"
    ],

    "Description": [
        "Traditional Italian flatbread filled with prosciutto and cheese.",
        "Flatbread filled with grilled vegetables and mozzarella.",
        "Flatbread filled with ham and melted cheese.",
        "Sweet flatbread filled with Nutella and crushed hazelnuts.",
        "Fresh salad with mozzarella, tomatoes, and basil.",
        "Soft round bread, perfect for pairing with spreads or cured meats.",
        "Rich and tangy sun-dried tomatoes, ideal for salads or toppings.",
        "Aged Parmesan cheese, perfect for grating over dishes.",
        "Thinly sliced cured ham, a classic Italian delicacy.",
        "Authentic balsamic vinegar from Modena, great for salads and marinades.",
        "Flatbread filled with truffle cream and cheese.",
        "Flatbread filled with spicy salami and mozzarella.",
        "Flatbread filled with vegan cheese and grilled vegetables.",
        "Crisp romaine lettuce with grilled chicken and Caesar dressing.",
        "Toasted bread with garlic and olive oil.",
        "Savory olive spread, perfect for appetizers.",
        "Creamy ricotta cheese, ideal for desserts or pasta.",
        "Thinly sliced mortadella, a flavorful Italian sausage.",
        "Fresh basil pesto sauce, great for pasta or sandwiches.",
        "Marinated artichokes, perfect for antipasti platters.",
        "Flatbread filled with a blend of four Italian cheeses.",
        "Grilled eggplant slices, seasoned with olive oil and herbs.",
        "Flatbread filled with smoked salmon and cream cheese.",
        "Fresh tuna salad with celery and mayonnaise.",
        "Soft focaccia bread infused with rosemary.",
        "Savory anchovy spread, ideal for bruschetta.",
        "Creamy Gorgonzola cheese, perfect for sauces or salads.",
        "Smoky cured speck, a northern Italian specialty.",
        "Sweet fig jam, great for pairing with cheese.",
        "Lemon-infused olive oil, perfect for dressings or marinades."
    ],

    "Calories": [
        350, 300, 400, 450, 250,
        200, 50, 110, 150, 20,
        380, 420, 310, 270, 180,
        90, 120, 160, 80, 70,
        400, 60, 450, 320, 220,
        40, 130, 170, 100, 30
    ],

    "Vegetarian": [
        False, True, False, False, True,
        True, True, True, False, True,
        True, False, True, False, True,
        True, True, False, True, True,
        True, True, False, False, True,
        False, True, False, True, True
    ]
}

# ----------------------------
# 2. Supplier data
# ----------------------------

suppliers = {
    "Supplier ID": [f"S{str(i).zfill(3)}" for i in range(1, 11)],

    "Supplier Name": [
        "PiadaMaster Inc.",
        "Verde Farms",
        "Dolce Italia",
        "Formaggi & Co.",
        "Salumi Rossi",
        "Mediterraneo Ltd.",
        "Truffle Treasures",
        "Balsamico Tradizionale",
        "Pane Fresco",
        "Olio di Sole"
    ],

    "Contact Email": [
        "contact@piadamaster.com",
        "info@verdefarms.com",
        "orders@dolceitalia.it",
        "sales@formaggico.com",
        "hello@salumirossi.it",
        "support@mediterraneo.com",
        "info@truffletreasures.com",
        "shop@balsamicotradizionale.it",
        "contact@panefresco.com",
        "service@oliodisole.it"
    ],

    "Country": [
        "Italy",
        "Italy",
        "Italy",
        "Italy",
        "Italy",
        "Greece",
        "Italy",
        "Italy",
        "Italy",
        "Spain"
    ]
}

# ----------------------------
# 3. Create DataFrames
# ----------------------------

products_df = pd.DataFrame(data)
suppliers_df = pd.DataFrame(suppliers)

# ----------------------------
# 4. Assign a random Supplier ID
#    to each product
# ----------------------------

supplier_ids = suppliers_df["Supplier ID"].tolist()

products_df["Supplier ID"] = [
    random.choice(supplier_ids)
    for _ in range(len(products_df))
]

# ----------------------------
# 5. Save to SQLite
# ----------------------------

conn = sqlite3.connect("piadineria.db")

products_df.to_sql(
    "products",
    conn,
    if_exists="replace",
    index=False
)

suppliers_df.to_sql(
    "suppliers",
    conn,
    if_exists="replace",
    index=False
)

conn.close()

print("Database created successfully!")
print(f"Products: {len(products_df)}")
print(f"Suppliers: {len(suppliers_df)}")

