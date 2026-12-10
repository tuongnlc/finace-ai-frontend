from __future__ import annotations

import ast
import math
import operator

from openai import OpenAI


def greeting(name: str = "bạn") -> str:
    """Return a friendly Vietnamese greeting."""
    return f"Xin chào {name}! Tôi có thể giúp gì cho bạn?"


def _evaluate_math(node: ast.AST):
    binary_operators = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
    }
    unary_operators = {
        ast.UAdd: operator.pos,
        ast.USub: operator.neg,
    }

    if isinstance(node, ast.Expression):
        return _evaluate_math(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in binary_operators:
        left = _evaluate_math(node.left)
        right = _evaluate_math(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("Số mũ tối đa là 100.")
        result = binary_operators[type(node.op)](left, right)
        if isinstance(result, float) and not math.isfinite(result):
            raise ValueError("Kết quả không hữu hạn.")
        return result
    if isinstance(node, ast.UnaryOp) and type(node.op) in unary_operators:
        return unary_operators[type(node.op)](_evaluate_math(node.operand))

    raise ValueError("Chỉ hỗ trợ phép toán số học cơ bản.")


def calculate(expression: str) -> str:
    """Evaluate a basic arithmetic expression without using eval()."""
    if len(expression) > 128:
        raise ValueError("Biểu thức quá dài.")
    result = _evaluate_math(ast.parse(expression, mode="eval"))
    return str(result)


def answer_other_question(
    *,
    client: OpenAI,
    model: str,
    question: str,
) -> str:
    """Answer a general question with the model, without invoking more tools."""
    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": "Trả lời câu hỏi bằng tiếng Việt, rõ ràng và ngắn gọn.",
            },
            {"role": "user", "content": question},
        ],
        max_tokens=1024,
    )
    content = response.choices[0].message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict) and part.get("type") == "text"
        )
    return ""


OPENAI_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "greeting",
            "description": "Dùng khi người dùng chào hỏi hoặc muốn được chào.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Tên người dùng nếu có.",
                    }
                },
                "required": [],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": "Tính một biểu thức số học cơ bản.",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "Biểu thức như 12 * (3 + 4).",
                    }
                },
                "required": ["expression"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "answer_other_question",
            "description": "Trả lời câu hỏi không phải chào hỏi hay tính toán.",
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {
                        "type": "string",
                        "description": "Câu hỏi cần trả lời.",
                    }
                },
                "required": ["question"],
                "additionalProperties": False,
            },
        },
    },
]
