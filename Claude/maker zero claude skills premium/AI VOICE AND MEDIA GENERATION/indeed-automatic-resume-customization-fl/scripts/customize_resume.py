"""
customize_resume.py — GPT-4o resume customizer.

For each job description, rewrites the master resume to match the role.
Keeps work history (companies + dates) identical; rewrites everything else.
Auth: OPENAI_API_KEY env var
"""
import os, json
from openai import OpenAI

# Few-shot example baked into the original Make.com workflow (condensed for tokens)
FEW_SHOT_RESUME = """Max Davis
maxdavis.com • (233) 347-3103 • linkedin.com/max-davis • @maxdavis • github.com/maxdavis

**Security Engineer**

Passionate and seasoned Security Engineer with over 5 years of hands-on experience in information security operations and data protection/privacy.

**Work Experience**

**Data Engineer** — Next Generation (3/2022 - Present)
- Led development of a data lake; 50% increase in data accessibility.
- Developed data pipelines; 30% increase in data accuracy.

**Cloud Data Engineer** — Enigma Enterprises (3/2020 - 3/2022)
- ETL development, data cleaning, pipeline collaboration.

**Junior Data Engineer** — Thunderbolt Inc. (3/2019 - 3/2020)
- ETL support, data cleaning, pipeline collaboration.

**Education**
- Bachelor's degree in Information Technology"""

FEW_SHOT_JOB = """Data Loss Prevention (DLP) Analyst — autonomous driving vehicle company, Foster City CA (6-month contract, hybrid). Responsibilities: spearhead DLP initiatives, craft data collection/cleaning policies, analyze CrowdStrike + DLP for Zoom data, automate analysis. Requirements: 5yr DLP alert review, NIST CSF/RMF/SP 800-53 knowledge."""

FEW_SHOT_ANSWER = """# Max Davis
maxdavis.com • (233) 347-3103 • linkedin.com/max-davis • @maxdavis • github.com/maxdavis

## Data Loss Prevention (DLP) Analyst

Meticulous professional with 5+ years experience in DLP initiatives, security platform deployment, and data-centric analysis. Skilled in CrowdStrike, automation, and NIST frameworks.

## Work Experience

### Data Engineer — Next Generation (3/2022 - Present)
- Spearheaded DLP initiatives improving data security posture.
- Developed automated data pipelines to enhance quality and accessibility.

### Cloud Data Engineer — Enigma Enterprises (3/2020 - 3/2022)
- Collaborated to craft DLP policies; conducted cleaning and processing.

### Junior Data Engineer — Thunderbolt Inc. (3/2019 - 3/2020)
- Data protection protocols, cleaning, pipeline collaboration.

## Skills
- DLP alert review and platform configuration
- CrowdStrike, structured/unstructured data analysis
- NIST CSF, RMF, SP 800-53
- Automation and process improvement

## Education
- Associate's Degree in Computer Science"""

SYSTEM_PROMPT = "You're a helpful, intelligent writing assistant."

USER_INSTRUCTION = (
    "Below is a resume and a job post. Customize the resume to the job post. "
    "Keep the places worked the same, but modify everything else in the resume to match "
    "the job post's requested skills and qualifications. Write the new resume in Markdown (atx) format."
)


def customize(resume_text: str, job_description: str) -> str:
    """
    Returns a GPT-4o customized resume (markdown) for the given job description.
    """
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        raise EnvironmentError("OPENAI_API_KEY is not set.")

    client = OpenAI(api_key=api_key)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": USER_INSTRUCTION},
        {"role": "user", "content": f"---\n\nResume\n\n{FEW_SHOT_RESUME}\n\n---\n\nJob Post\n\n{FEW_SHOT_JOB}\n\n---"},
        {"role": "assistant", "content": FEW_SHOT_ANSWER},
        {"role": "user", "content": f"---\n\nResume\n\n{resume_text}\n\n---\n\nJob Post\n\n{job_description}\n\n---"},
    ]

    resp = client.chat.completions.create(
        model="gpt-4o",
        messages=messages,
        max_tokens=4096,
        temperature=0.7,
        top_p=1,
        n=1,
    )
    return resp.choices[0].message.content.strip()


if __name__ == "__main__":
    import argparse, sys

    parser = argparse.ArgumentParser(description="Customize a resume for a single job description")
    parser.add_argument("--resume", default="data/resume.md", help="Path to master resume (markdown)")
    parser.add_argument("--job", required=True, help="Job description text or path to .txt file")
    args = parser.parse_args()

    with open(args.resume, encoding="utf-8") as f:
        resume_text = f.read()

    if os.path.exists(args.job):
        with open(args.job, encoding="utf-8") as f:
            job_desc = f.read()
    else:
        job_desc = args.job

    result = customize(resume_text, job_desc)
    print(result)
