from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class EvalSample:
    question: str
    reference_answer: str
    expected_sources: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


DEFAULT_EVAL_DATASET: list[EvalSample] = [
    EvalSample(
        question="What is our company remote work policy?",
        reference_answer="Employees may work remotely according to the company remote work policy guidelines.",
        expected_sources=["company_remote_work_policy.md"],
    ),
    EvalSample(
        question="What are the key changes in the API v3 migration guide?",
        reference_answer="The API v3 migration guide details endpoint updates, authentication, and breaking changes.",
        expected_sources=["api_v3_migration_guide.md"],
    ),
    EvalSample(
        question="Describe the architecture of Project Orion.",
        reference_answer="Project Orion architecture outlines the system components, services, and data flow.",
        expected_sources=["project_orion_architecture.md"],
    ),
]
