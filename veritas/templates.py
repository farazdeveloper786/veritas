TEMPLATES = {
    "Research Report": {
        "hint": "background, how it works, key data and statistics, benefits, problems and risks, "
                "real-world case studies, current trends, future outlook",
        "summary": "Executive Summary", "conclusion": "Conclusion",
    },
    "Academic Assignment": {
        "hint": "introduction, background and definitions, main concepts, analysis and discussion, "
                "advantages and limitations, examples and case studies, challenges, future scope",
        "summary": "Abstract", "conclusion": "Conclusion",
    },
    "Business Report": {
        "hint": "overview, market landscape, key data and metrics, opportunities, risks and "
                "challenges, case studies, competitive view, recommendations",
        "summary": "Executive Summary", "conclusion": "Recommendations and Conclusion",
    },
}
PAPER_TEMPLATE = "Research Paper (Sir's Format)"

# Fixed outline from the teacher's instructions. Abstract is written LAST, keywords come from the
# title, and "8. References" is built automatically from the sources the writers actually used.
PAPER_SECTIONS = [
    {"title": "1. Introduction", "structure": ['1.1 Background', '1.2 Problem Statement and Motivation', '1.3 Objectives and Contributions', '1.4 Organization of the Paper'], "query": "overview background",
     "guide": "Cover background and importance of the topic, motivation, the problem being studied, "
              "objectives and contributions. End with one short paragraph on how the paper is organized."},
    {"title": "2. Literature Review", "structure": ['2.1 Overview of Existing Work', '2.2 Comparison of Approaches', '2.3 Research Gap'], "query": "literature review related work",
     "guide": "Compare related studies found in SOURCES, grouped by theme. Say what each did and found, "
              "then finish with the research gap this paper addresses."},
    {"title": "3. Proposed Model / Problem Formulation", "structure": ['3.1 Problem Statement', '3.2 Problem Description and Assumptions', '3.3 Proposed Model'], "query": "problem formulation framework model",
     "guide": "State the problem clearly (problem statement and description): inputs, outputs, assumptions "
              "and constraints. Then present the proposed model or framework as a DESIGN PROPOSAL, in "
              "numbered steps or components. Do not claim it is already proven."},
    {"title": "4. Research Methodology", "structure": ['4.1 Research Design', '4.2 Data and Tools', '4.3 Evaluation Metrics', '4.4 Limitations'], "query": "research methodology methods evaluation",
     "guide": "Describe the research design, data sources, tools, steps followed and the evaluation "
              "metrics. Mention limitations of the method."},
    {"title": "5. Implementation", "structure": ['5.1 System Architecture', '5.2 Technologies and Tools', '5.3 Implementation Steps'], "query": "implementation architecture tools technologies",
     "guide": "Explain how the proposed model is built: architecture, technologies, pipeline and modules. "
              "Describe the design only. Do not claim it was run or measured. Where the student must add "
              "real details, write: [Insert your own implementation details here]."},
    {"title": "6. Results & Discussion", "structure": ['6.1 Reported Findings', '6.2 Discussion'], "query": "results performance findings",
     "guide": "Report only results that appear in SOURCES, with their source numbers. NEVER invent the "
              "authors' own experimental numbers; write [Insert your own results here] and say what "
              "should be measured. Then discuss what the findings mean and compare with the literature."},
    {"title": "7. Conclusion", "structure": ['7.1 Summary of Contributions', '7.2 Limitations and Future Work'], "query": "conclusion future work limitations",
     "guide": "Summarize the contribution and main findings, state limitations, and suggest future work. "
              "Add no new facts or numbers."},
]
PAPER_BY_TITLE = {s["title"]: s for s in PAPER_SECTIONS}

TEMPLATES[PAPER_TEMPLATE] = {
    "hint": "introduction, literature review, problem formulation, research methodology, "
            "implementation, results and discussion, conclusion",
    "summary": "Abstract", "conclusion": "Conclusion", "paper": True,
}

MODEL_PRESETS = {
    "gemini-3.6-flash": "Balanced speed and quality (recommended). 1M context, up to 64K output.",
    "gemini-3.5-flash-lite": "Fastest and lightest on quota. 1M context, up to 64K output.",
    "gemini-3.8-flash": "Best Flash quality, slower. 1M context, up to 64K output.",
    "gemini-4-argon": "Flagship model, best writing quality. 1M context, up to 64K output per call. "
                      "Check that your key has access and quota.",
    "gemini-3.1-flash-lite": "Stable lite model, good backup. 1M context.",
}
INTEGRITY_NOTE = (
    "Academic integrity: this report is an AI-assisted draft. Claims marked with a source number "
    "come from the retrieved web results; everything else is generated analysis. Open every source, "
    "confirm the facts and publication details, and cite the original works yourself. Follow your "
    "institution's policy on AI assistance and disclose its use where required."
)
