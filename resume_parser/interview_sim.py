"""
AI Interview Simulator and company-specific preparation.

- One question at a time; the next question can be a follow-up on the last answer.
- Answers are scored with the existing answer_feedback (relevance, correctness,
  clarity, completeness, examples).
- The final report is computed from those scores in code, not invented by the AI.
- Without AI, questions come from a fixed bank and feedback is the basic heuristic.

Questions are practice material generated for the role; they are not a
prediction of what any company will ask.
"""

from resume_parser.ai_client import as_untrusted, ask_ai_for_json
from resume_parser.ai_validation import clean_text, clean_text_list
from resume_parser.career import FEEDBACK_CRITERIA, answer_feedback

KINDS = {
    "technical": "Technical",
    "hr": "HR",
    "dsa": "DSA (data structures and algorithms)",
    "project": "Project-based",
    "behavioral": "Behavioral",
    "company": "Company and role",
}

QUESTIONS_PER_SESSION = 5

BANK = {
    "technical": ["Explain the difference between a process and a thread.",
                  "What happens when you type a URL into a browser and press Enter?",
                  "What is the difference between SQL and NoSQL databases? When would you use each?",
                  "Explain REST APIs and the main HTTP methods.",
                  "What is indexing in a database and why does it make queries faster?"],
    "hr": ["Tell me about yourself.", "Why do you want to join this company?",
           "Where do you see yourself in five years?", "What are your strengths and weaknesses?",
           "Why should we hire you?"],
    "dsa": ["How would you find the second largest number in an array? What is the time complexity?",
            "Explain how a hash map works and its average lookup time.",
            "How do you detect a cycle in a linked list?",
            "What is the difference between BFS and DFS? Give a use for each.",
            "How would you reverse a string without using built-in functions?"],
    "project": ["Walk me through your best project from start to finish.",
                "What was the hardest technical problem in your project and how did you solve it?",
                "If you rebuilt your project today, what would you change and why?",
                "How did you test your project?", "How would your project handle ten times more users?"],
    "behavioral": ["Tell me about a time you worked in a team and there was a disagreement.",
                   "Describe a time you missed a deadline. What did you learn?",
                   "Tell me about a time you learned a new technology quickly.",
                   "Describe a situation where you took the lead.", "Tell me about a mistake you made and how you fixed it."],
}
BANK["company"] = BANK["technical"][:2] + BANK["project"][:2] + BANK["hr"][1:2]


def _context(kind, company, role, resume_text):
    return (f"Interview type: {KINDS.get(kind, kind)}\nTarget role: {clean_text(role, 200) or 'not given'}\n"
            f"Company: {clean_text(company, 200) or 'not given'}\n" + as_untrusted("resume", resume_text or "", 6000))


def next_question(kind, company, role, resume_text, history, use_ai=True):
    """
    history: [{"question", "answer", "scores"}...] of this session so far.
    Returns {"question", "category", "is_follow_up", "ai"}.
    """

    turn = len(history)
    fallback = {"question": BANK.get(kind, BANK["technical"])[turn % 5], "category": kind, "is_follow_up": False, "ai": False}

    if not use_ai:
        return fallback

    past = "\n".join(f"Q{i + 1}: {clean_text(h['question'], 300)}\nA{i + 1}: {clean_text(h.get('answer'), 600)}" for i, h in enumerate(history)) or "(none)"

    answer = ask_ai_for_json(
        "You are a fair technical interviewer for a fresher or junior candidate. Ask ONE question at a time. "
        "If the last answer was vague, incomplete or interesting, ask a short follow-up about it; otherwise move to a new topic. "
        "Never repeat a question. Return JSON {\"question\": \"\", \"is_follow_up\": true|false, \"topic\": \"\"}.",
        _context(kind, company, role, resume_text) + f"\nInterview so far:\n{past}\nAsk question {turn + 1} of {QUESTIONS_PER_SESSION}.",
        cache=False,
    )

    question = clean_text((answer or {}).get("question"), 400)

    if not question or any(question.lower() == h["question"].lower() for h in history):
        return fallback

    return {"question": question, "category": clean_text(answer.get("topic"), 40) or kind,
            "is_follow_up": bool(answer.get("is_follow_up")) and turn > 0, "ai": True}


def evaluate(question, answer, resume_text, role, use_ai=True):
    return answer_feedback(question, answer, resume_text, role or "", use_ai=use_ai)


def question_score(feedback):
    """Average of the criteria that were actually scored, or None."""
    values = [v for v in ((feedback or {}).get("scores") or {}).values() if isinstance(v, (int, float))]
    return round(sum(values) / len(values)) if values else None


def final_report(turns):
    """
    turns: [{"question", "category", "feedback": {"scores": {...}}}] answered turns.
    Averages and weak topics are computed here from the real scores.
    """

    scored = [t for t in turns if (t.get("feedback") or {}).get("scores")]

    if not scored:
        return {"answered": 0, "overall": None, "criteria": {}, "weak_topics": [], "practice": []}

    # A criterion can be None (e.g. correctness cannot be judged without AI): skip it, never count it as 0.
    criteria = {}
    for c in FEEDBACK_CRITERIA:
        values = [t["feedback"]["scores"].get(c) for t in scored]
        values = [v for v in values if isinstance(v, (int, float))]
        if values:
            criteria[c] = round(sum(values) / len(values))

    per_question = [question_score(t["feedback"]) for t in scored]
    scored = [t for t, s in zip(scored, per_question) if s is not None]
    per_question = [s for s in per_question if s is not None]

    if not scored:
        return {"answered": 0, "overall": None, "criteria": {}, "weak_topics": [], "practice": []}

    weak = [{"question": t["question"], "score": s} for t, s in zip(scored, per_question) if s < 60]

    advice = {
        "relevance": "Answer the exact question first, then add detail.",
        "correctness": "Revise the core concepts behind the questions you scored low on.",
        "clarity": "Use a simple structure: point, reason, example.",
        "completeness": "Cover the main parts of the question before finishing.",
        "examples": "Add a real example from your projects (the STAR method helps).",
    }
    practice = [advice[c] for c, v in sorted(criteria.items(), key=lambda kv: kv[1]) if v < 70][:3]

    return {"answered": len(scored), "overall": round(sum(per_question) / len(per_question)),
            "criteria": criteria, "weak_topics": weak, "practice": practice or ["Good work. Try a harder interview type next."]}


def company_prep(company, role, job_description="", requirements=None, use_ai=True):
    """
    Verified = only what the user's own job description says (extracted by the rule engine).
    Practice = AI-generated questions and topics, labelled as not verified.
    """

    verified = None

    if requirements:
        verified = {
            "required_skills": [m["name"] for m in requirements.get("mandatory_skills", [])],
            "preferred_skills": [m["name"] for m in requirements.get("preferred_skills", [])],
            "experience": (requirements.get("experience") or {}).get("text", ""),
            "education": requirements.get("education"),
        }

    practice = {"topics": [], "technical": [], "hr": [], "project": [], "plan": [], "ai": False}

    if use_ai:
        answer = ask_ai_for_json(
            "You help a fresher prepare for an interview. Generate PRACTICE material only. "
            "Do not state facts about the company's hiring process, salary or culture. "
            "Return JSON {\"topics\": [], \"technical\": [], \"hr\": [], \"project\": [], \"plan\": []} "
            "with 4-6 short items each; plan = ordered preparation steps.",
            f"Company: {clean_text(company, 200)}\nRole: {clean_text(role, 200)}\n"
            + (f"Verified requirements from the job description: {verified}\n" if verified else "")
            + (as_untrusted("job_description", job_description, 6000) if job_description else ""),
            cache=False,
        )
        if answer:
            practice = {k: clean_text_list(answer.get(k), 6, 300) for k in ("topics", "technical", "hr", "project", "plan")}
            practice["ai"] = True

    if not practice["ai"]:
        practice.update({"technical": BANK["technical"][:4], "hr": BANK["hr"][:4], "project": BANK["project"][:3],
                         "topics": (verified or {}).get("required_skills", [])[:6],
                         "plan": ["Revise the required skills listed above", "Prepare two project stories",
                                  "Practise HR answers aloud", "Run a mock interview in the simulator"]})

    return {"company": company, "role": role, "verified": verified, "practice": practice}
