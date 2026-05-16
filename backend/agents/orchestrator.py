from __future__ import annotations

from agents.podcast_agent import podcast_agent
from agents.qa_agent import qa_agent


ORCHESTRATOR_INSTRUCTION = """
You are the InsightsLM orchestrator.
If the user wants to ask a question about their documents, delegate to qa_agent.
If the user wants to generate a podcast or audio overview, delegate to podcast_agent.
Always be helpful, concise, and route immediately without asking for clarification
unless the intent is completely ambiguous.
"""


try:
    from google.adk.agents import Agent

    sub_agents = [agent for agent in (qa_agent, podcast_agent) if agent is not None]
    root_agent = Agent(
        name="insightslm_orchestrator",
        model="gemini-2.5-flash",
        description="Routes user requests to the appropriate InsightsLM agent.",
        instruction=ORCHESTRATOR_INSTRUCTION,
        sub_agents=sub_agents,
    )
except Exception:
    root_agent = None

