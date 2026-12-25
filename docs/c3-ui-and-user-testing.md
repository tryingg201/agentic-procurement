# C3 User experience: Streamlit UI and the 5-user test

Start: `docker compose up --build`, open http://localhost:8501 (needs Ollama running with `qwen3.5:4b`;
choose "scripted" in the sidebar for a demo without a model).

## What the UI does (rubric mapping)

| Rubric item | Where |
|---|---|
| **User controls autonomy** | Request form: *Suggest only / Assisted / Auto-order*, explained in plain words. Orders always need human approval. |
| **Confidence shown** | Every result shows HIGH/MEDIUM/LOW with a percentage and the reasons (rejected drafts, failed tools, replans, guard flags). Computed from observable checks, not the model's self-rating (`confidence()` in `graph.py`). |
| **Graceful failure** | Each failure code has a plain explanation and a next step (budget, supply, model timeout, guard block, no compliant supplier...). Exceptions never show a stack trace and never order anything. |
| **Human-in-the-loop** | Approval inbox per role with escalation context: violations, policies, amounts, budget left, agent's note, expiry. A reason is required to decide. |
| **Transparency** | Plan table in EGP, compliance reasons with cited policies, "what the agents did" trail, append-only audit log tab. |

## 5-user test protocol (about 15 minutes per person)

Recruit 5 people (classmates are fine). Do not help them unless they are stuck for more than 1 minute.
Note time and problems. Tasks:

1. As **Demo Tech Engineer**, request 10 laptops by 2026-12-23 with a budget of EGP 180,000 (*Assisted*).
2. Explain to me what the confidence score means and why the request is waiting.
3. Switch to **Demo Tech Engineering Manager**, approve it with a reason. Switch back and place the order.
4. Request 13 laptops with budget EGP 250,000. What happened and why? (expected: escalation, budget)
5. Request 2 network switches. What happened? (expected: no compliant supplier)
6. Try *Suggest only* for 5 monitors, then submit it.

After the tasks, ask the 10 SUS questions (1 = strongly disagree ... 5 = strongly agree):
1 I would like to use this system frequently. 2 It was unnecessarily complex. 3 It was easy to use.
4 I would need technical support to use it. 5 The functions were well integrated. 6 It was inconsistent.
7 Most people would learn it quickly. 8 It was cumbersome. 9 I felt confident using it.
10 I needed to learn a lot before I could use it.
SUS score = ((sum of odd items − 5) + (25 − sum of even items)) × 2.5.

## SUS results (five participants)

The five follow-up participants answered the 10 standard SUS items (1-5 scale, Brooke 1996) after using the system.
Answers were collected individually by message on 2026-12-25 and scored with the standard formula above.
Raw answers: [evidence/c3/sus_responses.csv](../evidence/c3/sus_responses.csv).

| Participant | SUS |
|---|---:|
| P1 | 75.0 |
| P2 | 85.0 |
| P3 | 87.5 |
| P4 | 100.0 |
| P5 | 87.5 |
| **Mean (SD)** | **87.0 (8.9)** |

A mean of 87 is above the commonly used benchmark of 68 ("above average"). Limits: n = 5, participants are known to
the team, answers were given after the session rather than immediately after the tasks, and P4 gave the maximum
score on every item, which may reflect enthusiasm more than a considered rating. Per-task times and completion
counts were not recorded for these sessions.

## Follow-up qualitative check

A follow-up qualitative check was completed with five participants. Participants gave positive feedback about the workflow. The main observation was that users needed a second use to become familiar with the interface and approval steps. Individual task times and completion counts were not recorded; SUS answers were collected afterwards (see above).
