from __future__ import annotations
import asyncio
from langgraph.graph import StateGraph, START, END
from .state import ResearchState
from .planner import create_plan,select_actions
from .synthesizer import synthesize

def build_research_graph(client):
    async def discover(state): return {"capabilities":await client.discover(),"iteration":0,"evidence":[],"errors":[]}
    async def plan(state): return {"plan":await create_plan(state["request"])}
    async def investigate(state):
        actions=await select_actions(state["plan"],state["capabilities"],state["iteration"]); evidence=list(state["evidence"])
        results=await asyncio.gather(*(client.call_tool(**action) for action in actions))
        errors=list(state["errors"])
        for action, result in zip(actions, results):
            if "error" in result: errors.append(f"{action['server']}.{action['tool']}: {result['error']}")
            else:evidence.append({**action,"output_summary":"\n".join(result["content"])[:3000],"source":"MCP tool response"})
        return {"actions":actions,"evidence":evidence,"errors":errors,"iteration":state["iteration"]+1}
    def continue_research(state): return "investigate" if state["iteration"] < 2 and len(state["evidence"]) < 6 else "synthesize"
    async def finalize(state):
        return {
            "report": await synthesize(state["plan"], state["evidence"], state.get("errors", [])),
            "coverage": len(state["evidence"]),
        }
    def check_requires_research(state):
        return "investigate" if state.get("plan", {}).get("requires_research", True) else "synthesize"

    graph=StateGraph(ResearchState);graph.add_node("discover",discover);graph.add_node("plan",plan);graph.add_node("investigate",investigate);graph.add_node("synthesize",finalize)
    graph.add_edge(START,"discover");graph.add_edge("discover","plan")
    graph.add_conditional_edges("plan", check_requires_research, {"investigate": "investigate", "synthesize": "synthesize"})
    graph.add_conditional_edges("investigate",continue_research,{"investigate":"investigate","synthesize":"synthesize"});graph.add_edge("synthesize",END)
    return graph.compile()
