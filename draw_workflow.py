from llama_index.utils.workflow import draw_all_possible_flows
from agent import RAGWorkflow

draw_all_possible_flows(RAGWorkflow, filename="workflow.html")
print("Saved workflow.html")