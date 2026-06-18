import os
from typing import TypedDict, Annotated, Literal
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket
from langchain_groq import ChatGroq
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph.message import add_messages
from pydantic import BaseModel


load_dotenv()
app = FastAPI()

# Create LLM instance
llm = ChatGroq(
    model="llama-3.1-8b-instant",
    temperature=0
)

memory_saver = MemorySaver()
# LangGraph State
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    code: str
    review: str
    final_code: str
    explanation: str
    status: str
    route: str


class RouterDecision(BaseModel):
    route: Literal["code_review","chat"]

router_llm = llm.with_structured_output(RouterDecision)

# Input Guardrail

def input_guard_agent(state:AgentState):
    blocked_words=[
        "hack",
        "password steal",
        "malware"
    ]
    code_lower = state["code"].lower()

    for word in blocked_words:
        if word in code_lower:
            return {
                "final_code":
                "Request blocked by input guardrail.",
                "status":"blocked"
            }
    return {
        "status":"allowed"
    }


# Decision Agent

def router_agent(state:AgentState):
    print("state",state)
    user_msg = state["messages"][-1].content
    print("user_msg",user_msg)
    messages = state["messages"]

    print("messages \n\n",messages)

    response=router_llm.invoke(f"""
You are a router agent that decides the next step in a code review workflow.

Classify User Request:

Conversation History:
{messages}

User Request:
{user_msg}

Allowed outputs:

code_review
chat

Classification rules:

Return chat when:
- user asks why
- user asks explanation
- user asks about previous code
- user asks follow up question
- user asks "what error", "why changed", "explain"
- user asks for code review or doubts of previous code

Return code_review ONLY when:
- user provides NEW source code  which is not in conversation history


IMPORTANT:
Return ONLY one word.
Do not explain.
Do not write code.
Do not use markdown.
Do not add punctuation.
""")

    print("router response",response.route)
    return {
        "route":response.route
    }


def route_decision(state):
    return state["route"]


def chat_agent(state:AgentState):

    messages = state["messages"]
    latest_question = messages[-1].content
    conversation = "\n".join(
        [
            f"{msg.type}: {msg.content}"
            for msg in messages
        ]
    )
    response = llm.invoke(f"""

You are a code assistant.

Use conversation history only as context.
If Question asked by User has reference in History, use that context to answer.

Conversation History:

{conversation}

Current User Question:

{latest_question}

Rules:

- Answer ONLY current user question.
- If user asks previous code, get it from history.
- If user asks updated code again, return the previous updated code.
- Do not repeat answers from older questions.
- Do not answer previous user messages.

""")


    print("chat response",response.content)
    return {
        "final_code":"",
        "explanation":response.content,

        "messages":[
            {
                "role":"assistant",
                "content":response.content
            }
        ]
    }

# Reviewer Agent

def reviewer_agent(state:AgentState):
    if state.get("status")=="blocked":
        return state

    prompt=f"""

You are a bug detection agent.
Find ONLY real coding errors.

CODE:

{state['code']}

Rules:

- Detect syntax errors.
- Detect runtime errors.
- Detect logical bugs.
- Do not suggest optimization.
- Do not suggest refactoring.
- Do not write fixed code.

Return short issue summary.
"""

    response=llm.invoke(prompt)
    return {
        "review":response.content
    }


# Optimizer Agent

def optimizer_agent(state:AgentState):
    if state.get("status")=="blocked":
        return state

    prompt=f"""

You are a code fixing agent.
Original Code:
{state['code']}

Issue:
{state['review']}

Rules:

- Fix only bugs.
- Keep same language.
- Keep same function names.
- Do not add validation.
- Do not add comments.
- Keep formatting.

Return exactly:
Updated Code:
(corrected code)

Explanation:
(short explanation)
"""

    response=llm.invoke(prompt)

    print("response",response.content)
    result = response.content.split("Explanation:")
    updated_code = result[0].strip()
    explanation = result[1].strip()
    return {
        "final_code":updated_code,
        "explanation":explanation,
         "messages":[

            {
                "role":"assistant",
                "content":response.content
            }

        ]
    }


# Output Guardrail

def output_guard_agent(state:AgentState):
    output=state["final_code"]

    if "password" in output.lower():
        return {
            "final_code":
            "Output blocked by safety guardrail"
        }
    return state


# LangGraph Setup

workflow=StateGraph(
    AgentState
)

workflow.add_node(
    "router",
    router_agent
)
workflow.add_node(
    "chat",
    chat_agent
)
workflow.add_node(
    "input_guard",
    input_guard_agent
)
workflow.add_node(
    "reviewer",
    reviewer_agent
)
workflow.add_node(
    "optimizer",
    optimizer_agent
)
workflow.add_node(
    "output_guard",
    output_guard_agent
)


workflow.set_entry_point(
    "router"
)

workflow.add_edge(
    "input_guard",
    "reviewer"
)
workflow.add_conditional_edges(
    "router",
    route_decision,
    {
        "code_review":"input_guard",
        "chat":"chat"
    }
)

workflow.add_edge(
    "reviewer",
    "optimizer"
)
workflow.add_edge(
    "optimizer",
    "output_guard"
)
workflow.add_edge(
    "output_guard",
    END
)
workflow.add_edge(
    "chat",
    END
)

code_agent=workflow.compile(
    checkpointer=memory_saver
)


# WebSocket

@app.websocket("/chat")
async def chat(
    websocket:WebSocket
):
    await websocket.accept()
    while True:
        try:
            user_code = (
                await websocket.receive_text()
            )
            result = code_agent.invoke({
                "messages":[{
                "role":"user",
                "content":user_code}],

                "code":user_code,
                "review":"",
                "final_code":"",
                "explanation":"",
                "status":""
            },
            config={"configurable":{
            "thread_id":"user_123"}}
            )
            if result["route"]!="chat":
                await websocket.send_text(
                    result["final_code"]
                )

            await websocket.send_text(
                result["explanation"]
            )
        except Exception as e:
            await websocket.send_text(
                f"Error: {str(e)}"
            )

    