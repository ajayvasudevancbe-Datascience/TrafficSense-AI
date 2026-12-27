"""The TrafficSense AI Agent: a LangGraph tool-calling loop over Gemini.

The graph is: agent (LLM) -> tools (Python) -> agent ... -> final answer.
All numerical results come from the Python tools; a numeric check rejects an answer
that cites a number absent from the tool outputs and asks the model to redo it once.
"""
from __future__ import annotations

import json
import re
from typing import Annotated, Any, TypedDict

from app.agents.tools import TOOLS
from app.core.config import settings
from app.services.gemini_service import GeminiError, NOT_CONFIGURED_MESSAGE, is_configured

SYSTEM_PROMPT = (
    "You are the TrafficSense AI Agent for a smart-city traffic analytics platform.\n"
    "You have Python tools: analyze_dataset, predict_traffic, classify_congestion, evaluate_models, analyze_location, generate_report.\n"
    "Always call the relevant tool(s) before answering; never invent numbers.\n"
    "Every number you report must appear in a tool output. If a tool returns an error, say so plainly.\n"
    "Keep the final answer short and structured: key findings, the numbers behind them, and what they mean.\n"
    "When asked for a report, call generate_report and include the returned file name.\n"
    "Sample datasets are synthetic — mention that when it matters.\n"
)

MAX_TOOL_ROUNDS = 8


class AgentState(TypedDict):
    messages: Annotated[list, "add_messages"]


def _message_text(message: Any) -> str:
    content = getattr(message, "content", message)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                if item.get("type") == "text" or "text" in item:
                    parts.append(str(item.get("text", "")))
            elif isinstance(item, str):
                parts.append(item)
        return "".join(parts)
    return str(content)


def _build_graph():
    from langchain_google_genai import ChatGoogleGenerativeAI
    from langgraph.graph import END, START, StateGraph
    from langgraph.graph.message import add_messages  # noqa: F401
    from langgraph.prebuilt import ToolNode

    llm = ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key,
        temperature=0.1,
    )
    llm_with_tools = llm.bind_tools(TOOLS)

    def call_model(state: AgentState):
        from langchain_core.messages import SystemMessage

        response = llm_with_tools.invoke([SystemMessage(content=SYSTEM_PROMPT), *state["messages"]])
        return {"messages": [response]}

    def should_continue(state: AgentState) -> str:
        last = state["messages"][-1]
        tool_calls = getattr(last, "tool_calls", None)
        if tool_calls:
            return "tools"
        return END

    tool_node = ToolNode(TOOLS)
    graph = StateGraph(AgentState)
    graph.add_node("agent", call_model)
    graph.add_node("tools", tool_node)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")
    return graph.compile()


NUM_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def extract_numbers(text: str) -> list[str]:
    return NUM_RE.findall(text or "")


def _to_floats(nums: list[str]) -> list[float]:
    out = []
    for n in nums:
        try:
            out.append(float(n.replace(",", "")))
        except ValueError:
            pass
    return out


def find_unverified_numbers(answer: str, allowed_texts: list[str]) -> list[str]:
    """Numbers in the answer (3+ digits or decimal) that do not appear in any tool output."""
    allowed = _to_floats([n for t in allowed_texts for n in extract_numbers(t)])
    bad: list[str] = []
    for raw in extract_numbers(answer):
        try:
            val = float(raw.replace(",", ""))
        except ValueError:
            continue
        is_decimal = "." in raw
        if not is_decimal and abs(val) < 100:
            continue  # small counts such as "3 locations" or "4 models"
        if not any(abs(val - a) <= max(0.06, abs(a) * 0.0005) for a in allowed):
            bad.append(raw)
    return bad


def _steps_from_messages(messages: list[Any]) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    for m in messages:
        kind = getattr(m, "type", None) or getattr(m, "role", "")
        tool_calls = getattr(m, "tool_calls", None) or []
        content = _message_text(m)
        if kind == "human":
            steps.append({"type": "request", "content": content[:300]})
        elif kind == "ai" or kind == "assistant":
            if tool_calls:
                for tc in tool_calls:
                    steps.append({"type": "tool_call", "tool": tc.get("name"), "args": tc.get("args", {})})
            if content.strip():
                steps.append({"type": "answer", "content": content[:4000]})
        elif kind == "tool":
            steps.append({"type": "tool_result", "tool": getattr(m, "name", "tool"), "content": content[:1600]})
    return steps


def run_agent(dataset_id: int, request: str) -> dict[str, Any]:
    """Run the LangGraph agent for one request on one dataset."""
    if not is_configured():
        raise GeminiError("not_configured", NOT_CONFIGURED_MESSAGE)
    try:
        from langchain_core.messages import HumanMessage
    except Exception as exc:  # noqa: BLE001
        raise GeminiError("error", f"LangChain is not available: {exc}") from exc

    graph = _build_graph()
    prompt = f"Dataset id: {dataset_id}. Request: {request}"
    state: dict[str, Any] = {"messages": [HumanMessage(content=prompt)]}
    config = {"recursion_limit": MAX_TOOL_ROUNDS * 2 + 4}
    try:
        result = graph.invoke(state, config=config)
    except Exception as exc:  # noqa: BLE001
        raise _map_agent_error(exc) from exc

    messages = result["messages"]
    tool_texts = [_message_text(m) for m in messages if (getattr(m, "type", "") == "tool")]
    last_ai = [m for m in messages if getattr(m, "type", "") == "ai"]
    answer = _message_text(last_ai[-1]) if last_ai else ""
    unverified = find_unverified_numbers(answer, tool_texts)

    if unverified:
        from langchain_core.messages import HumanMessage

        fix_prompt = (
            f"Some numbers in your answer were not produced by any tool: {', '.join(unverified[:8])}. "
            "Rewrite the final answer using only numbers that appear in the tool outputs. If a number is not available, say so."
        )
        try:
            second = graph.invoke({"messages": [*messages, HumanMessage(content=fix_prompt)]}, config=config)
            messages = second["messages"]
            tool_texts = [_message_text(m) for m in messages if getattr(m, "type", "") == "tool"]
            last_ai = [m for m in messages if getattr(m, "type", "") == "ai"]
            answer = _message_text(last_ai[-1]) if last_ai else answer
            unverified = find_unverified_numbers(answer, tool_texts)
        except Exception:  # noqa: BLE001
            pass

    return {
        "answer": answer.strip(),
        "steps": _steps_from_messages(messages),
        "verified": not unverified,
        "unverified_numbers": unverified,
        "model": settings.gemini_model,
    }


def _map_agent_error(exc: Exception) -> GeminiError:
    text = str(exc).lower()
    if any(k in text for k in ("api key", "api_key", "401", "unauthenticated", "invalid key", "permission_denied", "403")):
        return GeminiError("invalid_key", "The Gemini API key was rejected. Check GEMINI_API_KEY in backend/.env.")
    if any(k in text for k in ("429", "resource_exhausted", "quota", "rate limit", "too many requests")):
        return GeminiError("quota", "The Gemini API quota for this model was reached. Try again later or set another GEMINI_MODEL in backend/.env.")
    if any(k in text for k in ("timeout", "timed out", "connection", "network", "getaddrinfo", "unreachable", "ssl", "failed to resolve")):
        return GeminiError("network", "Could not reach the Gemini API (network error). Check your connection and try again.")
    if "recursion" in text or "recursion_limit" in text:
        return GeminiError("error", "The agent used too many tool steps without finishing. Try a narrower request.")
    return GeminiError("error", f"The agent failed: {exc}")
