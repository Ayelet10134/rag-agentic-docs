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
import json
from datetime import datetime, timedelta
from typing import List, Literal, Optional
from pydantic import BaseModel, Field
from llama_index.core.selectors import LLMSingleSelector
from llama_index.core.tools import ToolMetadata
from llama_index.core.program import LLMTextCompletionProgram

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


# ========== Structured data (Stage C) ==========
with open("items.json", encoding="utf-8") as f:
    ITEMS = json.load(f)["items"]


class StructuredQuery(BaseModel):
    item_types: List[Literal["decisions", "rules", "warnings"]] = Field(
        description="Which item types are relevant to the question")
    keyword: Optional[str] = Field(default=None,
        description="ONE short topic word to filter by, e.g. 'rtl', 'color', 'database'. null if the user wants all items")
    tool: Optional[Literal["kiro", "claude_code", "copilot"]] = Field(default=None,
        description="Only if the user explicitly names a tool")
    since_days: Optional[int] = Field(default=None,
        description="Only for time-based questions, e.g. 'last week' = 7, 'last month' = 30")


QUERY_PROMPT = PromptTemplate(
    "Convert the user's question into a structured query over a JSON store of project items "
    "(decisions, rules, warnings extracted from documentation files).\n"
    "Question: {question}"
)
query_program = LLMTextCompletionProgram.from_defaults(
    output_cls=StructuredQuery, prompt=QUERY_PROMPT, llm=llm)


def run_structured_query(q: StructuredQuery):
    since = None
    if q.since_days:
        since = (datetime.now() - timedelta(days=q.since_days)).date().isoformat()

    results = []
    for kind in q.item_types:
        for item in ITEMS.get(kind, []):
            src = item["source"]
            if q.tool and src["tool"] != q.tool:
                continue
            if since and (src.get("observed_at") or "") < since:
                continue
            if q.keyword and q.keyword.lower() not in json.dumps(item, ensure_ascii=False).lower():
                continue
            results.append({"type": kind, **item})

    # newest first
    results.sort(key=lambda x: x["source"].get("observed_at") or "", reverse=True)
    return results


ANSWER_PROMPT = PromptTemplate(
    "Answer the user's question using only these items from the project's structured knowledge store.\n"
    "Items are sorted from newest to oldest (see source.observed_at).\n"
    "If items contradict each other, say so explicitly and treat the newest one as the current guideline.\n"
    "Mention the source tool and file for each point.\n\n"
    "Items (JSON):\n{items}\n\nQuestion: {question}\nAnswer:"
)

class RouteDecision(BaseModel):
    route: Literal["semantic", "structured"]
    reason: str = Field(description="One short sentence explaining the choice")


ROUTE_PROMPT = PromptTemplate(
    "You route user questions about project documentation to one of two search methods.\n"
    "Choose 'structured' if the question asks for a complete LIST of items (all decisions / rules / warnings), "
    "asks for the LATEST or CURRENT guideline, or is TIME-based (last week, last month, recently).\n"
    "Choose 'semantic' for open questions about how something works or about one specific topic.\n"
    "Question: {question}"
)
router_program = LLMTextCompletionProgram.from_defaults(
    output_cls=RouteDecision, prompt=ROUTE_PROMPT, llm=llm)


# ========== Events ==========
class QueryEvent(Event):
    query: str

class SemanticEvent(Event):
    query: str

class StructuredEvent(Event):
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
    async def route(self, ev: QueryEvent) -> SemanticEvent | StructuredEvent:
        decision = await router_program.acall(question=ev.query)
        print(f"[route] {decision.route} | reason: {decision.reason}")
        if decision.route == "structured":
            return StructuredEvent(query=ev.query)
        return SemanticEvent(query=ev.query)

    
    # ----- structured branch -----
    @step
    async def structured(self, ev: StructuredEvent) -> StopEvent:
        q = await query_program.acall(question=ev.query)
        print(f"[structured] {q}")
        results = run_structured_query(q)
        print(f"[structured] {len(results)} items matched")
        if not results:
            return StopEvent(result="No matching items found in the structured store.\n\n(route: structured)")
        answer = await llm.apredict(
            ANSWER_PROMPT,
            items=json.dumps(results[:30], ensure_ascii=False, indent=1),
            question=ev.query,
        )
        return StopEvent(result=answer + "\n\n(route: structured)")

    # ----- semantic branch -----
    @step
    async def retrieve(self, ev: SemanticEvent) -> RetrievedEvent | StopEvent:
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

        best_score = max(n.score for n in ev.nodes)
        if best_score < 0.3:
            answer += "\n\n⚠️ Low confidence: the sources only partially match your question."

        sources = sorted({f"{n.metadata.get('file_name')} ({n.metadata.get('tool')})" for n in ev.nodes})
        answer += "\n\nSources: " + ", ".join(sources) + "\n(route: semantic)"
        return StopEvent(result=answer)


workflow = RAGWorkflow(timeout=120, verbose=True)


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