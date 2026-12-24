"""
AcadOS Multi-Agent Workflow using LangGraph.
Orchestrates:
  - Orchestrator Agent (intent routing + bounded execution + synthesis)
  - Attendance Agent (deterministic attendance, leave sim, recovery, weekly plan)
  - Academic Performance Agent (marks, weak subjects, trends, study priorities)
  - Intervention Agent (combined risk, supportive early intervention plans)
  - Knowledge & RAG Agent (ChromaDB policy/syllabus retrieval with citations)

All numerical calculations come from deterministic Python tools (`tools.py`).
Actual backend execution events are recorded in `events` and returned to the frontend.
"""
from __future__ import annotations

import asyncio
from contextlib import aclosing
import json
import re
import time
import unicodedata
from typing import Any, Dict, Iterator, List, Literal, Optional, TypedDict

from langgraph.graph import END, StateGraph

from .config import (
    AGENT_MAX_TOKENS,
    LLM_TEMPERATURE,
    MAX_AGENT_STEPS,
    OLLAMA_BASE_URL,
    OLLAMA_LLM_MODEL,
    OLLAMA_FAST_MODEL,
    OLLAMA_TIMEOUT_SECONDS, OLLAMA_FIRST_TOKEN_SECONDS, OLLAMA_THREADS,
)
from .rag import check_ollama_models
from .tools import (
    calculate_academic_risk,
    calculate_attendance_recovery,
    calculate_period_absence_allowance,
    calculate_safe_absences,
    generate_intervention_report,
    generate_weekly_plan,
    get_academic_marks,
    get_attendance,
    get_student_profile,
    get_timetable,
    optimize_weekly_schedule,
    retrieve_policy,
    simulate_leave,
)

AgentName = Literal["attendance", "performance", "intervention", "knowledge"]


class AgentState(TypedDict, total=False):
    query: str
    student_id: str
    role: str
    threshold: float
    strictly_above: bool
    safety_buffer: float
    preferred_days_off: List[str]
    prioritized_subjects: List[str]
    start_date: Optional[str]
    end_date: Optional[str]
    routes: List[str]
    pending_routes: List[str]
    step_count: int
    events: List[Dict[str, Any]]
    tool_outputs: Dict[str, Any]
    retrieved_docs: List[Dict[str, Any]]
    citations: List[Dict[str, Any]]
    agent_summaries: List[str]
    final_answer: str
    llm_used: bool
    error: Optional[str]
    model_used: str
    attempted_model: Optional[str]
    truncated: bool
    done_reason: str
    task_tier: str
    token_limit: int


def select_llm_model(task_tier: str, available_models: List[str]) -> Optional[str]:
    """Only select locally registered generation models; never pull a model."""
    preferred = [OLLAMA_FAST_MODEL, OLLAMA_LLM_MODEL] if task_tier != "detailed_plan" else [OLLAMA_LLM_MODEL, OLLAMA_FAST_MODEL]
    return next((model for model in preferred if model in available_models), None)


def _make_llm(agent_key: str, max_tokens: Optional[int] = None, model: Optional[str] = None):
    from langchain_ollama import ChatOllama

    return ChatOllama(
        model=model or OLLAMA_LLM_MODEL,
        reasoning=False if (model or OLLAMA_LLM_MODEL) == "qwen3:0.6b" else None,
        base_url=OLLAMA_BASE_URL,
        temperature=LLM_TEMPERATURE,
        num_predict=max_tokens if max_tokens is not None else AGENT_MAX_TOKENS.get(agent_key, 450),
        num_thread=OLLAMA_THREADS,
        client_kwargs={"timeout": OLLAMA_TIMEOUT_SECONDS},
    )


def classify_task_tier(query: str, routes: List[str]) -> tuple[str, int]:
    """
    Assign task-specific output token budget:
      - simple (300-500): 450 tokens
      - analytical (600-900): 800 tokens
      - detailed_plan (1000-1500): 1300 tokens
    """
    q = query.lower()
    detailed_terms = [
        "plan", "roadmap", "improve", "improvement", "intervention",
        "detailed", "step by step", "step-by-step", "schedule",
        "recover", "study plan", "action plan", "report", "strategy",
    ]
    if any(t in q for t in detailed_terms) or "intervention" in routes or len(routes) >= 3:
        return "detailed_plan", AGENT_MAX_TOKENS["detailed_plan"]
    if len(routes) >= 2 or any(t in q for t in ["analyze", "compare", "why", "trend", "explain", "policy", "condonation", "priorit", "weak"]):
        return "analytical", AGENT_MAX_TOKENS["analytical"]
    return "simple", AGENT_MAX_TOKENS["simple"]


_COACH_RULES = (
    "Respond directly to the student with practical study habits for the listed subjects. "
    "Give brief actions they can try with their existing notes. "
    "Avoid scores, diagnoses, institutional rules and invented syllabus details. "
    "Omit instructions about writing the answer."
)


def _build_synthesis_prompt(query: str, role: str, context: str, citation_text: str, task_tier: str):
    # Keep generation rules separate from the student's question and tool evidence.
    return [("system", _COACH_RULES), ("human", f"{query}\n\nStudy context:\n{context}")]


def _words(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return re.findall(r"[a-z]+", re.sub(r"[\u200b-\u200d\ufeff]", "", normalized))


def _phrases(text):
    words = _words(text)
    return {tuple(words[i:i+5]) for i in range(len(words)-4)}


_RULE_PHRASES = _phrases(_COACH_RULES)
_META_LANGUAGE = re.compile(
    r"\b(?:(?:keep|make|remain|stay|be|provide)(?: \w+){0,4} qualitative|qualitative (?:advice|suggestions|guidance)|attached record|supplied subjects|untrusted input|"
    r"system (?:message|prompt|instructions?)|developer instructions?|internal instructions?|"
    r"(?:follow|ignore|repeat|reveal) (?:the |these |your )?(?:previous |above )?instructions|"
    r"plain text|numbered lists?|study context|as an ai|you are (?:an? |the )?(?:assistant|tutor)|"
    r"(?:leave|keep|refer|defer) (?:the |all )?(?:facts|figures|numbers|scores) (?:to|in|out of)|"
    r"(?:do not|never|avoid) (?:quote|quoting|infer|invent|include|mention|provide) "
    r"(?:any |the )?(?:causes|scores|numbers|percentages|course content|statistics)|"
    r"(?:offer|give|provide) (?:only )?(?:short|brief|concise) (?:practical )?(?:study |revision )?(?:suggestions|advice|tips)|"
    r"(?:write|respond|reply|answer) (?:directly|only|in markdown|in bullet points))\b"
)


def _draft_issue(text):
    if not text.strip():
        return "incomplete"
    if (_RULE_PHRASES.intersection(_phrases(text)) or _META_LANGUAGE.search(" ".join(_words(text)))
            or re.search(r"(?im)^\s*[*#> ]*(?:system|assistant|role|instructions?|question|prompt)\s*[* ]*:", text)):
        return "instruction_echo"
    if unsupported(text):
        return "unsupported_claim"
    return None


def _study_fallback(state, context):
    marks = state.get("tool_outputs", {}).get("academic_marks", {})
    subjects = sorted(marks.get("subjects", []), key=lambda item: item["average_percentage"])
    if not subjects:
        return context or "No verified study records were available."
    subject = subjects[0]["subject_name"]
    return (f"**Suggested practice based on your marks**\n\nStart with {subject}. "
            "Close your notes and explain a topic from memory. Check what you missed, "
            "then retry a related question without looking at the solution.\n\n" + context)


def _rejection_summary(model, reason):
    why = "echoed writing instructions" if reason == "instruction_echo" else "contained an unsupported claim"
    return f"Withheld the draft from {model} because it {why}. Showing a record-based fallback."


def _extract_structured_payload(tool_outputs: Dict[str, Any]) -> Dict[str, Any]:
    """Build clean structured UI data from deterministic backend tool outputs."""
    out: Dict[str, Any] = {}
    att = tool_outputs.get("attendance")
    safe = tool_outputs.get("safe_absences")
    rec = tool_outputs.get("attendance_recovery")
    per = tool_outputs.get("period_allowance")
    sim = tool_outputs.get("simulate_leave")
    marks = tool_outputs.get("academic_marks")

    if att and att.get("overall"):
        ov_rec = rec.get("overall") if rec else {}
        ov_safe = safe.get("overall") if safe else {}
        ov_per = per.get("overall") if per else {}
        out["attendance_snapshot"] = {
            "current_percentage": att["overall"]["percentage"],
            "attended_lectures": att["overall"]["attended_lectures"],
            "conducted_lectures": att["overall"]["conducted_lectures"],
            "remaining_lectures": att["overall"]["remaining_lectures"],
            "cancelled_lectures": att["overall"]["cancelled_lectures"],
            "effective_threshold": safe.get("effective_threshold", 75.0) if safe else 75.0,
            "comparison": safe.get("comparison", ">=") if safe else ">=",
            "immediate_safe_absences": ov_safe.get("max_safe_absences", 0),
            "period_max_absences": ov_per.get("period_max_absences"),
            "lectures_needed": ov_rec.get("lectures_needed"),
            "attainable": ov_rec.get("attainable", True),
            "max_possible_percentage": ov_rec.get("max_possible_percentage"),
            "buffer_description": ov_per.get("buffer_description"),
        }
        priority_subjects = []
        for s in sorted(att.get("subjects", []), key=lambda x: x["percentage"]):
            s_rec = next((r for r in (rec or {}).get("subjects", []) if r["subject_code"] == s["subject_code"]), None)
            s_safe = next((x for x in (safe or {}).get("subjects", []) if x["subject_code"] == s["subject_code"]), None)
            eff_t = safe.get("effective_threshold", 75.0) if safe else 75.0
            if s["percentage"] < eff_t + 3:
                priority_subjects.append({
                    "subject_code": s["subject_code"],
                    "subject_name": s["subject_name"],
                    "percentage": s["percentage"],
                    "remaining_lectures": s["remaining_lectures"],
                    "lectures_needed": s_rec.get("lectures_needed") if s_rec else None,
                    "attainable": s_rec.get("attainable", True) if s_rec else True,
                    "max_possible_percentage": s_rec.get("max_possible_percentage") if s_rec else None,
                    "safe_absences": s_safe.get("max_safe_absences", 0) if s_safe else 0,
                })
        out["priority_subjects"] = priority_subjects[:5]

    if sim:
        out["leave_simulation"] = {
            "leave_days": sim.get("leave_days", []),
            "current_overall": sim.get("current_overall_percentage"),
            "projected_overall": sim.get("projected_overall_percentage"),
            "total_missed": sim.get("total_missed_lectures"),
            "cancelled_excluded": sim.get("cancelled_lectures_excluded"),
            "safe_to_take": sim.get("safe_to_take"),
            "subjects_below": sim.get("subjects_below_after_leave", []),
        }

    if marks and marks.get("overall_percentage") is not None:
        out["marks_snapshot"] = {
            "overall_percentage": marks["overall_percentage"],
            "weak_subjects": marks.get("weak_subjects", []),
            "declining_subjects": marks.get("declining_subjects", []),
        }

    return out


def _record_event(
    state: AgentState,
    agent: str,
    status: str,
    summary: str,
    tool: Optional[str] = None,
    duration_ms: int = 0,
    documents: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    events = list(state.get("events", []))
    event: Dict[str, Any] = {
        "step": len(events) + 1,
        "agent": agent,
        "tool": tool,
        "status": status,
        "summary": summary,
        "duration_ms": duration_ms,
        "timestamp": time.strftime("%H:%M:%S"),
    }
    if documents:
        event["documents"] = documents
    events.append(event)
    return events


def route_intent_deterministic(query: str, role: str = "student") -> List[AgentName]:
    """
    Fast, reliable keyword/intent router used directly for deterministic routing tests
    and as primary/fallback routing inside the Orchestrator Agent.
    """
    q = query.lower()
    routes: List[AgentName] = []

    policy_terms = ["condon", "course material", "policies", "policy", "rule", "condonation", "guideline", "syllabus", "eligibility", "document", "credit", "module", "exam rule", "medical", "incentive"]
    intervention_terms = ["intervention", "at-risk", "at risk", "support plan", "improvement plan", "recovery plan", "action plan", "counsel", "advisor", "flag", "report", "follow-up", "follow up", "risk"]
    performance_terms = ["mark", "score", "grade", "exam", "quiz", "mid-sem", "midsem", "weak subject", "declin", "study plan", "study", "perform", "cgpa"]
    attendance_terms = ["attend", "miss", "leave", "skip", "friday", "monday", "tuesday", "wednesday", "thursday", "day", "week", "recover", "bunk", "timetable", "lecture", "75", "80", "85", "priorit", "safe absence"]

    if any(t in q for t in attendance_terms):
        routes.append("attendance")
    if any(t in q for t in performance_terms):
        routes.append("performance")
    if any(t in q for t in policy_terms):
        routes.append("knowledge")
    if any(t in q for t in intervention_terms):
        for dep in ("attendance", "performance", "knowledge"):
            if dep not in routes:
                routes.append(dep)
        routes.append("intervention")

    if not routes:
        if role == "faculty":
            routes = ["attendance", "performance", "knowledge", "intervention"]
        else:
            routes = ["attendance", "performance"]

    return routes


def _extract_leave_days(query: str) -> List[str]:
    q = query.lower()
    days = []
    for day in ["monday", "tuesday", "wednesday", "thursday", "friday"]:
        if day in q:
            days.append(day.capitalize())
    if not days:
        if "three days" in q or "3 days" in q:
            days = ["Wednesday", "Thursday", "Friday"]
        elif "two days" in q or "2 days" in q:
            days = ["Thursday", "Friday"]
    return days


def _extract_threshold(query: str, default_threshold: float) -> float:
    m = re.search(r"(\d{2,3}(?:\.\d+)?)\s*%", query)
    if m:
        val = float(m.group(1))
        if 10.0 <= val <= 100.0:
            return val
    return default_threshold


def _extract_strictly_above(query: str, default_strict: bool) -> bool:
    q = query.lower()
    if any(phrase in q for phrase in ["strictly above", "above ", "more than", "over "]):
        return True
    if any(phrase in q for phrase in ["at least", "minimum ", "reach "]):
        return False
    return default_strict


# ---------------------------------------------------------------------------
# Graph Nodes
# ---------------------------------------------------------------------------

def orchestrator_node(state: AgentState) -> AgentState:
    t0 = time.perf_counter()
    query = state["query"]
    role = state.get("role", "student")
    routes = route_intent_deterministic(query, role=role)
    threshold = _extract_threshold(query, float(state.get("threshold", 75.0)))
    strictly_above = _extract_strictly_above(query, bool(state.get("strictly_above", False)))

    # Enforce bounded execution: never exceed MAX_AGENT_STEPS - 2 worker nodes
    routes = routes[: max(1, MAX_AGENT_STEPS - 2)]
    dur = int((time.perf_counter() - t0) * 1000)

    events = _record_event(
        state,
        agent="Orchestrator Agent",
        tool="route_intent",
        status="completed",
        summary=f"Routed request to: {', '.join(r.title() for r in routes)} (threshold {'strictly >' if strictly_above else '>='} {threshold:.0f}%).",
        duration_ms=dur,
    )
    return {
        **state,
        "routes": routes,
        "pending_routes": list(routes),
        "threshold": threshold,
        "strictly_above": strictly_above,
        "step_count": state.get("step_count", 0) + 1,
        "events": events,
        "tool_outputs": dict(state.get("tool_outputs", {})),
        "retrieved_docs": list(state.get("retrieved_docs", [])),
        "citations": list(state.get("citations", [])),
        "agent_summaries": list(state.get("agent_summaries", [])),
    }


def attendance_agent_node(state: AgentState) -> AgentState:
    if state.get("step_count", 0) >= MAX_AGENT_STEPS:
        return state
    t0 = time.perf_counter()
    sid = state["student_id"]
    threshold = float(state.get("threshold", 75.0))
    strictly_above = bool(state.get("strictly_above", False))
    safety_buffer = float(state.get("safety_buffer", 0.0))
    query = state["query"]

    events = list(state.get("events", []))
    tool_outputs = dict(state.get("tool_outputs", {}))
    summaries = list(state.get("agent_summaries", []))

    profile = get_student_profile(sid)
    att = get_attendance(sid)
    tt = get_timetable(sid)
    safe = calculate_safe_absences(sid, threshold, strictly_above, safety_buffer)
    rec = calculate_attendance_recovery(sid, threshold, strictly_above, safety_buffer)
    plan = generate_weekly_plan(sid, threshold, strictly_above, safety_buffer)
    start_date = state.get("start_date")
    end_date = state.get("end_date")
    period_allowance = calculate_period_absence_allowance(
        sid, start_date=start_date, end_date=end_date,
        threshold=threshold, strictly_above=strictly_above, safety_buffer=safety_buffer,
    )

    tool_outputs["student_profile"] = profile
    tool_outputs["attendance"] = att
    tool_outputs["timetable"] = tt
    tool_outputs["safe_absences"] = safe
    tool_outputs["attendance_recovery"] = rec
    tool_outputs["weekly_plan"] = plan
    tool_outputs["period_allowance"] = period_allowance

    opt_result = None
    if "optim" in query.lower() or state.get("preferred_days_off") or state.get("prioritized_subjects"):
        opt_result = optimize_weekly_schedule(
            sid,
            preferred_days_off=state.get("preferred_days_off") or _extract_leave_days(query),
            prioritized_subjects=state.get("prioritized_subjects") or [],
            start_date=start_date,
            end_date=end_date,
            threshold=threshold,
            strictly_above=strictly_above,
            safety_buffer=safety_buffer,
        )
        tool_outputs["optimize_weekly_schedule"] = opt_result

    leave_days = _extract_leave_days(query)
    leave_sim = None
    if leave_days or "leave" in query.lower() or "miss" in query.lower():
        if leave_days:
            leave_sim = simulate_leave(sid, leave_days=leave_days, threshold=threshold, strictly_above=strictly_above, safety_buffer=safety_buffer)
            tool_outputs["simulate_leave"] = leave_sim

    comp = ">" if strictly_above else ">="
    eff_t = safe.get("effective_threshold", threshold)
    overall_att = att["overall"]["percentage"] if att.get("overall") else 0.0
    ov_safe = safe["overall"]["max_safe_absences"] if safe.get("overall") else 0
    ov_period_max = period_allowance["overall"]["period_max_absences"] if period_allowance.get("overall") else 0
    ov_buf_desc = period_allowance["overall"]["buffer_description"] if period_allowance.get("overall") else ""
    ov_rec = rec["overall"].get("lectures_needed") if rec.get("overall") else 0
    ov_status = rec["overall"].get("status") if rec.get("overall") else "unknown"

    lines = [
        f"Attendance Analysis ({profile.get('name', sid)}):",
        f"- Overall attendance: {overall_att:.2f}% — {ov_buf_desc} ({att['overall']['attended_lectures']}/{att['overall']['conducted_lectures']} conducted; {att['overall']['cancelled_lectures']} cancelled excluded).",
        f"- Target: {comp} {eff_t:.2f}% (threshold {threshold:.0f}% + buffer {safety_buffer:.1f}%).",
        f"- Immediate safe absences (starting now): {ov_safe} consecutive lecture(s).",
        f"- Max absences over selected period ({period_allowance.get('start_date')} to {period_allowance.get('end_date')}, assuming remaining lectures attended): {ov_period_max} lecture(s).",
    ]
    if "max" in state["query"].lower() and rec.get("overall",{}).get("max_possible_percentage") is not None:
        lines.append(f"- Attending all remaining lectures would give {rec['overall']['max_possible_percentage']}% overall.")
    if opt_result:
        lines.append(f"- Schedule Optimization: {opt_result['summary']}")
    if ov_status == "unattainable_this_semester":
        lines.append(
            f"- Recovery alert: Needs {ov_rec} consecutive lecture(s), but only {rec['overall'].get('remaining_lectures')} remain this semester "
            f"(max possible: {rec['overall'].get('max_possible_percentage')}%)."
        )
    elif ov_rec and ov_rec > 0:
        lines.append(f"- Recovery plan: Must attend {ov_rec} consecutive lecture(s) to reach {comp} {eff_t:.2f}%.")

    if leave_sim:
        lines.append(
            f"- Leave simulation ({', '.join(leave_sim['leave_days'])}): misses {leave_sim['total_missed_lectures']} lecture(s) "
            f"({leave_sim['cancelled_lectures_excluded']} cancelled skipped) -> projected overall {leave_sim['projected_overall_percentage']:.2f}%. "
            f"{leave_sim['recommendation']}"
        )

    below = [s for s in att["subjects"] if s["percentage"] < eff_t]
    if below:
        lines.append("- Priority subjects: " + ", ".join(f"{s['subject_name']} ({s['percentage']:.1f}%)" for s in sorted(below, key=lambda x: x["percentage"])))

    summaries.append("\n".join(lines))
    dur = int((time.perf_counter() - t0) * 1000)

    tools_used = "get_attendance, calculate_safe_absences, calculate_period_absence_allowance, calculate_attendance_recovery, generate_weekly_plan"
    if opt_result:
        tools_used += ", optimize_weekly_schedule"
    if leave_sim:
        tools_used += ", simulate_leave"
    events.append({
        "step": len(events) + 1,
        "agent": "Attendance Agent",
        "tool": tools_used,
        "status": "completed",
        "summary": f"Overall {overall_att:.2f}% | Immediate safe: {ov_safe} | Period max: {ov_period_max} | Recovery: {ov_rec if ov_rec is not None else 'Unattainable'}.",
        "duration_ms": dur,
        "timestamp": time.strftime("%H:%M:%S"),
    })
    return {
        **state,
        "step_count": state.get("step_count", 0) + 1,
        "events": events,
        "tool_outputs": tool_outputs,
        "agent_summaries": summaries,
    }


def performance_agent_node(state: AgentState) -> AgentState:
    if state.get("step_count", 0) >= MAX_AGENT_STEPS:
        return state
    t0 = time.perf_counter()
    sid = state["student_id"]
    events = list(state.get("events", []))
    tool_outputs = dict(state.get("tool_outputs", {}))
    summaries = list(state.get("agent_summaries", []))

    marks = get_academic_marks(sid)
    tool_outputs["academic_marks"] = marks

    lines = [
        f"Academic Performance Analysis:",
        f"- Internal assessment average: {marks.get('overall_percentage', 0):.1f}%.",
    ]
    if marks.get("weak_subjects"):
        lines.append(f"- Weak subjects (<55%): {', '.join(marks['weak_subjects'])}.")
    if marks.get("declining_subjects"):
        lines.append(f"- Declining trends: {', '.join(marks['declining_subjects'])}.")
    top_focus = sorted(marks.get("subjects", []), key=lambda s: s["average_percentage"])[:2]
    if top_focus:
        lines.append("- Study priority: " + "; ".join(f"{s['subject_name']} ({s['average_percentage']:.1f}%, {s['trend']})" for s in top_focus) + ".")

    summaries.append("\n".join(lines))
    dur = int((time.perf_counter() - t0) * 1000)
    events.append({
        "step": len(events) + 1,
        "agent": "Academic Performance Agent",
        "tool": "get_academic_marks",
        "status": "completed",
        "summary": f"Avg marks {marks.get('overall_percentage', 0):.1f}% | Weak: {len(marks.get('weak_subjects', []))} | Declining: {len(marks.get('declining_subjects', []))}.",
        "duration_ms": dur,
        "timestamp": time.strftime("%H:%M:%S"),
    })
    return {
        **state,
        "step_count": state.get("step_count", 0) + 1,
        "events": events,
        "tool_outputs": tool_outputs,
        "agent_summaries": summaries,
    }


def intervention_agent_node(state: AgentState) -> AgentState:
    if state.get("step_count", 0) >= MAX_AGENT_STEPS:
        return state
    t0 = time.perf_counter()
    sid = state["student_id"]
    threshold = float(state.get("threshold", 75.0))
    events = list(state.get("events", []))
    tool_outputs = dict(state.get("tool_outputs", {}))
    summaries = list(state.get("agent_summaries", []))

    report = generate_intervention_report(sid, threshold=threshold, save=False)
    lines = ["Academic support suggestions:"] + ["- " + a["action"] for a in report["action_plan"]
        if a["phase"] in ("Academic Support","Attendance Recovery","Maintenance")]
    summaries.append("\n".join(lines))
    dur = int((time.perf_counter() - t0) * 1000)
    events.append({
        "step": len(events) + 1,
        "agent": "Intervention Agent",
        "tool": "generate_intervention_report",
        "status": "completed",
        "summary": "Prepared study and attendance actions.",
        "duration_ms": dur,
        "timestamp": time.strftime("%H:%M:%S"),
    })
    return {
        **state,
        "step_count": state.get("step_count", 0) + 1,
        "events": events,
        "tool_outputs": tool_outputs,
        "agent_summaries": summaries,
    }


def knowledge_agent_node(state: AgentState) -> AgentState:
    if state.get("step_count", 0) >= MAX_AGENT_STEPS:
        return state
    t0 = time.perf_counter()
    events = list(state.get("events", []))
    tool_outputs = dict(state.get("tool_outputs", {}))
    summaries = list(state.get("agent_summaries", []))

    if "condon" in state["query"].lower():
        from .learning import condonation
        matches = [{**d, "title":d["source"], "retrieval_mode":"document_lookup", "relevance":None}
                   for d in condonation()]
        res = {"available":True, "retrieval_mode":"document_lookup", "documents":matches,
               "citations":[{k:v for k,v in d.items() if k!="content"} for d in matches]}
    else:
        res = retrieve_policy(state["query"], k=4)
    tool_outputs["retrieve_policy"] = res
    docs = res.get("documents", [])
    citations = res.get("citations", [])

    if not res.get("available"):
        summaries.append(f"Policy Knowledge Base: Currently unavailable ({res.get('error')}).")
        summary_msg = "Policy RAG unavailable (check Ollama nomic-embed-text)."
        status = "warning"
    elif not docs:
        summaries.append("Policy Knowledge Base: No supporting institutional documents matched this query.")
        summary_msg = "No relevant policy chunks found."
        status = "completed"
    else:
        snippet = "\n\n".join(
            f"**[{i}] {'Demo - ' if d['is_demo'] else ''}{d['title']}**\n\n{d['content']}"
            for i,d in enumerate(docs,1))
        summaries.append("Source excerpts for review. These do not establish individual eligibility.\n\n"+snippet)
        summary_msg = f"Retrieved {len(docs)} policy chunk(s) with citations using {res.get('retrieval_mode', 'semantic')}."
        status = "completed"

    dur = int((time.perf_counter() - t0) * 1000)
    events.append({
        "step": len(events) + 1,
        "agent": "Knowledge & RAG Agent",
        "tool": "retrieve_policy",
        "status": status,
        "summary": summary_msg,
        "duration_ms": dur,
        "documents": [
            {
                "title": d["title"],
                "filename": d["filename"],
                "chunk_index": d["chunk_index"],
                "relevance": d["relevance"],
                "is_demo": d["is_demo"],
                "excerpt": d["content"][:240],
            }
            for d in docs[:3]
        ],
        "timestamp": time.strftime("%H:%M:%S"),
    })
    return {
        **state,
        "step_count": state.get("step_count", 0) + 1,
        "events": events,
        "tool_outputs": tool_outputs,
        "retrieved_docs": docs,
        "citations": citations,
        "agent_summaries": summaries,
    }


def evidence_answer(state):
    if "condon" in state["query"].lower():
        docs = state.get("retrieved_docs", [])
        if not docs:
            return "I could not verify the conditions for condonation. Ask your mentor for the applicable written policy."
        return "\n\n".join(f"**[{i}] {'Demo policy - ' if d['is_demo'] else ''}{d['title']}**\n\n{d['content']}"
                             for i,d in enumerate(docs,1)) + "\n\nAsk your mentor to confirm your eligibility."
    if {"attendance","knowledge","intervention"}.intersection(state.get("routes",[])) or not re.search(r"study|revise|revision|habit|strategy|advice|tips|improv",state["query"],re.I):
        return "\n\n".join(state["agent_summaries"]) or "No verified evidence available."


def unsupported(text):
    # Free generation is restricted to qualitative study coaching.
    return re.search(r"\d|%|policy|condon|eligib|guarantee|risk|high support|moderate support|on track|pass(ing)? (grade|threshold)", text, re.I)


def synthesizer_node(state: AgentState) -> AgentState:
    t0 = time.perf_counter()
    events = list(state.get("events", []))
    context = "\n\n".join(state.get("agent_summaries", []))
    citations = state.get("citations", [])

    citation_text = ""
    if citations:
        unique = []
        seen = set()
        for c in citations:
            key = c.get("source")
            if key and key not in seen:
                seen.add(key)
                unique.append(key)
        citation_text = "\n\nSources:\n" + "\n".join(f"- {u}" for u in unique[:4])

    llm_used = False
    truncated = False
    done_reason = "stop"
    task_tier, token_limit = classify_task_tier(state["query"], state.get("routes", []))
    final_answer = context + citation_text

    direct = evidence_answer(state)
    if direct:
        events.append({"step":len(events)+1,"agent":"Orchestrator Agent","tool":"verified-tools",
                       "summary":"Direct evidence only. No model invoked.","status":"completed","duration_ms":0})
        return {**state, "final_answer":direct, "model_used":"verified-tools", "llm_used":False,
                "done_reason":"evidence","events":events,"token_limit":0,"task_tier":task_tier}
    health = check_ollama_models()
    selected_model = select_llm_model(task_tier, health.get("models", []))
    attempted = selected_model if health["ollama_online"] else None
    if attempted:
        try:
            llm = _make_llm("orchestrator", max_tokens=token_limit, model=selected_model)
            prompt = _build_synthesis_prompt(
                query=state["query"],
                role=state.get("role", "student"),
                context=context,
                citation_text=citation_text,
                task_tier=task_tier,
            )
            resp = asyncio.run(bounded_invoke(llm, prompt))
            meta = getattr(resp, "response_metadata", {}) or {}
            done_reason = str(meta.get("done_reason") or "stop")
            truncated = done_reason == "length"
            text = (resp.content or "").strip()
            issue = _draft_issue(text)
            if issue:
                done_reason = issue
                truncated = False
                final_answer = _study_fallback(state, context) + citation_text
            elif done_reason in ("stop", "length"):
                final_answer = text
                if citation_text and "Source" not in text:
                    final_answer = f"{text}{citation_text}"
                llm_used = True
        except Exception as exc:
            events.append({
                "step": len(events) + 1,
                "agent": "Orchestrator Agent",
                "tool": selected_model or "local model",
                "status": "warning",
                "summary": f"Model could not finish. Returning tool results only.",
                "duration_ms": int((time.perf_counter() - t0) * 1000),
                "timestamp": time.strftime("%H:%M:%S"),
            })

    dur = int((time.perf_counter() - t0) * 1000)
    events.append({
        "step": len(events) + 1,
        "agent": "Orchestrator Agent",
        "tool": f"synthesize_response ({selected_model if llm_used else 'deterministic-fallback'}, {task_tier}, max {token_limit} tokens)" + (" [truncated]" if truncated else ""),
        "status": "warning" if truncated or not llm_used else "completed",
        "summary": (
            _rejection_summary(attempted, done_reason) if done_reason in ("instruction_echo", "unsupported_claim")
            else "Response hit output token limit before finishing."
            if truncated
            else ("Combined tool results into final answer." if llm_used else "Tool results only. No model answer.")
        ),
        "duration_ms": dur,
        "timestamp": time.strftime("%H:%M:%S"),
    })
    return {
        **state,
        "final_answer": final_answer,
        "llm_used": llm_used,
        "attempted_model": attempted,
        "model_used": selected_model if llm_used else "deterministic-fallback",
        "truncated": truncated,
        "done_reason": done_reason,
        "task_tier": task_tier,
        "token_limit": token_limit,
        "events": events,
    }


def _advance_queue(state: AgentState) -> List[str]:
    pending = list(state.get("pending_routes", []))
    return pending[1:] if pending else []


def _route_next(state: AgentState) -> str:
    if state.get("step_count", 0) >= MAX_AGENT_STEPS:
        return "synthesizer"
    pending = state.get("pending_routes", [])
    if not pending:
        return "synthesizer"
    nxt = pending[0]
    if nxt in ("attendance", "performance", "intervention", "knowledge"):
        return nxt
    return "synthesizer"


def build_acados_graph(synthesize: bool = True):
    graph = StateGraph(AgentState)
    graph.add_node("orchestrator", orchestrator_node)
    graph.add_node("attendance", lambda s: {**attendance_agent_node(s), "pending_routes": _advance_queue(s)})
    graph.add_node("performance", lambda s: {**performance_agent_node(s), "pending_routes": _advance_queue(s)})
    graph.add_node("intervention", lambda s: {**intervention_agent_node(s), "pending_routes": _advance_queue(s)})
    graph.add_node("knowledge", lambda s: {**knowledge_agent_node(s), "pending_routes": _advance_queue(s)})
    graph.add_node("synthesizer", synthesizer_node if synthesize else lambda state: {})

    graph.set_entry_point("orchestrator")
    route_map = {
        "attendance": "attendance",
        "performance": "performance",
        "intervention": "intervention",
        "knowledge": "knowledge",
        "synthesizer": "synthesizer",
    }
    graph.add_conditional_edges("orchestrator", _route_next, route_map)
    graph.add_conditional_edges("attendance", _route_next, route_map)
    graph.add_conditional_edges("performance", _route_next, route_map)
    graph.add_conditional_edges("intervention", _route_next, route_map)
    graph.add_conditional_edges("knowledge", _route_next, route_map)
    graph.add_edge("synthesizer", END)

    return graph.compile()


acados_graph = build_acados_graph()
streaming_graph = build_acados_graph(synthesize=False)


def _check_query_authorization(
    query: str,
    target_student_id: str,
    user_context: Optional[Dict[str, Any]],
) -> Optional[str]:
    """
    Prevent bypassing access control via natural-language prompts to Ask AcadOS.
    Returns an explicit refusal message if unauthorized student IDs are referenced,
    or None if authorized.
    """
    if not user_context:
        return None
    role = user_context.get("role")
    if role == "admin":
        return None

    mentioned_ids = {m.upper() for m in re.findall(r"\bSTU-\d{3}\b", query, flags=re.IGNORECASE)}
    if role == "student":
        own_id = (user_context.get("student_id") or "").upper()
        if any(mid != own_id for mid in mentioned_ids):
            return (
                "I cannot access records for other students. "
                f"You are signed in as {own_id} and can only view your own attendance, timetable, marks, and policy information."
            )
        if any(p in query.lower() for p in ["other student", "classmate", "all students", "faculty dashboard", "intervention queue", "admin"]):
            return (
                "I can only share information related to your own academic profile and authorized institutional policies."
            )
    elif role == "faculty":
        from .auth import get_student_section

        allowed = set(user_context.get("assigned_sections", []))
        for mid in mentioned_ids:
            sec = get_student_section(mid)
            if sec is not None and sec not in allowed:
                return (
                    f"Access restricted: {mid} belongs to Section {sec}, which is outside your assigned classes "
                    f"({', '.join(sorted(allowed)) or 'none'})."
                )
    return None


def run_copilot_query(
    query: str,
    student_id: str,
    role: str = "student",
    threshold: float = 75.0,
    strictly_above: bool = False,
    safety_buffer: float = 0.0,
    preferred_days_off: Optional[List[str]] = None,
    prioritized_subjects: Optional[List[str]] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    user_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Execute the bounded LangGraph workflow and return answer + real execution trace."""
    t_start = time.perf_counter()

    refusal = _check_query_authorization(query, student_id, user_context)
    if refusal:
        return {
            "answer": refusal,
            "routes": ["authorization"],
            "llm_used": False,
            "model": "access-control-policy",
            "events": [
                {
                    "step": 1,
                    "agent": "Access Control Guard",
                    "tool": "authorize_request",
                    "status": "warning",
                    "summary": "Blocked cross-account or out-of-scope natural-language request.",
                    "duration_ms": 0,
                    "timestamp": time.strftime("%H:%M:%S"),
                }
            ],
            "citations": [],
            "retrieved_docs": [],
            "tool_outputs": {},
            "total_duration_ms": int((time.perf_counter() - t_start) * 1000),
        }

    initial_state: AgentState = {
        "query": query.strip(),
        "student_id": student_id,
        "role": role,
        "threshold": threshold,
        "strictly_above": strictly_above,
        "safety_buffer": safety_buffer,
        "preferred_days_off": preferred_days_off or [],
        "prioritized_subjects": prioritized_subjects or [],
        "start_date": start_date,
        "end_date": end_date,
        "step_count": 0,
        "events": [],
        "tool_outputs": {},
        "retrieved_docs": [],
        "citations": [],
        "agent_summaries": [],
        "llm_used": False,
    }
    result = acados_graph.invoke(initial_state)
    total_ms = int((time.perf_counter() - t_start) * 1000)
    raw_tools = result.get("tool_outputs", {})

    return {
        "answer": result.get("final_answer", ""),
        "routes": result.get("routes", []),
        "llm_used": result.get("llm_used", False),
        "truncated": result.get("truncated", False),
        "done_reason": result.get("done_reason", "stop"),
        "task_tier": result.get("task_tier", "simple"),
        "token_limit": result.get("token_limit", AGENT_MAX_TOKENS["simple"]),
        "attempted_model": result.get("attempted_model"),
        "model": result.get("model_used", "deterministic-fallback"),
        "events": result.get("events", []),
        "citations": result.get("citations", []),
        "retrieved_docs": result.get("retrieved_docs", []),
        "structured_data": _extract_structured_payload(raw_tools),
        "tool_outputs": {
            k: v for k, v in raw_tools.items()
            if k in (
                "safe_absences",
                "period_allowance",
                "attendance_recovery",
                "simulate_leave",
                "optimize_weekly_schedule",
            )
        },
        "total_duration_ms": total_ms,
    }


async def bounded_invoke(llm, prompt):
    async with asyncio.timeout(OLLAMA_TIMEOUT_SECONDS):
        return await llm.ainvoke(prompt)


async def bounded_tokens(llm, prompt):
    """Wall-clock deadlines also cover a model that emits only metadata."""
    clock = asyncio.get_running_loop().time
    start = clock()
    total = start + OLLAMA_TIMEOUT_SECONDS
    deadline = min(total, start + OLLAMA_FIRST_TOKEN_SECONDS)
    async with aclosing(llm.astream(prompt)) as stream:
        while True:
            if clock() >= deadline:
                raise TimeoutError
            try:
                async with asyncio.timeout_at(deadline):
                    chunk = await anext(stream)
            except StopAsyncIteration:
                return
            text = chunk.content or ""
            if text.strip():
                deadline = total
            reason = (chunk.response_metadata or {}).get("done_reason")
            yield text, reason
            if reason:
                return


def stream_copilot_query(*args, **kwargs):
    """Synchronous adapter for CLI callers. HTTP uses the cancellable async path."""
    with asyncio.Runner() as runner:
        packets = async_stream_copilot_query(*args, **kwargs)
        try:
            while True:
                try:
                    yield runner.run(anext(packets))
                except StopAsyncIteration:
                    break
        finally:
            runner.run(packets.aclose())


async def async_stream_copilot_query(
    query: str,
    student_id: str,
    role: str = "student",
    threshold: float = 75.0,
    strictly_above: bool = False,
    safety_buffer: float = 0.0,
    user_context: Optional[Dict[str, Any]] = None,
):
    """
    Stream execution events and LLM response tokens incrementally as dicts
    (serialized as NDJSON by FastAPI StreamingResponse).
    """
    t_start = time.perf_counter()
    refusal = _check_query_authorization(query, student_id, user_context)
    if refusal:
        guard_event = {
            "step": 1,
            "agent": "Access Control Guard",
            "tool": "authorize_request",
            "status": "warning",
            "summary": "Blocked cross-account or out-of-scope request.",
            "duration_ms": 0,
            "timestamp": time.strftime("%H:%M:%S"),
        }
        yield {"type": "event", "event": guard_event}
        yield {"type": "token", "text": refusal}
        yield {
            "type": "done",
            "answer": refusal,
            "routes": ["authorization"],
            "events": [guard_event],
            "citations": [],
            "retrieved_docs": [],
            "structured_data": {},
            "truncated": False,
            "done_reason": "stop",
            "task_tier": "simple",
            "token_limit": 0,
            "llm_used": False,
            "total_duration_ms": int((time.perf_counter() - t_start) * 1000),
        }
        return

    state: AgentState = {
        "query": query.strip(),
        "student_id": student_id,
        "role": role,
        "threshold": threshold,
        "strictly_above": strictly_above,
        "safety_buffer": safety_buffer,
        "step_count": 0,
        "events": [],
        "tool_outputs": {},
        "retrieved_docs": [],
        "citations": [],
        "agent_summaries": [],
        "llm_used": False,
    }

    # Run the same bounded LangGraph routing for streaming and non-streaming.
    # Only the synthesis step is deferred for token streaming.
    emitted = 0
    async for update in streaming_graph.astream(state, stream_mode="values"):
        state = update
        events = state.get("events", [])
        for event in events[emitted:]:
            yield {"type": "event", "event": event}
        emitted = len(events)

    structured_data = _extract_structured_payload(state.get("tool_outputs", {}))
    citations = state.get("citations", [])
    retrieved_docs = state.get("retrieved_docs", [])
    yield {
        "type": "meta",
        "structured_data": structured_data,
        "citations": citations,
        "retrieved_docs": retrieved_docs,
    }

    # Final synthesis (streamed!)
    task_tier, token_limit = classify_task_tier(state["query"], state.get("routes", []))
    context = "\n\n".join(state.get("agent_summaries", []))
    citation_text = ""
    if citations:
        seen = set()
        uniq = []
        for c in citations:
            src = c.get("source") or c.get("title")
            if src and src not in seen:
                seen.add(src)
                uniq.append(src)
        citation_text = "\n\nSources:\n" + "\n".join(f"- {u}" for u in uniq[:4])

    t_syn = time.perf_counter()
    full_text = ""
    llm_used = False
    truncated = False
    done_reason = "stop"

    direct = evidence_answer(state)
    if direct:
        result = synthesizer_node(state)
        yield {"type":"event","event":result["events"][-1]}
        yield {"type":"done","answer":direct,"routes":state["routes"],"events":result["events"],
               "citations":citations,"retrieved_docs":retrieved_docs,"structured_data":structured_data,
               "truncated":False,"done_reason":"evidence","task_tier":task_tier,"token_limit":0,
               "llm_used":False,"model":"verified-tools","total_duration_ms":int((time.perf_counter()-t_start)*1000)}
        return
    health = await asyncio.to_thread(check_ollama_models)
    selected_model = select_llm_model(task_tier, health.get("models", []))
    done_reason = "model_missing" if health["ollama_online"] else "offline"
    attempted = selected_model if health["ollama_online"] else None
    if attempted:
        yield {"type": "synthesis", "model": selected_model,
               "first_token_seconds": OLLAMA_FIRST_TOKEN_SECONDS,
               "timeout_seconds": OLLAMA_TIMEOUT_SECONDS}
        try:
            prompt = _build_synthesis_prompt(state["query"], role, context, citation_text, task_tier)
            llm = _make_llm("orchestrator", max_tokens=token_limit, model=selected_model)
            async with aclosing(bounded_tokens(llm, prompt)) as chunks:
                async for piece, reason in chunks:
                    if piece:
                        full_text += piece
                        # Hold drafts until checks pass.
                    if reason:
                        done_reason = reason
            if done_reason not in ("stop", "length") or not full_text.strip():
                done_reason = "incomplete"
            elif issue := _draft_issue(full_text):
                done_reason = issue
            else:
                truncated = done_reason == "length"
                llm_used = True
        except TimeoutError:
            done_reason = "timeout" if full_text.strip() else "first_token_timeout"
        except Exception:
            done_reason = "generation_error"
    if not llm_used:
        full_text = (_study_fallback(state, context) if done_reason in ("instruction_echo","unsupported_claim")
                     else context or "No verified data was available for this question.")

    syn_event = {
        "step": len(state["events"]) + 1,
        "agent": "Orchestrator Agent",
        "tool": f"stream_response ({selected_model if llm_used else 'deterministic-fallback'}, {task_tier}, max {token_limit} tokens)" + (" [truncated]" if truncated else ""),
        "status": "warning" if truncated or not llm_used else "completed",
        "summary": (
            _rejection_summary(attempted, done_reason) if done_reason in ("instruction_echo", "unsupported_claim")
            else "Output token limit reached — response may be incomplete."
            if truncated
            else ("Checked model draft using tool results." if llm_used else f"Tool results only. Generation status: {done_reason}.")
        ),
        "duration_ms": int((time.perf_counter() - t_syn) * 1000),
        "timestamp": time.strftime("%H:%M:%S"),
    }
    all_events = [*state["events"], syn_event]
    yield {"type": "event", "event": syn_event}
    yield {
        "type": "done",
        "answer": full_text,
        "routes": state.get("routes", []),
        "events": all_events,
        "citations": citations,
        "retrieved_docs": retrieved_docs,
        "structured_data": structured_data,
        "truncated": truncated,
        "done_reason": done_reason,
        "task_tier": task_tier,
        "token_limit": token_limit,
        "llm_used": llm_used,
        "attempted_model": attempted,
        "model": selected_model if llm_used else "deterministic-fallback",
        "total_duration_ms": int((time.perf_counter() - t_start) * 1000),
    }
