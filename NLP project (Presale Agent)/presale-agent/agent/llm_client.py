import os
import json
import re
import time
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

MISTRAL_API_KEY = os.getenv("LLM_API_KEY")
MISTRAL_BASE_URL = "https://api.mistral.ai/v1"
MISTRAL_MODEL = "mistral-small-latest"

llm_main = ChatOpenAI(
    api_key=MISTRAL_API_KEY,
    base_url=MISTRAL_BASE_URL,
    model=MISTRAL_MODEL,
    temperature=0.3,
)

llm_aux = ChatOpenAI(
    api_key=MISTRAL_API_KEY,
    base_url=MISTRAL_BASE_URL,
    model=MISTRAL_MODEL,
    temperature=0.2,
)

MAX_INPUT_CHARS = 24000


def load_prompt(filename: str) -> str:
    path = os.path.join(os.path.dirname(__file__), "prompts", filename)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def parse_json_response(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"```json\s*", "", text)
    text = re.sub(r"```\s*$", "", text)
    text = text.strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    raise ValueError(f"JSON не найден в ответе LLM: {text[:500]}")


def llm_invoke_with_retry(llm, messages, max_retries=5):
    for attempt in range(max_retries):
        try:
            return llm.invoke(messages)
        except Exception as e:
            if "429" in str(e) and attempt < max_retries - 1:
                time.sleep(10 * (attempt + 1))
                continue
            raise


def summarize_if_needed(text: str) -> str:
    if len(text) <= MAX_INPUT_CHARS:
        return text

    response = llm_invoke_with_retry(llm_aux, [
        SystemMessage(content=(
            "Ты ассистент. Твоя задача — сократить переписку, "
            "сохранив ВСЕ требования, сроки, бюджет, технологии и ограничения. "
            "Убери повторы, приветствия и общие фразы. "
            "Результат должен быть на русском языке."
        )),
        HumanMessage(content=(
            "Сократи текст ниже. Сохрани все ключевые требования и ограничения.\n\n"
            f"{text}"
        )),
    ])
    return response.content


def analyze_text(text: str) -> dict:
    text = summarize_if_needed(text)

    system = load_prompt("system_role.txt")
    prompt = load_prompt("analyze_prompt.txt").format(text=text)

    response = llm_invoke_with_retry(llm_main, [
        SystemMessage(content=system),
        HumanMessage(content=prompt),
    ])
    return parse_json_response(response.content)


def generate_questions(grey_zones: list[str]) -> list[str]:
    if not grey_zones:
        return []

    system = load_prompt("system_role.txt")
    prompt = load_prompt("clarify_prompt.txt").format(
        grey_zones="\n".join(f"- {z}" for z in grey_zones)
    )

    response = llm_invoke_with_retry(llm_aux, [
        SystemMessage(content=system),
        HumanMessage(content=prompt),
    ])

    try:
        data = parse_json_response(response.content)
        return data.get("questions", grey_zones[:5])
    except (ValueError, KeyError):
        return grey_zones[:5]


def generate_result(requirements: list, constraints: dict, context: str = "") -> dict:
    system = load_prompt("system_role.txt")
    prompt = load_prompt("generate_prompt.txt").format(
        requirements="\n".join(f"- {r}" for r in requirements),
        constraints=json.dumps(constraints, ensure_ascii=False, indent=2),
        context=context or "Дополнительного контекста нет",
    )

    response = llm_invoke_with_retry(llm_main, [
        SystemMessage(content=system),
        HumanMessage(content=prompt),
    ])
    return parse_json_response(response.content)