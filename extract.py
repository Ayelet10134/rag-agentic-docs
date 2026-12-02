import os
import json
from datetime import datetime
from typing import List, Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from llama_index.core import SimpleDirectoryReader, PromptTemplate
from llama_index.llms.cohere import Cohere
from llama_index.core.program import LLMTextCompletionProgram

load_dotenv()

# Same sources as prepare.py
TODO_APP = "todo-app-docs"
SOURCES = [
    {"tool": "kiro", "input_dir": "kiro-steering"},
    {"tool": "claude_code", "input_files": [TODO_APP + r"\CLAUDE.md"]},
    {"tool": "copilot", "input_files": [TODO_APP + r"\.github\copilot-instructions.md"]},
]

# ========== Schema ==========
class Decision(BaseModel):
    title: str = Field(description="Short name of the decision, e.g. 'Database choice'")
    summary: str = Field(description="One sentence: what was decided")
    tags: List[str] = Field(default_factory=list, description="Topics, e.g. ['db', 'ui']")

class Rule(BaseModel):
    rule: str = Field(description="The rule or guideline, as one sentence")
    scope: str = Field(description="Area it applies to, e.g. 'ui', 'db', 'api', 'testing'")

class WarningItem(BaseModel):
    message: str = Field(description="What must not be done or must be done carefully")
    area: str = Field(description="Component or area, e.g. 'auth', 'ui'")
    severity: Literal["low", "medium", "high"]

class Extraction(BaseModel):
    decisions: List[Decision] = Field(default_factory=list)
    rules: List[Rule] = Field(default_factory=list)
    warnings: List[WarningItem] = Field(default_factory=list)


PROMPT = PromptTemplate(
    "Extract structured knowledge from this project documentation file.\n"
    "Only extract items that are explicitly stated in the text. Do not invent anything.\n"
    "- decisions: technical or design choices that were made\n"
    "- rules: guidelines or conventions that must be followed\n"
    "- warnings: things that are risky, sensitive, or must not be changed\n\n"
    "If there are no items of some type, return an empty list for it.\n\n"
    "File: {file_name}\n"
    "-----\n{text}\n-----"
)

llm = Cohere(api_key=os.getenv("COHERE_API_KEY"), model="command-a-03-2025", temperature=0)

# ========== Extraction ==========
items = {"decisions": [], "rules": [], "warnings": []}
prefixes = {"decisions": "dec", "rules": "rule", "warnings": "warn"}

for source in SOURCES:
    reader = SimpleDirectoryReader(
        input_dir=source.get("input_dir"),
        input_files=source.get("input_files"),
    )
    for doc in reader.load_data():
        file_name = doc.metadata["file_name"]
        print(f"Extracting from {source['tool']} | {file_name} ...")

        program = LLMTextCompletionProgram.from_defaults(
            output_cls=Extraction, prompt=PROMPT, llm=llm
        )
        try:
            result = program(file_name=file_name, text=doc.text)
        except Exception as e:
            print(f"   ⚠️ failed on {file_name}: {e}")
            continue
        src = {
            "tool": source["tool"],
            "file": file_name,
            "observed_at": doc.metadata.get("last_modified_date"),
        }
        for kind in items:
            for obj in getattr(result, kind):
                item_id = f"{prefixes[kind]}-{len(items[kind]) + 1:03d}"
                items[kind].append({"id": item_id, **obj.model_dump(), "source": src})

output = {
    "schema_version": "1.0",
    "generated_at": datetime.now().isoformat(timespec="seconds"),
    "items": items,
}
with open("items.json", "w", encoding="utf-8") as f:
    json.dump(output, f, indent=2, ensure_ascii=False)

print("\nSaved items.json:")
for kind, lst in items.items():
    print(f"  {kind}: {len(lst)}")