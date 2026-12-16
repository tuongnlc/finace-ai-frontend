"""Kiểm tra version mới nhất của prompt trên MLflow Prompt Registry.

Chạy: .venv/bin/python test_call_prompt.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dotenv import load_dotenv
from mlflow.tracking.client import MlflowClient

from helper.prompt.prompt_register import PromptRegister

load_dotenv()

PROMPT_NAME = "finance_agent_2026.finance_agent_2026_prompt.query_understand"


def get_latest_version(prompt_name: str):
    """Trả về PromptVersion mới nhất (số version lớn nhất) của prompt."""
    client = MlflowClient()
    versions = client.search_prompt_versions(prompt_name)
    if not versions:
        raise RuntimeError(f"Chưa có version nào cho prompt '{prompt_name}'.")
    return max(versions, key=lambda v: int(v.version))


def main() -> None:
    latest = get_latest_version(PROMPT_NAME)

    print(f"Prompt: {PROMPT_NAME}")
    print(f"Version mới nhất: {latest.version}")
    print(f"Aliases: {latest.aliases}")
    print(f"Commit message: {latest.commit_message}")
    print("-" * 80)
    print("Nội dung template (chưa render):")
    print(latest.template)
    print("-" * 80)

    # Đối chiếu với cách tải prompt qua PromptRegister (theo version / alias).
    register = PromptRegister()
    by_version = register.load_prompt_template(PROMPT_NAME, version=latest.version)
    print(f"Load lại theo version {latest.version}: OK (type={type(by_version).__name__})")


if __name__ == "__main__":
    main()
