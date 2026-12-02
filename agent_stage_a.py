import os

import gradio as gr
from dotenv import load_dotenv
from llama_index.core import PromptTemplate
from llama_index.core import VectorStoreIndex
from llama_index.core.response_synthesizers import get_response_synthesizer
from llama_index.core.response_synthesizers import ResponseMode
from llama_index.embeddings.cohere import CohereEmbedding
from llama_index.llms.cohere import Cohere  # CHANGED: Cohere instead of OpenAI
from llama_index.vector_stores.pinecone import PineconeVectorStore
from pinecone import Pinecone
from llama_index.core.postprocessor import SimilarityPostprocessor
from llama_index.core.schema import MetadataMode

load_dotenv()
# CHANGED: removed netfree lines

PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
COHERE_API_KEY = os.getenv("COHERE_API_KEY")

if not PINECONE_API_KEY:
    raise ValueError("PINECONE_API_KEY is missing from the environment")
if not COHERE_API_KEY:
    raise ValueError("COHERE_API_KEY is missing from the environment")


TEXT_QA_TEMPLATE = PromptTemplate(
    """You are a helpful assistant.
    Answer the user's question using only the context below.
    If the context does not contain the answer, say that you do not know.

    Context:
    {context_str}

    Question:
    {query_str}

    Answer:"""
)


def load_index():
    pc = Pinecone(api_key=PINECONE_API_KEY)
    pinecone_index = pc.Index("first")

    vector_store = PineconeVectorStore(
        pinecone_index=pinecone_index,
        namespace="md-docs",  # CHANGED: same namespace as prepare.py
    )

    embed_model = CohereEmbedding(
        api_key=COHERE_API_KEY,
        model_name="embed-english-v3.0",
        input_type="search_query",
    )

    return VectorStoreIndex.from_vector_store(
        vector_store=vector_store,
        embed_model=embed_model,
    )


index = load_index()
retriever = index.as_retriever()
postprocessor = SimilarityPostprocessor(similarity_cutoff=0.2)

# CHANGED: Cohere LLM (swap back to OpenAI later if you get a key)
llm = Cohere(
    api_key=COHERE_API_KEY,
    model="command-a-03-2025",
    temperature=0.1,
)

response_synthesizer = get_response_synthesizer(
    llm=llm,
    text_qa_template=TEXT_QA_TEMPLATE,
    response_mode=ResponseMode.COMPACT,
)


def chat(message, history):
    nodes = retriever.retrieve(message)

    # DEBUG: see what was retrieved
    print(f"\n=== Question: {message} ===")
    for n in nodes:
        print(f"score={n.score:.3f} | file={n.metadata.get('file_name')} | {n.text[:80]!r}")

    # Postprocessing: drop weak matches
    nodes = postprocessor.postprocess_nodes(nodes)
    print(f"After filtering: {len(nodes)} nodes left")

    if not nodes:
        return "No relevant context found."

        # DEBUG: see the exact prompt sent to the LLM
    context = "\n\n".join(n.get_content(metadata_mode=MetadataMode.LLM) for n in nodes)
    print("\n========== PROMPT ==========")
    print(TEXT_QA_TEMPLATE.format(context_str=context, query_str=message))
    print("============================\n")

    response = response_synthesizer.synthesize(message, nodes=nodes)
    return str(response)

demo = gr.ChatInterface(
    fn=chat,
    title="RAG Chat",
    description="Ask a question about the indexed documents.",
)

if __name__ == "__main__":
    demo.launch()