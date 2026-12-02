import os
from dotenv import load_dotenv
from pinecone import Pinecone, ServerlessSpec

load_dotenv()  # loads the keys from .env

pc = Pinecone(api_key=os.environ["PINECONE_API_KEY"])

INDEX_NAME = "first"

if not pc.has_index(INDEX_NAME):
    pc.create_index(
        name=INDEX_NAME,
        dimension=1024,       # vector size produced by Cohere embed-english-v3.0
        metric="cosine",      # how similarity between vectors is measured
        spec=ServerlessSpec(cloud="aws", region="us-east-1"),
    )
    print("Index created!")
else:
    print("Index already exists")

print(pc.describe_index(INDEX_NAME))