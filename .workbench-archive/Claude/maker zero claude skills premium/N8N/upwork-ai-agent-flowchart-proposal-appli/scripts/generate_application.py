"""
generate_application.py
Replicates the "Generate Application Copy" sub-workflow.

Input:  job_description (str), about_me (str)
Output: proposal text with $$$ as the placeholder for the Google Doc link.

Env vars required:
  OPENAI_API_KEY
"""

import os, json
from openai import OpenAI

SYSTEM_PROMPT = "You are a helpful, intelligent Upwork application writer."

USER_TEMPLATE = """\
I'm an automation specialist applying to jobs on freelance platforms.

Your task is to take as input an Upwork job description and return as output a customized proposal.

High-performing proposals are typically templated as follows:

```
Hi, I do {{thing}} all the time. Am so confident I'm the right fit for you that I just created a workflow diagram + a demo of your {{thing}} in no-code: $$$

About me: I'm a {{relevantJobDescription}} that has done {{coolRelevantThing}}. Of note, {{otherCoolTieIn}}.

Happy to do this for you anytime—just respond to this proposal (else I don't get a chat window).

Thank you!
```

Output your results in JSON using this format:

{{"proposal":"Your proposal"}}

Rules:
- $$$ is what we're using to replace links later on, so leave that untouched.
- Write in a casual, sparse, direct style. Don't be sycophantic or verbose.
- Use the about_me block below to personalize the proposal.

About me:
{about_me}

Job description:
{job_description}
"""


def generate(job_description: str, about_me: str, model: str = "gpt-4o-mini") -> str:
    """Returns the proposal text string."""
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    response = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": USER_TEMPLATE.format(
                about_me=about_me,
                job_description=job_description,
            )},
        ],
    )
    data = json.loads(response.choices[0].message.content)
    return data.get("proposal", "")


if __name__ == "__main__":
    import sys
    jd = sys.argv[1] if len(sys.argv) > 1 else "Build me an n8n workflow that scrapes leads and sends emails."
    about = "I build automation systems for businesses."
    print(generate(jd, about))
