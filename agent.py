from langgraph.graph import StateGraph, START, END
from langchain_google_genai import ChatGoogleGenerativeAI
from typing import TypedDict, Annotated, Literal
from pydantic import BaseModel, Field
import json
import re
import operator
import os
from dotenv import load_dotenv

load_dotenv()

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

generative_llm = ChatGoogleGenerativeAI(model="gemma-3-12b-it", api_key=GOOGLE_API_KEY)
optimizer_llm  = ChatGoogleGenerativeAI(model="gemma-3-12b-it", api_key=GOOGLE_API_KEY)
evaluator_llm  = ChatGoogleGenerativeAI(model="gemma-3-12b-it", api_key=GOOGLE_API_KEY)


class PostState(TypedDict):
    topic: str
    post: str
    evaluation: Literal["approved", "needs_improvement"]
    feedback: str
    iteration: int
    max_iteration: int

    post_history: Annotated[list[str], operator.add]
    feedback_history: Annotated[list[str], operator.add]


class PostEvaluated(BaseModel):
    evaluation: Literal["approved", "needs_improvement"] = Field(..., description="Final evaluation result.")
    feedback: str = Field(..., description="Feedback for the post.")


structured_llm = evaluator_llm.with_structured_output(PostEvaluated)


def generate_post(state: PostState) -> PostState:
    prompt = f"""
You are a sharp, funny guy who writes viral one-liners for X (Twitter).

Your job: write ONE short post about the topic below.

Topic: {state['topic']}

Tone & style:
- Observational / self-deprecating / mildly absurd.
- Relatable to Indian developers (offices, chai, meetings, prod issues, parents, etc.).
- Simple, everyday English.

Hard rules:
- MAX 240 characters. Stay clearly under the X limit.
- NO options. NO bullet points. NO headings.
- NO explanation, NO notes, NO analysis, NO meta-commentary.
- NO markdown formatting (no **bold**, no lists).
- NO surrounding quotes.
- Output EXACTLY ONE line of text: the final post only.

Now write the post.
"""

    response = generative_llm.invoke(prompt).content.strip()

    # safety guard: use only first line and hard-trim length
    first_line = response.split("\n")[0].strip()
    tweet = first_line[:240]

    return {
        "post": tweet,
        "post_history": [tweet],
    }


def evaluate_post(state: PostState) -> PostState:
    prompt = f"""
You are a ruthless, no-laugh-given social media critic. You evaluate posts based on humor, originality, and virality.

Evaluate the following post:
post: "{state['post']}"

Respond EXACTLY in the following JSON format:

{{
  "evaluation": "approved" or "needs_improvement",
  "feedback": "one paragraph explaining strengths and weaknesses"
}}
"""

    raw_response = evaluator_llm.invoke(prompt).content

    match = re.search(r"\{[\s\S]*\}", raw_response)
    if match:
        json_text = match.group(0)
        try:
            obj = json.loads(json_text)
        except Exception:
            obj = json.loads(json_text.replace("'", '"'))
    else:
        obj = {
            "evaluation": "needs_improvement",
            "feedback": raw_response,
        }

    return {
        "evaluation": obj["evaluation"],
        "feedback": obj["feedback"],
        "feedback_history": [obj["feedback"]],
    }

def optimize_post(state: PostState) -> PostState:
    prompt = f"""
You improve posts for virality and humor.

Topic: {state['topic']}
Current post: {state['post']}
Feedback: {state['feedback']}

Rewrite the post.

Rules:
- Keep the same basic idea, just make it sharper/funnier.
- MAX 240 characters.
- Simple, everyday English.
- Audience: Indian developers.
- NO options. NO bullet points. NO headings.
- NO explanation, NO notes, NO analysis.
- NO markdown and NO surrounding quotes.
- Output EXACTLY ONE line: the improved post only.
"""

    response = optimizer_llm.invoke(prompt).content.strip()
    first_line = response.split("\n")[0].strip()
    tweet = first_line[:240]
    iteration = state["iteration"] + 1

    return {
        "post": tweet,
        "iteration": iteration,
        "post_history": [tweet],
    }


def route_evaluation(state: PostState):
    if state["evaluation"] == "approved" or state["iteration"] >= state["max_iteration"]:
        return "approved"
    else:
        return "needs_improvement"


graph = StateGraph(PostState)
graph.add_node("generate", generate_post)
graph.add_node("evaluate", evaluate_post)
graph.add_node("optimize", optimize_post)

graph.add_edge(START, "generate")
graph.add_edge("generate", "evaluate")
graph.add_conditional_edges(
    "evaluate",
    route_evaluation,
    {"approved": END, "needs_improvement": "optimize"},
)
graph.add_edge("optimize", "evaluate")

workflow = graph.compile()


def generate_best_post(topic: str, max_iteration: int = 5) -> PostState:
    """Main function you’ll import elsewhere."""
    initial_state: PostState = {
        "topic": topic,
        "post": "",
        "evaluation": "needs_improvement",
        "feedback": "",
        "iteration": 1,
        "max_iteration": max_iteration,
        "post_history": [],
        "feedback_history": [],
    }

    final_state = workflow.invoke(initial_state)
    return final_state
