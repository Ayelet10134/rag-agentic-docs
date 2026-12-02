import os
from dotenv import load_dotenv
load_dotenv()

# ========== Loading ==========
from llama_index.core import SimpleDirectoryReader

TODO_APP = "todo-app-docs"

SOURCES = [
    {"tool": "kiro", "input_dir": "kiro-steering"},
    {"tool": "claude_code", "input_files": [TODO_APP + r"\CLAUDE.md"]},
    {"tool": "copilot", "input_files": [TODO_APP + r"\.github\copilot-instructions.md"]},
]

documents = []
for source in SOURCES:
    reader = SimpleDirectoryReader(
        input_dir=source.get("input_dir"),
        input_files=source.get("input_files"),
    )
    docs = reader.load_data()

    for doc in docs:
        doc.metadata["tool"] = source["tool"]
        # hide noisy fields from the LLM and from the embedding
        doc.excluded_llm_metadata_keys = ["file_path", "file_type", "file_size", "creation_date"]
        doc.excluded_embed_metadata_keys = ["file_path", "file_type", "file_size", "creation_date", "last_modified_date"]

    documents.extend(docs)

print("Number of documents:", len(documents))
for d in documents:
    print(d.metadata["tool"], "|", d.metadata["file_name"])

# ========== Chunking ==========
from llama_index.core.node_parser import SentenceSplitter

node_parser = SentenceSplitter(chunk_size=500, chunk_overlap=20)
nodes = node_parser.get_nodes_from_documents(documents=documents, show_progress=True)
print("Number of nodes:", len(nodes))

# ========== Embedding ==========
from llama_index.embeddings.cohere import CohereEmbedding

embed_model = CohereEmbedding(
    api_key=os.getenv("COHERE_API_KEY"),
    model_name="embed-english-v3.0",
    input_type="search_document",
)

# ========== Indexing and Saving ==========
from pinecone import Pinecone
from llama_index.vector_stores.pinecone import PineconeVectorStore
from llama_index.core import VectorStoreIndex, StorageContext

pc = Pinecone(api_key=os.environ["PINECONE_API_KEY"])
pinecone_index = pc.Index("first")

# delete old vectors so we don't get duplicates
try:
    pinecone_index.delete(delete_all=True, namespace="md-docs")
    print("Old vectors deleted")
except Exception as e:
    print("Nothing to delete:", e)

vector_store = PineconeVectorStore(pinecone_index=pinecone_index, namespace="md-docs")
storage_context = StorageContext.from_defaults(vector_store=vector_store)

index = VectorStoreIndex(
    nodes,
    storage_context=storage_context,
    embed_model=embed_model,
    show_progress=True,
)

print("Done!")
print(pinecone_index.describe_index_stats())