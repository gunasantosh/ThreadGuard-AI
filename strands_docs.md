# AWS Strands Agents Reference Guide

This document provides a technical overview of the `strands-agents` framework as utilized in our AI Operations Agent project. It highlights exactly how the agents are initialized, given tools, structured, and executed in graph pipelines.

## 1. Single Agent Initialization

An agent in Strands is a wrapper around an LLM execution layer with specific capabilities. You initialize an `Agent` by providing a name, a system prompt, and optionally, a list of tools.

```python
from strands import Agent

classification_agent = Agent(
    name="classification",
    system_prompt=(
        "You are a Classification Agent. Assign severity based on these rules..."
    )
)
```

## 2. Using Tools

Agents can be granted specific functional capabilities through Python functions decorated with `@tool`. 

```python
from strands import tool

@tool
def restart_demo_module(module: str) -> str:
    """Restarts a module in the demo application to clear its failure state.
    Args:
        module: The name of the module to restart
    """
    # ... logic here ...
    return f"Restart successful"

action_agent = Agent(
    tools=[restart_demo_module],
    system_prompt="Use the restart_demo_module tool to trigger a restart."
)
```
*Note: Ensure type hints and docstrings are highly descriptive, as the LLM uses them to understand how and when to invoke the tool.*

## 3. Structured Output Management

By default, an Agent returns an unstructured response. However, you can enforce output using Pydantic models via `structured_output_model`. 

```python
from pydantic import BaseModel, Field

class IncidentData(BaseModel):
    module: str = Field(description="The name of the module")
    issue_type: str = Field(description="Summary of the issue")

# Executing the agent and enforcing a JSON structure:
response = detection_agent("Error: module-a stuck", structured_output_model=IncidentData)
print(response.structured_output.model_dump_json())
```

## 4. Graph Builder (Multi-Agent Workflows)

For sequential or conditional multi-agent workflows, Strands provides a `GraphBuilder`. It creates directed graphs where the output of one agent becomes the explicit context for the next.

```python
from strands.multiagent import GraphBuilder

builder = GraphBuilder()
builder.add_node(detection_agent, "detection")
builder.add_node(classification_agent, "classification")

builder.add_edge("detection", "classification")
builder.set_entry_point("detection")

agent_graph = builder.build()

final_result = agent_graph("Here is the initial prompt")
```

## 5. Result Extraction & Internal Types

When a Graph or an individual Agent finishes executing, it returns a highly structured response object. The core response types include:
- `MultiAgentResult`: The object returned by the Graph.
- `NodeResult`: The specific execution result of a node inside the Graph.
- `AgentResult`: The raw object output of an individual Agent.
- `Message` and `ContentBlock`: The nested hierarchical structure storing the AI's content response.

Extracting the final text from a node often looks like this:

```python
def extract_text(node_res):
    # Retrieve the raw output object
    obj = node_res.result
    
    # Drill down through the results tree
    if hasattr(obj, "results"):
        obj = list(obj.results.values())[0].result
        
    msg = obj.message
    
    # In some serializations, msg is an object encompassing a list of content blocks
    if hasattr(msg, "content"):
        return msg.content[0].text
        
    # In other graph state serializations, msg is transformed into a raw dictionary
    if isinstance(msg, dict):
         return msg["content"][0]["text"]
```

## 6. Extending Nodes Dynamically

When you want to seamlessly inject logic (e.g., parsing structured outputs or adding guardrails) within an active Graph execution, you can inherit from `MultiAgentBase` and define a custom `invoke_async` method:

```python
from strands.multiagent.base import MultiAgentBase, NodeResult, Status, MultiAgentResult

class CustomNode(MultiAgentBase):
    def __init__(self, agent: Agent, output_model, name: str):
        super().__init__()
        self.agent = agent
        self.output_model = output_model
        self.name = name

    async def invoke_async(self, task, invocation_state, **kwargs):
        # Insert custom execution logic, run the agent, format state manually, etc.
        res = self.agent(str(task), structured_output_model=self.output_model)
        
        return MultiAgentResult(
            status=Status.COMPLETED,
            results={self.name: NodeResult(result=res, execution_time=0)},
        )
```
