import uuid
import httpx
from pydantic import BaseModel, Field
from strands import Agent, tool
from strands.multiagent import GraphBuilder
from .database import SessionLocal, Incident
from datetime import datetime

# Pydantic schemas for Structured Output
class IncidentData(BaseModel):
    module: str = Field(description="The name of the module (e.g. module-a)")
    issue_type: str = Field(description="Summary of the issue (e.g. stuck, slow, error)")
    message: str = Field(description="The complete log message")
    timestamp: str = Field(description="The timestamp from the log line")

class ClassificationData(BaseModel):
    severity: str = Field(description="Severity: Low, Medium, or High")
    explanation: str = Field(description="Explanation of why this severity was assigned")

class RoutingData(BaseModel):
    assigned_level: str = Field(description="Routing assignment: L1, L2, or L3")

# Define Agents
detection_agent = Agent(
    name="detection",
    system_prompt=(
        "You are a Detection Agent analyzing log lines. "
        "Extract the module, identify the issue_type (e.g., warning, slow, stuck, error), "
        "extract the raw message, and the timestamp from the log string."
    )
)

classification_agent = Agent(
    name="classification",
    system_prompt=(
        "You are a Classification Agent. Assign severity based on these strict rules applied to the incident details: "
        "- warning -> Low "
        "- slow -> Medium "
        "- stuck or error -> High "
        "Return the severity exactly as Low, Medium, or High, and an explanation."
    )
)

routing_agent = Agent(
    name="routing",
    system_prompt=(
        "You are a Routing Agent. All new incidents must originate at L1 for initial triage, "
        "regardless of the incident's severity. "
        "Return exactly L1."
    )
)

@tool
def restart_demo_module(module: str) -> str:
    """Restarts a module in the demo application to clear its failure state.
    
    Args:
        module: The name of the module to restart (e.g., 'module-a')
    """
    try:
        response = httpx.post(f"http://127.0.0.1:8001/restart?module={module}")
        response.raise_for_status()
        return f"Restart successful: {response.text}"
    except Exception as e:
        return f"Restart failed: {str(e)}"

action_agent = Agent(
    tools=[restart_demo_module],
    system_prompt=(
        "You are an Action Agent. When given an incident requiring restart, "
        "use the restart_demo_module tool to trigger a restart. "
        "Then provide a summary of the action taken."
    )
)

# Custom Node classes to support Structured Pydantic Output inside the Graph
from strands.multiagent.base import MultiAgentBase, NodeResult, Status, MultiAgentResult
from strands.agent.agent_result import AgentResult
from strands.types.content import ContentBlock, Message

class StructuredAgentNode(MultiAgentBase):
    def __init__(self, agent: Agent, output_model, name: str):
        super().__init__()
        self.agent = agent
        self.output_model = output_model
        self.name = name

    async def invoke_async(self, task, invocation_state, **kwargs):
        # We invoke the agent with the explicit structured output model
        res: AgentResult = self.agent(str(task), structured_output_model=self.output_model)
        
        # Serialize the Pydantic structured output directly into the graph state
        output_txt = res.structured_output.model_dump_json()
        
        # Override the message text with the structured JSON output so downstream agents parse it correctly
        try:
            res.message.content[0].text = output_txt
        except Exception:
            res.message = Message(role="assistant", content=[ContentBlock(text=output_txt)])
            
        return MultiAgentResult(
            status=Status.COMPLETED,
            results={self.name: NodeResult(result=res, execution_time=0)},
        )

# Re-build graph with Structured outputs configured
builder = GraphBuilder()
builder.add_node(StructuredAgentNode(detection_agent, IncidentData, "detection"), "detection")
builder.add_node(StructuredAgentNode(classification_agent, ClassificationData, "classification"), "classification")
builder.add_node(StructuredAgentNode(routing_agent, RoutingData, "routing"), "routing")

builder.add_edge("detection", "classification")
builder.add_edge("classification", "routing")
builder.set_entry_point("detection")

agent_graph = builder.build()


def safe_parse_json(text_output, model_class):
    return model_class.model_validate_json(text_output)


def extract_text(node_res):
    obj = node_res.result
    if hasattr(obj, "results"):
        obj = list(obj.results.values())[0].result
        
    msg = obj.message
    
    if hasattr(msg, "content"):
        content = msg.content
        if isinstance(content, list) and len(content) > 0:
            item = content[0]
            if hasattr(item, "text"):
                return item.text
            elif isinstance(item, dict) and "text" in item:
                return item["text"]
    
    if isinstance(msg, dict):
        if "content" in msg and isinstance(msg["content"], list) and len(msg["content"]) > 0:
            item = msg["content"][0]
            if isinstance(item, dict) and "text" in item:
                return item["text"]
            elif hasattr(item, "text"):
                return item.text
                
    return str(msg)

def run_agent_pipeline(log_line: str) -> Incident:
    """Runs the full Graph pipeline on a log line and saves it to the DB."""
    # 1. Pipeline Execution
    final_result = agent_graph(log_line)
    
    if final_result.status.name != "COMPLETED":
        print(f"Graph failed: {final_result.status}")
        return None
        
    try:
        det_text = extract_text(final_result.results["detection"])
        inc_data = safe_parse_json(det_text, IncidentData)
        
        classif_text = extract_text(final_result.results["classification"])
        class_data = safe_parse_json(classif_text, ClassificationData)
        
        rout_text = extract_text(final_result.results["routing"])
        rout_data = safe_parse_json(rout_text, RoutingData)
        
        # 4. Create Incident DB Record
        db_incident = Incident(
            incident_id=str(uuid.uuid4()),
            module=inc_data.module,
            issue_type=inc_data.issue_type,
            log_message=inc_data.message, # NEW
            detected_time=datetime.utcnow(),
            severity=class_data.severity,
            assigned_level=rout_data.assigned_level,
            status="pending",
            action_taken=False
        )
        
        db = SessionLocal()
        try:
            # Check deduplication: Same module + same issue within 10 seconds -> Ignore
            last_incident = db.query(Incident).filter(
                Incident.module == db_incident.module,
                Incident.status == "pending"
            ).order_by(Incident.detected_time.desc()).first()
            
            if last_incident:
                time_diff = (db_incident.detected_time - last_incident.detected_time).total_seconds()
                if time_diff < 10:
                    print(f"Duplicate incident ignored for {db_incident.module} (Time diff: {time_diff}s)")
                    return None
                    
            db.add(db_incident)
            db.commit()
            db.refresh(db_incident)
            return db_incident
        finally:
            db.close()
            
    except Exception as e:
        print(f"Error parsing graph output: {e}")
        return None


def run_action_agent(incident_id: str):
    """Called after approval to execute action."""
    db = SessionLocal()
    try:
        incident = db.query(Incident).filter(Incident.incident_id == incident_id).first()
        if not incident:
            return "Incident not found"
            
        action_prompt = f"Please restart module {incident.module}."
        result = action_agent(action_prompt)
        
        incident.action_taken = True
        
        # FIX: Access the message correctly
        try:
            incident.restart_status = result.message.content[0].text
        except AttributeError:
             # Fallback if the object schema varies or we test without full strands package
            if hasattr(result, "message") and isinstance(result.message, dict):
                incident.restart_status = result.message["content"][0]["text"]
            else:
                 incident.restart_status = str(result)
                 
        db.commit()
        return incident.restart_status
    finally:
        db.close()
