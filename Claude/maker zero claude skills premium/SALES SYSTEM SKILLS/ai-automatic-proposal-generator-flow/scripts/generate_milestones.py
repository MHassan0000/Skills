"""
generate_milestones.py
Calls GPT-4 to generate 4 project milestones + timelines from solution + rough timetable.
Returns: {"milestone-1": ..., "timeline-1": ..., ..., "milestone-4": ..., "timeline-4": ...}

Maps to Make.com node 72 (openai-gpt-3:CreateCompletion, "Generate Milestones/Timelines")
"""
import os, json
from openai import OpenAI

SYSTEM_PROMPT = "You're a helpful, intelligent writing assistant."

TASK_PROMPT = (
    "Write 4 sophisticated-sounding milestones & associated timelines for a project proposal. "
    "Use the provided solution statement and rough timetable and the following JSON format.\n\n"
    '{"milestone-1":"milestone 1 description",\n'
    '"timeline-1" : "timeline 1 description",\n'
    '"milestone-2":"milestone 2 description",\n'
    '"timeline-2" : "timeline 2 description",\n'
    '"milestone-3":"milestone 3 description",\n'
    '"timeline-3" : "timeline 3 description",\n'
    '"milestone-4":"milestone 4 description",\n'
    '"timeline-4" : "timeline 4 description"}'
)

FEW_SHOT = [
    {
        "role": "user",
        "content": json.dumps({
            "solution": "A streamlined, Airtable-based system that lets your team leverage their human capital where it matters most: steering the ship. Your team will add industry search terms (i.e C++ developer) using a simple form, and it'll trigger an outreach workflow.\n\nThe workflow will automatically scrape LinkedIn for jobs that have been posted for that position or for people with that role, funnel that data into an enrichment & deliverability pipeline (DropContact, Neverbounce, etc), and begin a coordinated email outreach sequence to push interested candidates to Calendly.\n\nReply categorization will be done automatically by AI (GPT-4), and your team will only be alerted when a positive outcome is reached (i.e meeting booked), or if a situation arises that the system doesn't yet know how to deal with - in which case the situation would be added to the categorization system so it handles it effectively in the future.",
            "roughTimetable": "3 weeks"
        })
    },
    {
        "role": "assistant",
        "content": json.dumps({
            "milestone-1": "MVP & Outreach Process Flow",
            "timeline-1": "7-10 days",
            "milestone-2": "Platform Set Up (Airtable, Outreach, GPT-4)",
            "timeline-2": "5 days",
            "milestone-3": "Testing & Iteration",
            "timeline-3": "3 days",
            "milestone-4": "Process Documentation",
            "timeline-4": "1 day"
        })
    },
]


def generate_milestones(solution: str, rough_timetable: str) -> dict:
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

    user_input = json.dumps({
        "solution": solution,
        "roughTimetable": rough_timetable,
    })

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": TASK_PROMPT},
        *FEW_SHOT,
        {"role": "user", "content": user_input},
    ]

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=messages,
        temperature=1,
        max_tokens=300,
    )

    raw = response.choices[0].message.content.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return json.loads(raw)


if __name__ == "__main__":
    import sys
    result = generate_milestones(
        solution=sys.argv[1] if len(sys.argv) > 1 else "Build a CRM system",
        rough_timetable=sys.argv[2] if len(sys.argv) > 2 else "3 weeks",
    )
    print(json.dumps(result, indent=2))
