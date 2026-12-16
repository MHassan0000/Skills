"""
generate_mermaid.py
Replicates the "Generate Mermaid Code" sub-workflow.

Input:  job_description (str)
Output: Mermaid flowchart string (starts with "graph TD;" — no fences).

Env vars required:
  OPENAI_API_KEY
"""

import os
from openai import OpenAI

SYSTEM_PROMPT = "You are a helpful, intelligent Mermaid.js code writer."

USER_TEMPLATE = """\
Your task is to take as input an Upwork job description and return as output a Mermaid diagram that I can visualize using a subsequent Mermaid.js tool.

Output your results in plaintext using Mermaid code formatting. Don't output anything but the Mermaid diagram code.

Here's an example of what your output should look like:

graph TD;
    A-->B;
    A-->C;
    B-->D;
    C-->D;

Rules:
- You only output flowcharts. Nothing else. No sequence diagrams, no Gantt charts—only flowcharts.
- Do not output any accessory formatting information, like ```mermaid.
- Your first character should be g.

Job description:
{job_description}
"""


def generate(job_description: str, model: str = "gpt-4o-mini") -> str:
    """Returns raw Mermaid code string."""
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": USER_TEMPLATE.format(job_description=job_description)},
        ],
    )
    return response.choices[0].message.content.strip()


if __name__ == "__main__":
    import sys
    jd = sys.argv[1] if len(sys.argv) > 1 else "Build me an n8n workflow that scrapes leads and sends emails."
    print(generate(jd))
