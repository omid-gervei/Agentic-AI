
import os
from dotenv import load_dotenv
from langchain_openai import AzureChatOpenAI
from langchain_community.utilities.sql_database import SQLDatabase
from langchain_community.agent_toolkits.sql.toolkit import SQLDatabaseToolkit

# 1. Load environment variables
load_dotenv()

# 2. Initialize the language model
model = AzureChatOpenAI(
    azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
    api_key=os.getenv("AZURE_OPENAI_API_KEY"),
    api_version=os.getenv("AZURE_OPENAI_API_VERSION"),
    azure_deployment=os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_NAME")
)

# Alternative: Standard OpenAI API
# from langchain_openai import ChatOpenAI
# model = ChatOpenAI(model="gpt-4.1-mini")

# 3. Connect to the SQLite database (book example)
db = SQLDatabase.from_uri("sqlite:///piadineria.db")

# Alternative: Connect to an existing Microsoft SQL Server
# using Windows Authentication (requires SQLAlchemy, pyodbc,
# ODBC Driver 18, and appropriate Windows account permissions).
#
# from sqlalchemy import create_engine
# from sqlalchemy.engine import URL
#
# connection_string = (
#     "DRIVER={ODBC Driver 18 for SQL Server};"
#     "SERVER=SQLSERVER01;"
#     "DATABASE=CompanyDB;"
#     "Trusted_Connection=yes;"
#     "Encrypt=yes;"
#     "TrustServerCertificate=no;"
# )
#
# db_url = URL.create(
#     "mssql+pyodbc",
#     query={"odbc_connect": connection_string}
# )
#
# engine = create_engine(db_url)
# db = SQLDatabase(engine)

# 4. Initialize the SQL toolkit
sql_toolkit = SQLDatabaseToolkit(db=db, llm=model)

# 5. Retrieve SQL tools
tools = sql_toolkit.get_tools()

# 6. Inspect the database and available tools
print("Tables:", db.get_usable_table_names())

print("\nSQL Tools:")
for tool in tools:
    print(f"- {tool.name}: {tool.description.splitlines()[0]}")

# 7. Run a sample SQL query (SQLite example)
print("\nExample data:")
print(
    db.run(
        'SELECT "Product Name", "Price" '
        'FROM products LIMIT 3'
    )
)
