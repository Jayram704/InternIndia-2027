"""Shared, conservative skill-term extraction for resumes and job posts."""

from __future__ import annotations

import re

SKILL_TERMS: tuple[str, ...] = (
    "Amazon Web Services",
    "C++",
    "C#",
    "CSS",
    "Django",
    "Docker",
    "Express",
    "Figma",
    "Flask",
    "Git",
    "HTML",
    "Java",
    "JavaScript",
    "Kubernetes",
    "Linux",
    "Machine Learning",
    "MongoDB",
    "Node.js",
    "NumPy",
    "Pandas",
    "PostgreSQL",
    "Power BI",
    "Python",
    "React",
    "React Native",
    "Redis",
    "REST API",
    "SQL",
    "Scikit-learn",
    "Spark",
    "Spring",
    "Tableau",
    "TensorFlow",
    "TypeScript",
    "Excel",
    "Kotlin",
    "Swift",
    "Go",
    "Rust",
    "Ruby",
    "PHP",
    "C",
    "F#",
    "MATLAB",
    "Azure",
    "GCP",
    "Firebase",
    "GraphQL",
    "Next.js",
    "Vue",
    "Angular",
    "Svelte",
    "Jest",
    "pytest",
    "Selenium",
    "Playwright",
    "HTML5",
    "CSS3",
    "Microservices",
    "Agile",
)


def extract_skill_terms(text: str) -> tuple[str, ...]:
    """Return only catalogued skills explicitly present in text."""
    found: list[tuple[int, int, str]] = []
    for skill in SKILL_TERMS:
        match = re.search(
            rf"(?<![A-Za-z0-9]){re.escape(skill)}(?![A-Za-z0-9])",
            text,
            flags=re.IGNORECASE,
        )
        if match:
            found.append((match.start(), -len(skill), skill))
    return tuple(item[2] for item in sorted(found))


def parse_skill_lines(text: str) -> tuple[str, ...]:
    """Split user-reviewed skills while preserving their entered wording."""
    seen: set[str] = set()
    skills: list[str] = []
    for item in re.split(r"[,;\n]", text):
        skill = item.strip().lstrip("-*• ").strip()
        normalized = skill.casefold()
        if skill and normalized not in seen:
            seen.add(normalized)
            skills.append(skill)
    return tuple(skills)
