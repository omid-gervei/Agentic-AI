import os
import faiss

from dotenv import load_dotenv
from langchain_openai import AzureOpenAIEmbeddings
from langchain_community.docstore.in_memory import InMemoryDocstore
from langchain_community.vectorstores import FAISS
from langchain_community.document_loaders import PyPDFDirectoryLoader
from langchain_text_splitters import CharacterTextSplitter

load_dotenv()

# Embedding model
embeddings = AzureOpenAIEmbeddings(
    azure_deployment=os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME"),
    azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
    api_key=os.getenv("AZURE_OPENAI_API_KEY"),
    openai_api_version=os.getenv("AZURE_OPENAI_API_VERSION"),
)

# Initialize FAISS (book's approach)
index = faiss.IndexFlatL2(
    len(embeddings.embed_query("hello world"))
)

vector_store = FAISS(
    embedding_function=embeddings,
    index=index,
    docstore=InMemoryDocstore(),
    index_to_docstore_id={},
)

# Load PDF documents
loader = PyPDFDirectoryLoader("documents")
documents = loader.load()

# Split documents
text_splitter = CharacterTextSplitter(
    chunk_size=1000,
    chunk_overlap=0
)

docs = text_splitter.split_documents(documents)

# Add documents to FAISS
vector_store.add_documents(documents=docs)

print("PDF pages:", len(documents))
print("Text chunks:", len(docs))
print("Vectors stored:", vector_store.index.ntotal)

from langchain_core.tools.retriever import create_retriever_tool

# Convert vector store into retriever
retriever = vector_store.as_retriever()

# Create RAG tool
rag_tool = create_retriever_tool(
    retriever,
    "document_search",
    """
    Search and return information about restaurant's health
    certificate and owner's history.
    """
)

# Test the tool
print("Tool name:", rag_tool.name)

result = rag_tool.invoke({
    "query": "What information is available about the restaurant's health certificate?"
})

print("Retrieved information:")
print(result)