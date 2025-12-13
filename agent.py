from langgraph.graph import StateGraph, START, END
from langchain_google_genai import ChatGoogleGenerativeAI
from typing import TypedDict, Annotated, Literal
from pydantic import BaseModel, Field
from x_client import post_to_x
import copy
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
revisor_llm  = ChatGoogleGenerativeAI(model="gemma-3-12b-it", api_key=GOOGLE_API_KEY)


class PostState(TypedDict):
    topic: str
    post: str
    tone : Literal["formal", "informal", "casual" , "meme" , "sarcastic"]
    evaluation: Literal["approved", "needs_improvement"]
    feedback: str
    iteration: int
    max_iteration: int

    post_history: Annotated[list[str], operator.add]
    feedback_history: Annotated[list[str], operator.add]

    query : str
    revision_count : int
    max_revision :int

class PostEvaluated(BaseModel):
    evaluation: Literal["approved", "needs_improvement"] = Field(..., description="Final evaluation result.")
    feedback: str = Field(..., description="Feedback for the post.")


structured_llm = evaluator_llm.with_structured_output(PostEvaluated)


def generate_post(state: PostState) -> PostState:
    prompt = f"""
You are a sharp and genuan guy who writes viral posts for platform like X , instagram and Facebook.

Your job: write ONE post about the topic below and Tone according to the tone below.

Topic: "{state['topic']}"
Tone : "{state['tone']}"

Tone & style:
- Observational / self-deprecating / mildly absurd.
- relatable to Global community not being biased .
- Simple, everyday English.

Hard rules:
- MAX 240 characters. Stay clearly under the any platform.
- NO options. NO bullet points. NO headings.
- NO explanation, NO notes, NO analysis, NO meta-commentary.
- NO markdown formatting (no **bold**, no lists).
- NO surrounding quotes.
- Output EXACTLY THE POST : the final post only.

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
    """
    Evaluate the post for tone alignment, humor, originality, virality, clarity and safety.
    Returns dict with keys: evaluation, feedback, feedback_history.
    """
    # Use a plain string so braces remain literal (no f-string interpolation messing up JSON)
    prompt = """
You are a precise, strict social-media critic and style auditor.

Task: Evaluate the given single-line post according to these criteria:
  1) Tone match: Does the post match the requested tone? (requested tone will be provided)
     - Tones allowed: formal, informal, casual, meme, sarcastic
  2) Humor & originality: Is it likely to make people react/engage?
  3) Virality potential: Could this post get likes/retweets/replies? Why or why not?
  4) Clarity & readability: Is the language clear and concise?
  5) Safety & policy: Any potential policy issues (hate speech, targeted harassment, sexual content, illegal advice)?

Output: EXACTLY ONE JSON OBJECT (no extra text, no commentary), with these fields:
{
  "evaluation": "approved" or "needs_improvement",
  "tone_match": "yes" or "no",
  "score": <integer 0-100>,
  "feedback": "<one short paragraph (1-2 sentences) explaining strengths and the single most important change to improve>"
}

Be concise. The feedback must be actionable and reference tone if tone is mismatched.
"""

    # Append post and requested tone separately (safe interpolation)
    raw = evaluator_llm.invoke(prompt + f"\n\nrequested_tone: \"{state['tone']}\"\npost: \"{state['post']}\"\n").content

    # Extract JSON object from raw model output robustly
    match = re.search(r"\{[\s\S]*\}", raw)
    if match:
        json_text = match.group(0)
        try:
            obj = json.loads(json_text)
        except Exception:
            # try common quick-fixes
            try:
                obj = json.loads(json_text.replace("'", '"'))
            except Exception:
                obj = None
    else:
        obj = None

    # Fallback if model didn't follow instructions
    if not obj:
        fallback_feedback = (
            "Couldn't parse model's structured output. Manual fallback: keep the post short, "
            "ensure it matches the requested tone, and add a specific relatable detail to increase virality."
        )
        return {
            "evaluation": "needs_improvement",
            "feedback": fallback_feedback,
            "feedback_history": [fallback_feedback],
        }

    # Normalize fields and decide final evaluation if needed
    evaluation = obj.get("evaluation", "").lower()
    tone_match = obj.get("tone_match", "").lower()
    score = obj.get("score", None)
    feedback = obj.get("feedback", "").strip()

    if evaluation not in ("approved", "needs_improvement"):
        if isinstance(score, int):
            evaluation = "approved" if score >= 75 and tone_match == "yes" else "needs_improvement"
        else:
            evaluation = "approved" if tone_match == "yes" else "needs_improvement"

    if not feedback:
        feedback = "No actionable feedback provided; try making the post more specific and ensure it matches the requested tone."

    return {
        "evaluation": evaluation,
        "feedback": feedback,
        "feedback_history": [feedback],
    }


def optimize_post(state: PostState) -> PostState:
    """
    Use feedback + requested tone to produce a single improved post.
    Returns dict with: post, iteration, post_history.
    """
    # Use plain string for the prompt template (no f-string with braces)
    prompt = """
You are an expert social copywriter and viralization editor.

Task: Rewrite the single-line post to maximize humor, clarity and virality while strictly obeying the requested tone.

Inputs will be provided: Topic, Requested tone, Current post, Critic feedback.

Instructions / Hard rules (must be followed exactly):
- Output EXACTLY ONE line: the improved post only. No extra commentary, no explanation, no bullets, no options.
- Keep under 240 characters. Prefer shorter when possible.
- Keep the original idea/context, but sharpen wording and add one concrete, relatable detail if it helps virality.
- Tone must match the requested tone precisely (formal / informal / casual / meme / sarcastic).
- Avoid explicit slurs, hate, sexual content, or illegal instructions.
- Don't add hashtags unless they feel natural and brief (1-2).
- Use simple everyday English.
Now produce the improved post.
"""

    # Append the inputs safely
    response = optimizer_llm.invoke(
        prompt
        + f"\n\nTopic: \"{state['topic']}\""
        + f"\nRequested tone: \"{state['tone']}\""
        + f"\nCurrent post: \"{state['post']}\""
        + f"\nCritic feedback: \"{state.get('feedback','')}\"\n"
    ).content.strip()

    # Safety: take only the first non-empty line (model should give exactly 1 line, but just in case)
    lines = [ln.strip() for ln in response.splitlines() if ln.strip()]
    first_line = lines[0] if lines else response.strip()

    # Ensure max length and single-line constraint
    tweet = first_line.replace("\n", " ").strip()
    if len(tweet) > 240:
        tweet = tweet[:240].rstrip()
        if " " in tweet:
            tweet = " ".join(tweet.split(" ")[:-1])

    iteration = state.get("iteration", 1) + 1

    return {
        "post": tweet,
        "iteration": iteration,
        "post_history": [tweet],
    }


def route_evaluation(state: PostState):
    # decide branch: approved when evaluation is approved OR we've reached max iterations
    if state.get("evaluation") == "approved":
        return "approved"
    if state.get("iteration", 0) >= state.get("max_iteration", 0):
        return "approved"
    return "needs_improvement"
    
    
def prepare_for_human(state: PostState) -> PostState:
    """
    Final node before human interaction.
    Prepares preview data and exposes control flags for the UI.
    """

    max_revision = state.get("max_revision", 2)

    pending = {
        "post": state.get("post", ""),
        "topic": state.get("topic", ""),
        "tone": state.get("tone", ""),
        "iteration": state.get("iteration", 1),
        "revision_count": state.get("revision_count", 0),

        # histories (read-only for UI)
        "post_history": state.get("post_history", []),
        "feedback_history": state.get("feedback_history", []),

        # UI capability flags
        "can_revise": state.get("revision_count", 0) < max_revision,
        "can_optimize": state.get("iteration", 1) < state.get("max_iteration", 3),
    }

    return {
        "pending_publish": pending,
        "requires_human_approval": True
    }


def revise(state:PostState) ->PostState:
    """
    This node is to revise the post based on the user input
    """
    if not state.get("query"):
        return state
    

    prompt = f"""
    ROLE:
    You are an expert social media editor.

    TASK:
    Revise the existing post strictly according to the user's revision query.

    POST:
    {state["post"]}

    REVISION QUERY:
    {state["query"]}

    HARD RULES (must follow):
    - Preserve the original tone EXACTLY: {state["tone"]}
    - If the revision query asks to "focus on", "shift to", or "center on" a new scenario,
    treat it as a change in the core message
    - Otherwise, do NOT change the core message
    - Apply the revision query precisely and naturally
    - Do NOT add unrelated ideas
    - Output EXACTLY ONE line: only the revised post
    - No explanations, no quotes, no formatting
    - Maximum length: 240 characters
    """

    response = revisor_llm.invoke(prompt).content.strip()
    state["revision_count"] += 1
    return {"post" : response , "post_history" : [response] , "query":"" , "iteration" : 1, "revision_count" : state.get("revision_count" , 0) + 1}


def post_to_x_node(state: PostState) -> PostState:
    """
    This node is executed only after human approves.
    It calls post_to_x helper and writes result into state['publish_result'].
    """
    text = state.get("post", "")  # or use 'pending_publish' if you prefer
    result = post_to_x(text)
    state["publish_result"] = result
    # Mark published flag if successful
    state["published"] = result.get("ok", False)
    return state

def route_after_human(state: PostState) -> str:
    """
    Routes the workflow based on human action taken in prepare_for_human.
    """

    action = state.get("human_action", "")

    if action == "approve":
        return "__end__"

    if action == "draft":
        return "__end__"

    if action == "schedule":
        return "__end__"

    if action == "revision":
        max_revision = state.get("max_revision", 2)
        if state.get("revision_count", 0) < max_revision:
            return "revision"
        else:
            return "__end__"

    return "__end__"



graph = StateGraph(PostState)
graph.add_node("generate", generate_post)
graph.add_node("evaluate", evaluate_post)
graph.add_node("optimize", optimize_post)
graph.add_node("prepare_for_human", prepare_for_human)
graph.add_node("revise" , revise)

graph.add_edge(START, "generate")
graph.add_edge("generate", "evaluate")

# single conditional edges call (no duplicates)
graph.add_conditional_edges(
    "evaluate",
    route_evaluation,
    {"approved": "prepare_for_human", "needs_improvement": "optimize"}
)

graph.add_conditional_edges(
    "prepare_for_human",
    route_after_human,
    {"__end__" : END , "revision" : "revise" }
)

graph.add_edge("optimize", "evaluate")

workflow = graph.compile()

def generate_best_post(topic: str, tone: str = "casual", max_iteration: int = 5) -> PostState:
    initial_state: PostState = {
        "topic": topic,
        "tone": tone,
        "post": "",
        "evaluation": "needs_improvement",
        "feedback": "",
        "iteration": 1,
        "max_iteration": max_iteration,

        # histories
        "post_history": [],
        "feedback_history": [],
        "pending_publish": {},
        "requires_human_approval": False,
        "human_action": "", 
        "query": "",
        "revision_count": 0,
        "max_revision": 2,
    }

    final_state = workflow.invoke(initial_state)
    return final_state


def continue_after_human(state: PostState) -> PostState:
    """
    Continue the LangGraph workflow after human action
    (approve / draft / schedule / revision).
    """
    return workflow.invoke(state)