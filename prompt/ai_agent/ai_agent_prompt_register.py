from helper.prompt.prompt_register import PromptRegister

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from helper.prompt.prompt_register import PromptRegister

from query_understand_prompt import query_understand_prompt
from final_answer_prompt import final_answer_prompt

prompt_register = PromptRegister()

prompt_register.register_prompt(
    prompt_name="finance_agent_2026.finance_agent_2026_prompt.query_understand",
    prompt_template=query_understand_prompt,
    enable=False,
)

prompt_register.register_prompt(
    prompt_name="finance_agent_2026.finance_agent_2026_prompt.final_answer",
    prompt_template=final_answer_prompt,
    enable=True,
)

