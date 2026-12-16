"""
generate_proposal.py
Calls GPT-4 to generate a structured proposal JSON from discovery call data.
Returns: {problemPitch, solutionPitch, title, platformList}

Maps to Make.com node 63 (openai-gpt-3:CreateCompletion, "Generate Proposal")
"""
import os, json
from openai import OpenAI

SYSTEM_PROMPT = "You're a helpful, intelligent sales assistant."

TASK_PROMPT = (
    "We're an operations agency that builds outreach systems, CRM systems, "
    "project management systems, no-code systems, and integrations.\n\n"
    "Below is a loose scope. Turn that scope into a high-quality proposal in JSON.\n\n"
    "Our clients are enterprise, so write in a spartan, no-frills tone that implies intelligence."
)

# Few-shot examples verbatim from source workflow
FEW_SHOT = [
    {
        "role": "user",
        "content": json.dumps({
            "businessDescription": "Flatiron Search Partners is an executive recruiting firm that specializes in high end technology clients.",
            "problem": "Right now they're managing all of their leads & projects in a massive Google Sheet. The key issues: their system is disorganized, incapable of scaling, and provides little in the way of accountability. Team members are manually updating fields, copying and pasting data, and there is no single source of truth.",
            "solution": "Migration to a dedicated CRM & project management solution like Monday.com, and a bespoke setup that includes a CRM board to handle new leads, alongside a PM board to handle new and ongoing projects. The creation of new records, and various administrative tasks alongside them, will be handled using both built in Monday automations and third party tools. I'll also create a process library of SOPs to improve operations more generally.",
            "tools": "Monday.com: CRM/PM platform. Make.com: third party automation tool. Typeform: data entry with good user experience."
        })
    },
    {
        "role": "assistant",
        "content": json.dumps({
            "problemPitch": "1. You're using systems that don't scale\n\nCurrently, your team spends a ridiculous amount of time manually updating fields in a Google Sheet. This is resource-intensive, inefficient, and tedious—it's easy for a small mistake to cascade into a large one, and this has happened multiple times. Perhaps more importantly, there's no accountability, so when said problems inevitably arise, it's impossible to trace it back to its root and solve it.\n\n2. You're doing (and paying) too much\n\nGoogle Sheets is free. But the impact on your business has been costly. Given the archaic nature of your current setup, specific daily tasks are difficult to operationalize—leading to a large chunk of your employee/contractor costs going to admin tasks that are easily automatable.\n\n3. You're missing a ton of functionality\n\nGoogle Sheets is primarily textual, and misses the rich functionality afforded by more intentional CRMs. For instance, you can't assign owners to records, or automatically notify team members when something needs to happen (instead, everyone has to be online all the time \"just in case\"), or take advantage of more effective views to represent data flow.",
            "solutionPitch": "1. First, I'll migrate & build you a scalable system:\n\nI'll help you migrate to Monday.com, a dedicated CRM and project management platform. This will address many of the scalability issues inherent to Google Sheets—your team will be able to assign owners to records, receive notifications on important tasks, and communicate with eachother in a public, accountable way.\n\nIn addition, I'll build bespoke automations (both in Monday and using a third party tool, Make.com) to eliminate the need for manual record creation and related administrative functions. This will improve cycle time, better the quality of life of your staff, and decrease the likelihood of a costly error.\n\n2. Then, I'll help you improve cost efficiency:\n\nNext, we'll operationalize your procedures, add them to a library of SOPs, and begin scoping automated solutions to improve the effectiveness of each task. Much of the knowledge in your company currently exists in conversation or hidden direct messages and threads—turning this into a central, accessible knowledge base will streamline new hire onboarding, significantly improve margins on tasks, and make your team much more flexible.",
            "title": "Streamlining Flatiron Search Partners & Migrating to Monday",
            "platformList": "Monday.com, Make.com, Typeform"
        })
    },
    {
        "role": "user",
        "content": json.dumps({
            "businessDescription": "Memphis Home Buyers is a residential real estate company that buys (and then flips) homes with recorded payment troubles in the Memphis area.",
            "problem": "They have a list of over 50K contacts with homes they could be pitching to but they're not reaching out at all. A simple email campaign would suffice, but all they're doing is calling, and although calling yields higher conversion rates than emails, it's also much more time and resource-intensive. They're generating a small fraction of the revenue they could have been if they ran an omnichannel campaign and used email to qualify. Very underoptimized.",
            "solution": "Using a dedicated cold email tool like Instantly to manage a thousand or more outbound emails per day, along with a standardized set of operating procedures for a salesperson to qualify over email. If the lead is qualified, they'll be passed over to their closing team, which will give the lead a call and make a purchase offer within 24hrs. This will multiply their earnings.",
            "tools": "Instantly.ai: cold email tool. Make.com: third party automation tool."
        })
    },
    {
        "role": "assistant",
        "content": json.dumps({
            "problemPitch": "1. Your current outreach system doesn't scale\n\nRight now, your team is manually cold-calling each lead in your database. This is time-intensive (it takes perhaps ten to twenty seconds, minimum, to reach out to each lead) and costly (because you're paying your salespeople per hour to drive you results). While it does work occasionally, this is not a scalable system. A better one would involve omnichannel communication, automatic qualification, and much faster outreach.",
            "solutionPitch": "1. First, I'll migrate you to Instantly.ai, a high-volume cold email tool\n\nI'll migrate all of your contacts to Instantly.ai, the best performing cold email tool on the market. We'll use a cold email campaign to qualify each lead, and make an offer so good that most of your prospects can't help but respond to (i.e we're willing to send them an all-cash offer within 24hrs).\n\n2. Then, I'll build you a set of standard operating sales procedures\n\nBy tiering your outreach system into two steps—email first, and then a call—we'll significantly improve efficiency and total revenue. As you scale, you'll need a centralized set of documents and operating procedures to let you hire new email staff (setters) and phone operators (closers)—so I'll build one for you. This will let anybody in your team swap roles as needed, and drastically reduce onboarding time, which will be sufficient infrastructure to scale past 7-figures into 10M/yr and beyond.",
            "title": "Scalable Omnichannel Sales System for Memphis Home Buyers",
            "platformList": "Instantly.ai, Make.com"
        })
    },
]


def generate_proposal(business_description: str, problem: str, solution: str, tools: str) -> dict:
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

    user_input = json.dumps({
        "businessDescription": business_description,
        "problem": problem,
        "solution": solution,
        "tools": tools,
    })

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": TASK_PROMPT},
        *FEW_SHOT,
        {"role": "user", "content": user_input},
    ]

    response = client.chat.completions.create(
        model="gpt-4o",  # gpt-4-0613 is deprecated; gpt-4o is the current equivalent
        messages=messages,
        temperature=1,
    )

    raw = response.choices[0].message.content.strip()
    # Strip markdown fences if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return json.loads(raw)


if __name__ == "__main__":
    import sys
    result = generate_proposal(
        business_description=sys.argv[1] if len(sys.argv) > 1 else "Test co",
        problem=sys.argv[2] if len(sys.argv) > 2 else "Test problem",
        solution=sys.argv[3] if len(sys.argv) > 3 else "Test solution",
        tools=sys.argv[4] if len(sys.argv) > 4 else "Make.com",
    )
    print(json.dumps(result, indent=2))
