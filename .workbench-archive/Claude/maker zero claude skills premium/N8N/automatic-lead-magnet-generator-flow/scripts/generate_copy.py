"""
generate_copy.py
Calls the OpenAI Chat API (gpt-4) with the structured few-shot prompt from the
original Make.com flow and returns parsed lead magnet copy as a dict.

Usage:
    from generate_copy import generate_copy
    copy = generate_copy(topic="...", summary="...", company_name="...")
"""

import os, json
from openai import OpenAI

SYSTEM_PROMPT = "You are a helpful, intelligent writing assistant."

USER_INSTRUCTION = (
    "Using the following input, generate high quality copy for a lead magnet in JSON. "
    "Ensure the following variables are present every time:\n\n"
    "title, subheading, sectionTwoHeading, sectionThreeHeading, sectionFourHeading, "
    "sectionFiveHeading, sectionOneParagraph, sectionOneBulletOne, sectionOneBulletTwo, "
    "sectionTwoSubheadingOne, sectionTwoSubheadingTwo, sectionTwoParagraphOne, "
    "sectionTwoParagraphTwo, sectionThreeSubheadingOne, sectionThreeSubheadingTwo, "
    "sectionThreeSubheadingThree, sectionThreeParagraphOne, sectionThreeParagraphTwo, "
    "sectionThreeParagraphThree, sectionFourSubheadingOne, sectionFourSubheadingTwo, "
    "sectionFourSubheadingThree, sectionFourSubheadingFour, sectionFourParagraphOne, "
    "sectionFourParagraphTwo, sectionFourParagraphThree, sectionFourParagraphFour, "
    "sectionFiveSubheadingOne, sectionFiveSubheadingTwo, sectionFiveSubheadingThree, "
    "sectionFiveSubheadingFour, sectionFiveSubheadingFive, sectionFiveSubheadingSix, "
    "sectionFiveParagraphOne, sectionFiveParagraphTwo, sectionFiveParagraphThree, "
    "sectionFiveParagraphFour, sectionFiveParagraphFive, sectionFiveParagraphSix."
)

# Few-shot examples from the original Make flow (verbatim)
FEW_SHOT = [
    {
        "role": "user",
        "content": json.dumps({
            "topic": "How to price for graphic designers",
            "summary": "Basically graphic designers aren't pricing high enough and it's hurting them, I want to talk about strategies for improving that.",
            "yourCompanyName": "LeftClick"
        })
    },
    {
        "role": "assistant",
        "content": json.dumps({
            "title": "Mastering Your Worth: Pricing for Designers",
            "subheading": "A simple guide on elevating your earnings with expert pricing techniques.",
            "sectionOneHeading": "Most Graphic Designers Are Underpaid",
            "sectionTwoHeading": "Understanding Your Value",
            "sectionThreeHeading": "Strategic Pricing Models",
            "sectionFourHeading": "Navigating Negotiations",
            "sectionFiveHeading": "Profitability",
            "sectionOneParagraph": "Are you a graphic designer struggling to price your services appropriately? You're not alone. Many designers undervalue their work, which not only impacts earnings but also affects industry standards. At LeftClick, we believe in empowering designers to recognize their true worth and price their services accordingly. This guide will explore effective strategies to help you command the prices you deserve.",
            "sectionOneBulletOne": "You'll identify common pricing pitfalls and how to avoid them",
            "sectionOneBulletTwo": "We'll help you learn to communicate your value and justify your rates",
            "sectionTwoSubheadingOne": "The Cost of Undercharging",
            "sectionTwoSubheadingTwo": "Calculating Your Worth",
            "sectionTwoParagraphOne": "Underpricing can lead to burnout and financial instability. It not only undermines your skills but also sets a low benchmark for the industry.",
            "sectionTwoParagraphTwo": "Consider factors such as experience, specialization, market demand, and project complexity when setting your rates.",
            "sectionThreeSubheadingOne": "Tiered Pricing Structures",
            "sectionThreeSubheadingTwo": "Value-Based Pricing",
            "sectionThreeSubheadingThree": "Retainer Agreements",
            "sectionThreeParagraphOne": "Offering multiple pricing tiers can cater to a wider range of clients while maximizing earnings.",
            "sectionThreeParagraphTwo": "Align your pricing with the value you bring to a project, not just the time spent.",
            "sectionThreeParagraphThree": "Secure a steady income stream with retainer agreements.",
            "sectionFourSubheadingOne": "Preparation",
            "sectionFourSubheadingTwo": "Presentation",
            "sectionFourSubheadingThree": "Objections",
            "sectionFourSubheadingFour": "Seal the Deal",
            "sectionFourParagraphOne": "Before entering any negotiation, arm yourself with knowledge about the client and their industry.",
            "sectionFourParagraphTwo": "Clearly articulate the rationale behind your pricing.",
            "sectionFourParagraphThree": "Be ready to address concerns or objections professionally.",
            "sectionFourParagraphFour": "Confidence and clarity in your negotiation can lead to successful conclusions.",
            "sectionFiveSubheadingOne": "Review Pricing",
            "sectionFiveSubheadingTwo": "Upskill/Update",
            "sectionFiveSubheadingThree": "Testimonials",
            "sectionFiveSubheadingFour": "Relationships",
            "sectionFiveSubheadingFive": "Market Changes",
            "sectionFiveSubheadingSix": "Long-Term-ism",
            "sectionFiveParagraphOne": "Stay relevant and competitive by periodically reviewing and adjusting your pricing.",
            "sectionFiveParagraphTwo": "Invest in continuous learning and new technologies to enhance your offerings.",
            "sectionFiveParagraphThree": "Use positive feedback and successful project outcomes to validate your pricing structure.",
            "sectionFiveParagraphFour": "Foster trust and loyalty with clients by consistently delivering exceptional value.",
            "sectionFiveParagraphFive": "Be proactive about adapting to economic shifts and new industry standards.",
            "sectionFiveParagraphSix": "Understand that some projects aren't actually worth taking on after factoring in opportunity cost."
        })
    },
    {
        "role": "user",
        "content": json.dumps({
            "topic": "Why cold email isn't dead",
            "summary": "Everybody talks about how cold email is dead, but it isn't. With AI personalization now available it's actually much more profitable than ever.",
            "yourCompanyName": "Pacific Creative Group"
        })
    },
    {
        "role": "assistant",
        "content": json.dumps({
            "title": "Reviving the Power of Cold Email: Why It's Not Dead",
            "subheading": "Unlock the potential of modern cold emailing techniques to skyrocket your sales.",
            "sectionOneHeading": "Cold Email Isn't Dead",
            "sectionTwoHeading": "Debunking the Myth",
            "sectionThreeHeading": "Leveraging AI for Personalization",
            "sectionFourHeading": "Capitalizing on Market Opportunities",
            "sectionFiveHeading": "Crafting Winning Emails",
            "sectionOneParagraph": "It's a common belief that cold email has lost its effectiveness, but the truth is: cold email is more alive than ever.",
            "sectionOneBulletOne": "Understand why the myth of 'cold email is dead' persists and why it's incorrect",
            "sectionOneBulletTwo": "Discover how AI-driven personalization can transform your cold emailing strategy",
            "sectionTwoSubheadingOne": "The Myth and Reality",
            "sectionTwoSubheadingTwo": "Current Market Perception",
            "sectionTwoParagraphOne": "Many have prematurely declared the death of cold email due to increasing spam filters.",
            "sectionTwoParagraphTwo": "With many businesses pulling back, a unique opportunity emerges for those who do it right.",
            "sectionThreeSubheadingOne": "AI and Personalization",
            "sectionThreeSubheadingTwo": "Segmentation and Targeting",
            "sectionThreeSubheadingThree": "Predictive Analytics",
            "sectionThreeParagraphOne": "AI technology enables unprecedented levels of email personalization.",
            "sectionThreeParagraphTwo": "Effective segmentation uses AI to identify the most promising prospects.",
            "sectionThreeParagraphThree": "Predictive analytics can forecast the best times to send emails.",
            "sectionFourSubheadingOne": "Fill the Void",
            "sectionFourSubheadingTwo": "First Mover",
            "sectionFourSubheadingThree": "Keep Tabs on Growth",
            "sectionFourSubheadingFour": "Cost-Effectiveness",
            "sectionFourParagraphOne": "The misconception that cold email is obsolete creates a perfect market void.",
            "sectionFourParagraphTwo": "Organizations that adopt AI-enhanced cold emailing now can establish dominance.",
            "sectionFourParagraphThree": "AI is evolving rapidly; build infrastructure with tomorrow's models in mind.",
            "sectionFourParagraphFour": "Pound for pound, there is still no more cost effective marketing method than cold email.",
            "sectionFiveSubheadingOne": "Content Strategy",
            "sectionFiveSubheadingTwo": "Optimization",
            "sectionFiveSubheadingThree": "Testing/Iteration",
            "sectionFiveSubheadingFour": "Customizing",
            "sectionFiveSubheadingFive": "Stay Informed",
            "sectionFiveSubheadingSix": "Test Fit",
            "sectionFiveParagraphOne": "Craft emails that speak directly to the reader's needs.",
            "sectionFiveParagraphTwo": "Use proven templates as a starting point, then optimize based on data.",
            "sectionFiveParagraphThree": "Continuously test different aspects of your emails.",
            "sectionFiveParagraphFour": "Scrape UGC sources like LinkedIn and customize with less commonly used variables.",
            "sectionFiveParagraphFive": "Read industry-leading copywriting books and keep developing your skills.",
            "sectionFiveParagraphSix": "Cold email may not make sense for everyone; test fit before scaling."
        })
    },
]


def generate_copy(topic: str, summary: str, company_name: str) -> dict:
    """Call OpenAI and return the parsed lead magnet JSON."""
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": USER_INSTRUCTION},
        *FEW_SHOT,
        {
            "role": "user",
            "content": json.dumps({
                "topic": topic,
                "summary": summary,
                "yourCompanyName": company_name
            })
        }
    ]

    response = client.chat.completions.create(
        model="gpt-4",
        messages=messages,
        max_tokens=4096,
        temperature=0.7,
        n=1,
    )

    raw = response.choices[0].message.content.strip()
    # Strip markdown code fences if present
    if raw.startswith("```"):
        raw = raw.split("```", 2)[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.rsplit("```", 1)[0]

    return json.loads(raw)


if __name__ == "__main__":
    import sys
    topic = sys.argv[1] if len(sys.argv) > 1 else "How to get more clients as a freelancer"
    summary = sys.argv[2] if len(sys.argv) > 2 else "Freelancers struggle with client acquisition. Focus on referrals, outreach, and positioning."
    company = sys.argv[3] if len(sys.argv) > 3 else "Acme Agency"
    result = generate_copy(topic, summary, company)
    print(json.dumps(result, indent=2))
