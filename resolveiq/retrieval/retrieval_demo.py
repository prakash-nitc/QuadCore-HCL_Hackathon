"""Live retrieval smoke test / demo (no mocks): real MiniLM, real ChromaDB, real SQLite.

Owner: Prakash.

Run (after generate_dataset -> seed -> index_builder):
    python -m resolveiq.retrieval.retrieval_demo

Shows, for six scenarios, the retrieved ticket IDs, similarity scores, evidence groups,
evidence indicators and duplicate decisions. Tickets are written fresh for the demo
(they are not dev/test examples). created_at is pinned near the dataset reference time
so the 72 h duplicate window is reproducible.
"""

from __future__ import annotations

from datetime import timedelta

from resolveiq.core.schemas import AccessContext, Environment, Role, TicketInput
from resolveiq.data.generate_dataset import REFERENCE_TIME
from resolveiq.data.ticket_preprocessor import preprocess_ticket
from resolveiq.retrieval.duplicate_detector import detect_duplicates
from resolveiq.retrieval.evidence_assessor import assess_evidence
from resolveiq.retrieval.similarity_search import retrieve_open_tickets, retrieve_resolved_tickets

OWNER = "Prakash"
ANALYST = AccessContext(role=Role.ANALYST, authenticated=True)
SECURITY = AccessContext(role=Role.SECURITY_ANALYST, authenticated=True)
AT = REFERENCE_TIME + timedelta(hours=1)


def _ticket(title, description, service=None, env=None, symptoms=None) -> TicketInput:
    return TicketInput(title=title, description=description, affected_service=service,
                       environment=Environment(env) if env else None, symptoms=symptoms or [], created_at=AT)


SCENARIOS: list[tuple[str, TicketInput, AccessContext]] = [
    ("1. Known recurring incident",
     _ticket("Account locked again after password change",
             "My Windows account keeps getting locked a few minutes after the helpdesk unlocks it. "
             "I changed my password yesterday and my phone keeps asking for the email password.",
             "Windows Login", "End-user device"), ANALYST),
    ("2. Paraphrased historical incident",
     _ticket("Remote access program never finishes linking up",
             "Since my notebook rebooted with new updates, the tool I use to reach the office network from home "
             "just keeps trying and then quits. Ordinary websites open fine.", "VPN", "End-user device"), ANALYST),
    ("3a. Similar symptoms - one device",
     _ticket("Security warning on HR Portal only on my laptop",
             "My browser says 'your connection is not private' for the HR Portal and other secure sites. "
             "My colleagues can open them. The clock on my laptop shows the wrong year.",
             "Laptop", "End-user device"), ANALYST),
    ("3b. Similar symptoms - everyone (different root cause)",
     _ticket("HR Portal shows 'connection not private' for all staff",
             "Since this morning every employee in Finance and HR gets 'your connection is not private' when "
             "opening the HR Portal, in all browsers.", "HR Portal", "Production"), ANALYST),
    ("4. Potential duplicate of an open incident",
     _ticket("Team cannot send any email",
             "Nobody in our department can send emails, everything stays in the Outbox since early morning. "
             "Others on the floor report the same.", "Outlook", "Production"), ANALYST),
    ("5. Unfamiliar incident",
     _ticket("Training room smart whiteboard ignores pen input",
             "The interactive whiteboard in training room 4 no longer registers the stylus after the "
             "projector was replaced; touch with a finger works.", "Other", "End-user device"), ANALYST),
    ("6a. Restricted evidence - analyst",
     _ticket("Entered my password on a fake login page",
             "I clicked a link in an email that looked like it came from IT and typed my username and password "
             "into the page before I realised it was suspicious.", "Outlook", "End-user device"), ANALYST),
    ("6b. Restricted evidence - security analyst",
     _ticket("Entered my password on a fake login page",
             "I clicked a link in an email that looked like it came from IT and typed my username and password "
             "into the page before I realised it was suspicious.", "Outlook", "End-user device"), SECURITY),
]


def run_scenario(name: str, ticket: TicketInput, access: AccessContext) -> dict:
    pre = preprocess_ticket(ticket)
    resolved = retrieve_resolved_tickets(pre, access)
    evidence = assess_evidence(resolved)
    duplicates = detect_duplicates(pre, retrieve_open_tickets(pre, access))
    print(f"\n=== {name}  [{access.role.value}]")
    print(f"ticket: {ticket.title!r} | completeness={pre.completeness.value}")
    print("top resolved matches:")
    for m in resolved.matches[:5]:
        t = m.ticket
        print(f"  #{m.rank} {t.ticket_id} sim={m.similarity:.3f} {t.sensitivity.value:<10} "
              f"{t.subcategory:<24} {t.root_cause_code}")
    print(f"evidence: sufficient={evidence.sufficient} strength={evidence.strength.value} "
          f"agreement={evidence.agreement.value} dominant={evidence.dominant_root_cause_code} "
          f"recurrence={evidence.recurrence_count} evidence_ids={[e.ticket.ticket_id for e in evidence.evidence]}")
    for g in evidence.groups:
        print(f"  group {g.root_cause_code}: share={g.share:.2f} tickets={g.ticket_ids}")
    for reason in evidence.reasons:
        print(f"  - {reason}")
    if duplicates:
        for d in duplicates:
            print(f"POTENTIAL DUPLICATE: {d.ticket_id} ({d.status.value}) sim={d.similarity:.3f} "
                  f"{d.hours_apart:.1f} h apart - {d.title}")
    else:
        print("duplicates: none")
    restricted = sum(m.ticket.sensitivity.value == "Restricted" for m in resolved.matches)
    print(f"restricted tickets returned: {restricted}")
    return {"evidence": evidence, "duplicates": duplicates, "retrieval": resolved}


def main() -> None:
    for name, ticket, access in SCENARIOS:
        run_scenario(name, ticket, access)


if __name__ == "__main__":
    main()
