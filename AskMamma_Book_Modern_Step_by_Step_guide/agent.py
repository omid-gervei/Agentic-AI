"""AskMamma (Chapter 6) adapted to modern LangChain; no invented restaurant data."""
import os
from pathlib import Path
import requests
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.tools import tool
from langchain_openai import AzureChatOpenAI, AzureOpenAIEmbeddings
from langchain_community.utilities.sql_database import SQLDatabase
from langchain_community.agent_toolkits.sql.toolkit import SQLDatabaseToolkit

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / '.env')


def build_model():
    required = ('AZURE_OPENAI_ENDPOINT', 'AZURE_OPENAI_API_KEY',
                'AZURE_OPENAI_CHAT_DEPLOYMENT_NAME', 'AZURE_OPENAI_API_VERSION')
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError('Missing .env settings: ' + ', '.join(missing))
    # This matches the AzureChatOpenAI approach in the author's notebook.
    return AzureChatOpenAI(
        azure_endpoint=os.environ['AZURE_OPENAI_ENDPOINT'],
        api_key=os.environ['AZURE_OPENAI_API_KEY'],
        azure_deployment=os.environ['AZURE_OPENAI_CHAT_DEPLOYMENT_NAME'],
        api_version=os.environ['AZURE_OPENAI_API_VERSION'],
    )


@tool
def add_to_cart(item_name: str, item_price: float) -> str:
    """Add an item to the cart."""
    # Same local JSON Server endpoint, inputs, and behavior as the author's code.
    url = 'http://localhost:3000/cart'
    cart_item = {'name': item_name, 'price': item_price}
    try:
        response = requests.post(url, json=cart_item, timeout=10)
    except requests.RequestException as exc:
        return f'Failed to add item to cart: {exc}. Is JSON Server running on port 3000?'
    if response.status_code == 201:
        return f"Item '{item_name}' added to cart successfully."
    return f'Failed to add item to cart: {response.status_code} {response.text}'


def build_rag_tool():
    # Same PDF -> CharacterTextSplitter -> FAISS -> retriever pattern as book.
    # Import compiled extensions only when RAG is configured, making SQL tests independent.
    from langchain_community.document_loaders import PyPDFDirectoryLoader
    from langchain_text_splitters import CharacterTextSplitter
    from langchain_community.vectorstores import FAISS
    from langchain_community.docstore.in_memory import InMemoryDocstore
    import faiss

    folder = ROOT / 'documents'
    if not folder.exists() or not any(folder.glob('*.pdf')):
        raise FileNotFoundError(
            'RAG needs original restaurant PDFs in ./documents. '
            'Copy the PDFs from the book project; do not replace with invented PDFs.'
        )
    embedding_deployment = os.getenv('AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME', 'text-embedding-3-large')
    embeddings = AzureOpenAIEmbeddings(
        api_key=os.environ['AZURE_OPENAI_API_KEY'],
        azure_endpoint=os.environ['AZURE_OPENAI_ENDPOINT'],
        api_version=os.environ['AZURE_OPENAI_API_VERSION'],
        azure_deployment=embedding_deployment,
    )
    index = faiss.IndexFlatL2(len(embeddings.embed_query('hello world')))
    vector_store = FAISS(
        embedding_function=embeddings,
        index=index,
        docstore=InMemoryDocstore(),
        index_to_docstore_id={},
    )
    documents = PyPDFDirectoryLoader(str(folder)).load()
    docs = CharacterTextSplitter(chunk_size=1000, chunk_overlap=0).split_documents(documents)
    if not docs:
        raise RuntimeError('No extractable text in PDF documents.')
    vector_store.add_documents(documents=docs)
    retriever = vector_store.as_retriever()

    # The old create_retriever_tool function moved; using @tool retains the
    # same name and behavior while avoiding langchain-classic.
    @tool('document_search')
    def document_search(query: str) -> str:
        """Search and return information about restaurant health certificate and owner's history."""
        relevant = retriever.invoke(query)
        return '\n\n'.join(doc.page_content for doc in relevant)
    return document_search


# These lines retain the author's prompt wording; a MessagesPlaceholder is not
# used because modern create_agent accepts the system prompt as a plain string.
SYSTEM_PROMPT = """You are an AI assistant for a Piadineria Restaurant.
You help customers explore the menu and choose the best piadine or Italian specialties through friendly, interactive questions.
When the user asks for product details (ingredients, allergens, vegetarian options, price, etc.), you can query the product database.

Once the user is ready to order, ask if they'd like to add the selected item to their cart.
If they confirm, add the item to the cart using your tools.

When using a tool, respond only with the final result. For example:
Human: Add Classic Piadina to the cart with price 5.50
AI: Item 'Classic Piadina' added to cart successfully.
"""


def main():
    db_path = ROOT / 'piadineria.db'
    if not db_path.is_file():
        raise FileNotFoundError('Missing piadineria.db. Run python setup_database.py first.')
    model = build_model()
    # Read-only SQL connection to mitigate unintended modifications by model-generated SQL.
    import sqlite3
    from sqlalchemy import create_engine
    def open_readonly():
        return sqlite3.connect(f'file:{db_path.as_posix()}?mode=ro', uri=True)
    db = SQLDatabase(create_engine('sqlite://', creator=open_readonly))
    sql_toolkit = SQLDatabaseToolkit(db=db, llm=model)
    tools = [add_to_cart, *sql_toolkit.get_tools()]
    if os.getenv('ENABLE_RAG', '0') == '1':
        tools.insert(0, build_rag_tool())
        print('RAG enabled: restaurant PDFs indexed.')
    else:
        print('RAG disabled. To use original PDF tool, set ENABLE_RAG=1 in .env.')

    if os.getenv('LANGSMITH_API_KEY'):
        os.environ.setdefault('LANGSMITH_TRACING', 'true')
        os.environ.setdefault('LANGSMITH_PROJECT', 'askmamma')

    agent = create_agent(model=model, tools=tools, system_prompt=SYSTEM_PROMPT)
    messages = []  # Same in-memory conversation scope as notebook.
    print('AskMamma ready (type exit to quit).')
    while True:
        question = input('\nYou: ').strip()
        if question.lower() in {'exit', 'quit'}:
            break
        if not question:
            continue
        old_length = len(messages)
        messages.append({'role': 'user', 'content': question})
        result = agent.invoke({'messages': messages})
        messages = result['messages']
        for msg in messages[old_length:]:
            for call in getattr(msg, 'tool_calls', []) or []:
                print(f"[Agent -> Tool] {call['name']}({call['args']})")
            if getattr(msg, 'type', '') == 'tool':
                print(f'[Tool -> Agent] {msg.content}')
        print('\nAskMamma:', messages[-1].content)


if __name__ == '__main__':
    main()
