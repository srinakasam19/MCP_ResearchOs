from __future__ import annotations
import re
from .ollama import GroqClient

async def create_plan(request: str) -> dict:
    """Extract a research plan from any user question — not limited to comparisons."""
    # Extract capitalized names/entities, but also common lowercase tech terms
    names = re.findall(r"(?:[A-Z][A-Za-z0-9.-]+)", request)
    # Also capture quoted terms and well-known lowercase tech names
    quoted = re.findall(r'"([^"]+)"|\'([^\']+)\'', request)
    names += [q[0] or q[1] for q in quoted]
    
    fallback = {
        "objective": request,
        "questions": [
            "What are the key facts and features relevant to the topic?",
            "What evidence, data, or documentation is available?",
            "What are the strengths, limitations, and practical recommendations?"
        ],
        "entities": list(dict.fromkeys(names))[:6],
        "methodology": "Use all available MCP tools to gather real-time evidence from web, GitHub, and local knowledge base.",
        "requires_research": True
    }

    result = await GroqClient().json(
        "You are a research planner. Given a user question, extract a research plan.\n"
        "Return ONLY valid JSON with these fields:\n"
        "- objective: the user's goal in one sentence\n"
        "- questions: array of 2-4 specific research questions to answer\n"
        "- entities: array of key topics/technologies/names to research (extract from the user's question)\n"
        "- methodology: brief approach description\n"
        "- requires_research: boolean. Set to false ONLY if the question is a simple factual or general knowledge question you can answer directly without needing to search the web/GitHub (e.g. 'What is 2+2', 'Explain OOP'). Otherwise set to true.\n"
        "IMPORTANT: entities must come from the user's question. Do NOT add unrelated topics.",
        request
    )
    return {**fallback, **result} if isinstance(result, dict) else fallback

async def select_actions(plan: dict, capabilities: dict, iteration: int) -> list[dict]:
    """Dynamically select MCP tools based on the user's actual question and available capabilities."""
    tools = [(server, t) for server, v in capabilities.items() for t in v.get("tools", []) if v.get("status") == "connected"]
    
    llm = GroqClient()
    available = [{"server": s, "tool": t["name"], "description": t.get("description", ""), "inputSchema": t.get("inputSchema", {})} for s, t in tools]
    
    actions = []
    try:
        proposed = await llm.json(
            "You are an MCP tool selector. Given a research objective and available tools, "
            "choose the best tools to gather evidence.\n"
            "Return JSON: {\"actions\": [{\"server\": \"...\", \"tool\": \"...\", \"arguments\": {...}}]}\n"
            "Rules:\n"
            "- Only use tools from the provided list\n"
            "- Arguments must match the tool's input schema\n"
            "- Choose tools that directly help answer the research objective\n"
            "- For comparisons: search for each entity separately\n"
            "- For general questions: use web search and relevant tools\n"
            "- Do NOT use workspace tools (create/update) during research\n"
            "- Maximum 6 actions per iteration",
            str({"objective": plan["objective"], "iteration": iteration, "available_tools": available})
        )
        if isinstance(proposed, dict) and isinstance(proposed.get("actions"), list):
            permitted = {(x["server"], x["tool"]) for x in available}
            # Filter out workspace write tools — those are for saving, not research
            write_tools = {"create_document", "update_document", "create_note", "create_task"}
            actions = [
                x for x in proposed["actions"]
                if isinstance(x, dict)
                and (x.get("server"), x.get("tool")) in permitted
                and isinstance(x.get("arguments"), dict)
                and x.get("tool") not in write_tools
            ]
    except Exception as e:
        print(f"LLM tool selection failed: {e}")

    # Build guaranteed coverage fallbacks using the ACTUAL entities from the plan
    entities = plan.get("entities", [])
    entities = [str(e) if not isinstance(e, str) else e for e in entities]
    entities = [e for e in entities if e.strip()]

    if not entities:
        # Extract from the objective as a last resort
        obj = plan.get("objective", "")
        entities = re.findall(r"[A-Z][A-Za-z0-9-]+", obj)[:4]
        if not entities:
            # For lowercase queries like "what is python", extract key words
            words = [w for w in obj.split() if len(w) > 3 and w.lower() not in {
                "what", "which", "where", "when", "that", "this", "with", "from",
                "have", "does", "about", "between", "compare", "explain", "describe"
            }]
            entities = words[:3]

    fallback_actions = []
    objective = plan.get("objective", "")
    
    if iteration == 0:
        # First pass: broad search for each entity
        web_search = next(((s, t) for s, t in tools if "search_web" == t["name"]), None)
        if web_search:
            for ent in entities:
                covered = any(ent.lower() in str(act.get("arguments", "")).lower() and act.get("tool") == "search_web" for act in actions)
                if not covered:
                    fallback_actions.append({
                        "server": web_search[0],
                        "tool": "search_web",
                        "arguments": {"query": f"{ent} {objective[:60]}"}
                    })
        
        # Search GitHub repos for each entity
        repo_search = next(((s, t) for s, t in tools if "search_repositories" == t["name"]), None)
        if repo_search:
            for ent in entities:
                covered = any(ent.lower() in str(act.get("arguments", "")).lower() and act.get("tool") == "search_repositories" for act in actions)
                if not covered:
                    fallback_actions.append({
                        "server": repo_search[0],
                        "tool": "search_repositories",
                        "arguments": {"query": ent}
                    })

        # Also search local knowledge base
        knowledge_search = next(((s, t) for s, t in tools if "search_documents" == t["name"]), None)
        if knowledge_search:
            covered = any(act.get("tool") == "search_documents" for act in actions)
            if not covered:
                fallback_actions.append({
                    "server": knowledge_search[0],
                    "tool": "search_documents",
                    "arguments": {"query": objective[:100]}
                })
    else:
        # Second pass: deeper research — news, documentation
        web_search = next(((s, t) for s, t in tools if "search_web" == t["name"]), None)
        if web_search:
            for ent in entities:
                covered = any(ent.lower() in str(act.get("arguments", "")).lower() for act in actions)
                if not covered:
                    fallback_actions.append({
                        "server": web_search[0],
                        "tool": "search_web",
                        "arguments": {"query": f"{ent} documentation tutorial guide 2024 2025"}
                    })

        # Search for news
        news_search = next(((s, t) for s, t in tools if "search_news" == t["name"]), None)
        if news_search:
            covered = any(act.get("tool") == "search_news" for act in actions)
            if not covered:
                fallback_actions.append({
                    "server": news_search[0],
                    "tool": "search_news",
                    "arguments": {"query": objective[:80]}
                })

        # Search repos if not covered
        repo_search = next(((s, t) for s, t in tools if "search_repositories" == t["name"]), None)
        if repo_search:
            for ent in entities:
                covered = any(ent.lower() in str(act.get("arguments", "")).lower() and act.get("tool") in ("search_repositories", "get_repository") for act in actions)
                if not covered:
                    fallback_actions.append({
                        "server": repo_search[0],
                        "tool": "search_repositories",
                        "arguments": {"query": ent, "limit": 3}
                    })

    # Merge: LLM actions first, then fallbacks, max 8 total
    merged = actions + [act for act in fallback_actions if act not in actions]
    return merged[:8]
