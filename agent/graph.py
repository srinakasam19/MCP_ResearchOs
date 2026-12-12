from __future__ import annotations

import asyncio
from typing import Any, Callable
from langgraph.graph import END, START, StateGraph

from .agents import (
    run_critic_agent,
    run_github_agent,
    run_knowledge_agent,
    run_planner_agent,
    run_web_agent,
)
from .state import ResearchState
from .synthesizer import synthesize

MAX_ITERATIONS = 2


def build_research_graph(
    client: Any,
    max_iterations: int = MAX_ITERATIONS,
    on_event: Callable[[dict[str, Any]], None] | None = None,
):
    def emit(event: dict[str, Any]) -> None:
        if on_event is not None:
            on_event(event)

    async def discover(state: ResearchState) -> dict[str, Any]:
        emit({"type": "node", "node": "discover", "status": "running"})
        caps = await client.discover()
        emit({"type": "node", "node": "discover", "status": "completed"})
        return {
            "capabilities": caps,
            "iteration": 0,
            "actions": [],
            "evidence": [],
            "errors": [],
            "agent_logs": [{"agent": "discover", "status": "completed"}],
            "web_findings": [],
            "github_findings": [],
            "knowledge_findings": [],
            "verification": {},
            "supervisor_decision": {},
            "execution_status": "discovered",
            "seen_calls": [],
        }

    async def planner(state: ResearchState) -> dict[str, Any]:
        emit({"type": "agent", "agent": "planner", "status": "running"})
        plan_model = await run_planner_agent(state["request"], state.get("capabilities"))
        plan_dict = plan_model.model_dump()
        logs = list(state.get("agent_logs", []))
        logs.append(
            {
                "agent": "planner",
                "status": "completed",
                "required_agents": plan_model.required_agents,
                "requires_research": plan_model.requires_research,
            }
        )
        emit({
            "type": "agent",
            "agent": "planner",
            "status": "completed",
            "required_agents": plan_model.required_agents,
        })
        return {
            "plan": plan_dict,
            "agent_logs": logs,
            "supervisor_decision": {
                "route": "execute_agents" if plan_model.requires_research else "synthesize",
                "agents": plan_model.required_agents,
            },
            "execution_status": "planned",
        }

    def route_after_plan(state: ResearchState) -> str:
        if state.get("plan", {}).get("requires_research", True):
            return "execute_agents"
        return "synthesize"

    async def execute_agents(state: ResearchState) -> dict[str, Any]:
        plan = state.get("plan", {})
        caps = state.get("capabilities", {})
        iteration = state.get("iteration", 0)
        seen_calls = set(state.get("seen_calls", []))

        required = plan.get("required_agents") or ["web", "github", "knowledge"]
        agent_runners = {
            "web": run_web_agent,
            "github": run_github_agent,
            "knowledge": run_knowledge_agent,
        }

        selected = [(name, agent_runners[name]) for name in required if name in agent_runners]
        for name, _ in selected:
            emit({"type": "agent", "agent": name, "status": "running", "iteration": iteration})
        tasks = [runner(client, plan, caps, iteration, seen_calls) for _, runner in selected]
        raw_results = await asyncio.gather(*tasks, return_exceptions=True)

        web_findings = list(state.get("web_findings", []))
        github_findings = list(state.get("github_findings", []))
        knowledge_findings = list(state.get("knowledge_findings", []))
        errors = list(state.get("errors", []))
        actions = list(state.get("actions", []))
        logs = list(state.get("agent_logs", []))

        for (name, _), res in zip(selected, raw_results):
            if isinstance(res, Exception):
                errors.append(f"{name}_agent: {res}")
                logs.append({"agent": name, "iteration": iteration, "status": "error", "error": str(res)})
                emit({"type": "agent", "agent": name, "status": "error", "iteration": iteration, "error": str(res)})
                continue

            findings = res.get("findings", [])
            agent_errors = res.get("errors", [])
            agent_actions = res.get("actions", [])
            errors.extend(agent_errors)
            actions.extend(agent_actions)

            if name == "web":
                web_findings.extend(findings)
            elif name == "github":
                github_findings.extend(findings)
            elif name == "knowledge":
                knowledge_findings.extend(findings)

            logs.append(
                {
                    "agent": name,
                    "iteration": iteration,
                    "status": "completed",
                    "findings_count": len(findings),
                    "errors_count": len(agent_errors),
                }
            )
            emit({
                "type": "agent",
                "agent": name,
                "status": "completed",
                "iteration": iteration,
                "findings_count": len(findings),
                "errors_count": len(agent_errors),
            })

        return {
            "web_findings": web_findings,
            "github_findings": github_findings,
            "knowledge_findings": knowledge_findings,
            "actions": actions,
            "errors": errors,
            "agent_logs": logs,
            "seen_calls": sorted(seen_calls),
            "iteration": iteration + 1,
            "execution_status": "agents_executed",
        }

    async def merge_findings(state: ResearchState) -> dict[str, Any]:
        combined = (
            list(state.get("web_findings", []))
            + list(state.get("github_findings", []))
            + list(state.get("knowledge_findings", []))
        )
        return {
            "evidence": combined,
            "execution_status": "merged",
        }

    async def critic(state: ResearchState) -> dict[str, Any]:
        emit({"type": "agent", "agent": "critic", "status": "running", "iteration": state.get("iteration", 0)})
        verification = await run_critic_agent(
            state.get("plan", {}),
            state.get("evidence", []),
            state.get("iteration", 0),
            max_iterations=max_iterations,
        )
        v_dict = verification.model_dump()
        logs = list(state.get("agent_logs", []))
        logs.append(
            {
                "agent": "critic",
                "iteration": state.get("iteration", 0),
                "sufficient": verification.sufficient,
                "needs_more_research": verification.needs_more_research,
            }
        )
        emit({
            "type": "agent",
            "agent": "critic",
            "status": "completed",
            "iteration": state.get("iteration", 0),
            "needs_more_research": verification.needs_more_research,
        })
        return {
            "verification": v_dict,
            "agent_logs": logs,
            "supervisor_decision": {
                "route": "execute_agents" if verification.needs_more_research else "synthesize",
                "rationale": verification.rationale,
            },
            "execution_status": "verified",
        }

    def route_after_critic(state: ResearchState) -> str:
        verification = state.get("verification", {})
        iteration = state.get("iteration", 0)
        if verification.get("needs_more_research") and iteration < max_iterations:
            return "execute_agents"
        return "synthesize"

    async def finalize(state: ResearchState) -> dict[str, Any]:
        emit({"type": "agent", "agent": "synthesizer", "status": "running"})
        evidence = state.get("evidence", [])
        report = await synthesize(state.get("plan", {}), evidence, state.get("errors", []))
        logs = list(state.get("agent_logs", []))
        logs.append({"agent": "synthesizer", "status": "completed", "coverage": len(evidence)})
        emit({"type": "agent", "agent": "synthesizer", "status": "completed", "coverage": len(evidence)})
        return {
            "report": report,
            "coverage": len(evidence),
            "agent_logs": logs,
            "execution_status": "completed",
        }

    graph = StateGraph(ResearchState)
    graph.add_node("discover", discover)
    graph.add_node("planner", planner)
    graph.add_node("execute_agents", execute_agents)
    graph.add_node("merge_findings", merge_findings)
    graph.add_node("critic", critic)
    graph.add_node("synthesize", finalize)

    graph.add_edge(START, "discover")
    graph.add_edge("discover", "planner")
    graph.add_conditional_edges(
        "planner",
        route_after_plan,
        {"execute_agents": "execute_agents", "synthesize": "synthesize"},
    )
    graph.add_edge("execute_agents", "merge_findings")
    graph.add_edge("merge_findings", "critic")
    graph.add_conditional_edges(
        "critic",
        route_after_critic,
        {"execute_agents": "execute_agents", "synthesize": "synthesize"},
    )
    graph.add_edge("synthesize", END)

    return graph.compile()
