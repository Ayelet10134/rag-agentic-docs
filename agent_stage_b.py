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
from llama_index.core.workflow import Workflow, step, Event, StartEvent, StopEvent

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


# ========== Events ==========
class QueryEvent(Event):
    query: str

class RetrievedEvent(Event):
    query: str
    nodes: list

class FilteredEvent(Event):
    query: str
    nodes: list


# ========== Workflow ==========
class RAGWorkflow(Workflow):

    @step
    async def validate(self, ev: StartEvent) -> QueryEvent | StopEvent:
        query = (ev.query or "").strip()
        if not query:
            return StopEvent(result="Please type a question.")
        return QueryEvent(query=query)

    @step
    async def retrieve(self, ev: QueryEvent) -> RetrievedEvent | StopEvent:
        nodes = await retriever.aretrieve(ev.query)
        if not nodes:
            return StopEvent(result="No results found.")
        return RetrievedEvent(query=ev.query, nodes=nodes)

    @step
    async def filter(self, ev: RetrievedEvent) -> FilteredEvent | StopEvent:
        nodes = postprocessor.postprocess_nodes(ev.nodes)
        print(f"[filter] {len(ev.nodes)} -> {len(nodes)} nodes")
        if not nodes:
            return StopEvent(result="No relevant context found.")
        return FilteredEvent(query=ev.query, nodes=nodes)

    @step
    async def synthesize(self, ev: FilteredEvent) -> StopEvent:
        response = await response_synthesizer.asynthesize(ev.query, nodes=ev.nodes)
        answer = str(response)

        # low-confidence warning
        best_score = max(n.score for n in ev.nodes)
        if best_score < 0.3:
            answer += "\n\n⚠️ Low confidence: the sources only partially match your question."

        sources = sorted({f"{n.metadata.get('file_name')} ({n.metadata.get('tool')})" for n in ev.nodes})
        answer += "\n\nSources: " + ", ".join(sources)
        return StopEvent(result=answer)


workflow = RAGWorkflow(timeout=60, verbose=True)


async def chat(message, history):
    result = await workflow.run(query=message)
    return str(result)

demo = gr.ChatInterface(
    fn=chat,
    title="RAG Chat",
    description="Ask a question about the indexed documents.",
)

if __name__ == "__main__":
    demo.launch()