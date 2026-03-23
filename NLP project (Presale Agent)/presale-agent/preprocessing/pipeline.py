from __future__ import annotations

import base64
import io
import re
from collections import Counter
from typing import Iterable

from .schemas import Attachment, Entities, Message, PreprocessingResult

try:
    import fitz  # type: ignore
except Exception:  # pragma: no cover
    fitz = None

try:
    from docx import Document  # type: ignore
except Exception:  # pragma: no cover
    Document = None


class PreprocessingError(Exception):
    pass


MAX_AGENT_CHARS = 22000
DEFAULT_TOKEN_LIMIT = 5000

TECH_CANONICAL = {
    "python": "Python",
    "django": "Django",
    "flask": "Flask",
    "fastapi": "FastAPI",
    "react": "React",
    "react native": "React Native",
    "next.js": "Next.js",
    "nextjs": "Next.js",
    "vue": "Vue",
    "nuxt": "Nuxt",
    "node": "Node.js",
    "node.js": "Node.js",
    "nestjs": "NestJS",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "postgresql": "PostgreSQL",
    "postgres": "PostgreSQL",
    "mysql": "MySQL",
    "mongodb": "MongoDB",
    "redis": "Redis",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "figma": "Figma",
    "photoshop": "Photoshop",
    "illustrator": "Illustrator",
    "unity": "Unity",
    "unreal": "Unreal Engine",
    "flutter": "Flutter",
    "swift": "Swift",
    "kotlin": "Kotlin",
    "java": "Java",
    "c#": "C#",
    "1c": "1C",
    "wordpress": "WordPress",
    "tilda": "Tilda",
    "bitrix": "Bitrix",
    "amo crm": "amoCRM",
    "amocrm": "amoCRM",
    "telegram bot": "Telegram Bot",
    "seo": "SEO",
    "smm": "SMM",
    "google ads": "Google Ads",
    "яндекс директ": "Яндекс Директ",
    "chatgpt": "ChatGPT",
    "langchain": "LangChain",
    "langgraph": "LangGraph",
    "openai": "OpenAI",
    "qwen": "Qwen",
    "gpt": "GPT",
    "mistral": "Mistral",
}

TECH_STACK = [
    "python", "django", "flask", "fastapi", "react", "react native",
    "next.js", "nextjs", "vue", "nuxt", "node", "node.js", "nestjs",
    "javascript", "typescript", "postgresql", "postgres", "mysql", "mongodb",
    "redis", "docker", "kubernetes", "figma", "photoshop", "illustrator",
    "unity", "unreal", "flutter", "swift", "kotlin", "java", "c#", "1c",
    "wordpress", "tilda", "bitrix", "amo crm", "amocrm", "telegram bot",
    "seo", "smm", "google ads", "яндекс директ", "chatgpt", "langchain",
    "langgraph", "openai", "qwen", "gpt", "mistral",
]

CLIENT_HINTS = {
    "нужно", "нужен", "нужна", "нужны", "хочу", "требуется", "надо", "проект",
    "сделать", "срок", "дедлайн", "бюджет", "стоимость", "сколько", "когда",
    "задача", "тз", "важно", "обязательно", "нужен сайт", "нужно приложение",
}

CONTRACTOR_HINTS = {
    "могу", "сделаю", "сможем", "предлагаю", "рекомендую", "оценю", "оценка",
    "подскажу", "нужно уточнить", "уточните", "какой", "есть ли", "готов",
    "беру", "стоить будет", "срок будет", "предварительно",
}

GREETING_NAME_RE = re.compile(
    r"(?i)\b(?:привет|здравствуйте|добрый\s+день|hello|hi|dear)\s*,?\s*([A-ZА-ЯЁ][A-Za-zА-Яа-яЁё\-]{1,30})"
)
EMAIL_RE = re.compile(r"(?i)\b[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}\b")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d[\d\s\-()]{8,}\d)(?!\d)")
INN_RE = re.compile(r"(?<!\d)(?:ИНН\s*[:№]?\s*)?\d{10,12}(?!\d)")
OGRN_RE = re.compile(r"(?<!\d)(?:ОГРН\s*[:№]?\s*)?\d{13}(?!\d)")
FULL_NAME_RE = re.compile(r"\b([А-ЯЁ][а-яё]{2,20}\s+[А-ЯЁ][а-яё]{2,20})(?:\s+[А-ЯЁ][а-яё]{2,20})?\b")
SPEAKER_NAME_INLINE_RE = re.compile(r"(?m)(^|[.!?]\s+)([A-ZА-ЯЁ][A-Za-zА-Яа-яЁё\-]{2,30})(?=:\s)")
MESSAGE_SPLIT_RE = re.compile(
    r"^\s*(?:\[(?P<ts_bracket>[^\]]+)\]\s*)?(?P<speaker>[A-Za-zА-Яа-яЁё0-9_. -]{2,40})\s*[:\-–—]\s*(?P<text>.+)$"
)
TIMESTAMPED_MESSAGE_RE = re.compile(
    r"^\s*(?P<ts>\d{1,2}[./-]\d{1,2}[./-]\d{2,4}[ ,T]+\d{1,2}:\d{2}(?::\d{2})?)\s*[-–—]?\s*(?P<speaker>[A-Za-zА-Яа-яЁё0-9_. -]{2,40})\s*[:\-–—]\s*(?P<text>.+)$"
)
DEADLINE_RE = re.compile(
    r"(?i)(?:срок(?:и)?|дедлайн|до|нужно\s+к|за|в\s+течение|запустить\s+за)\s*[:\-]?\s*((?:\d+[–-]?\d*\s*(?:дн(?:я|ей)?|рабоч(?:их)?\s*дн(?:я|ей)?|недел[ьяи]?|месяц(?:а|ев)?|час(?:а|ов)?))|(?:[0-3]?\d[./-][01]?\d(?:[./-]\d{2,4})?))"
)
BUDGET_RE = re.compile(
    r"(?i)(?:бюджет|стоимость|смета|до|около|примерно|порядка)?\s*[:\-]?\s*((?:\d[\d\s]{2,15})(?:[.,]\d+)?\s*(?:₽|руб(?:\.?|лей|ля|ль)?|р\.?|usd|eur|\$|€|k)?)"
)
REQUIREMENT_SENTENCE_RE = re.compile(
    r"(?i)([^.!?\n]{0,80}\b(?:нужно|нужен|нужна|нужны|требуется|должно|должен|обязательно|важно|необходимо|хочу)\b[^.!?\n]{0,220})"
)


EXPLICIT_CLIENT_LABELS = {"заказчик", "клиент", "customer", "client"}
EXPLICIT_CONTRACTOR_LABELS = {"исполнитель", "подрядчик", "менеджер", "разработчик", "designer", "developer", "contractor"}


def preprocess_payload(session_id: str, payload: dict, token_limit: int = DEFAULT_TOKEN_LIMIT) -> PreprocessingResult:
    text = payload.get("text") or ""
    file_content = payload.get("file_content")
    file_type = payload.get("file_type")

    attachments: list[Attachment] = []
    if file_content and file_type:
        attachment_text = _parse_file_content(file_content, file_type)
        attachment_text = clean_text(attachment_text)
        if not attachment_text:
            raise PreprocessingError("Не смог найти текст для анализа")
        attachments.append(Attachment(type=file_type, text=attachment_text))

    text = clean_text(text)
    combined_text_parts = [part for part in [text] + [a.text for a in attachments] if part]
    combined_text = "\n\n".join(combined_text_parts).strip()
    if not combined_text:
        raise PreprocessingError("Не удалось получить текст из сообщения или файла")

    raw_messages = _extract_messages(text) if text else []
    if not raw_messages:
        raw_messages = [Message(role="client", text=combined_text)]

    anonymized_messages, meta = anonymize_messages(raw_messages)
    anonymized_attachments = [Attachment(type=a.type, text=anonymize_text(a.text, meta)) for a in attachments]

    entities = extract_entities(
        "\n".join(m.text for m in anonymized_messages) + "\n" + "\n".join(a.text for a in anonymized_attachments)
    )

    result = PreprocessingResult(
        session_id=session_id,
        messages=anonymized_messages,
        attachments=anonymized_attachments,
        entities=entities,
        meta={
            "source_has_text": bool(text),
            "source_has_file": bool(file_content),
            "file_type": file_type,
            "dialogue_detected": len(raw_messages) > 1,
        },
    )
    result.agent_text = pack_for_agent(result, token_limit=token_limit)
    result.input_tokens = count_tokens(result.agent_text)
    result.meta.update(
        {
            "message_count": len(result.messages),
            "attachment_count": len(result.attachments),
            "truncated_for_agent": "[TRUNCATED]" in result.agent_text,
            "name_placeholders": meta.get("placeholder_count", 0),
        }
    )
    return result


def _parse_file_content(file_content: str, file_type: str) -> str:
    try:
        binary = base64.b64decode(file_content)
    except Exception as exc:
        raise PreprocessingError("Файл повреждён или не является корректным base64") from exc

    if file_type == "pdf":
        return parse_pdf(binary)
    if file_type == "docx":
        return parse_docx(binary)
    if file_type == "txt":
        return parse_txt(binary)
    raise PreprocessingError(f"Неподдерживаемый тип файла: {file_type}")


def parse_pdf(binary: bytes) -> str:
    if fitz is None:
        raise PreprocessingError("PyMuPDF не установлен")
    try:
        doc = fitz.open(stream=binary, filetype="pdf")
        pages: list[str] = []
        for idx, page in enumerate(doc, start=1):
            page_text = clean_text(page.get_text("text"))
            if page_text:
                pages.append(f"[PAGE {idx}]\n{page_text}")
        return "\n\n".join(pages).strip()
    except Exception as exc:
        raise PreprocessingError("Не удалось распарсить PDF") from exc


def parse_docx(binary: bytes) -> str:
    if Document is None:
        raise PreprocessingError("python-docx не установлен")
    try:
        doc = Document(io.BytesIO(binary))
        parts: list[str] = []
        for p in doc.paragraphs:
            text = clean_text(p.text)
            if text:
                parts.append(text)
        for table in doc.tables:
            for row in table.rows:
                cells = [clean_text(cell.text) for cell in row.cells if clean_text(cell.text)]
                if cells:
                    parts.append(" | ".join(cells))
        return "\n".join(parts).strip()
    except Exception as exc:
        raise PreprocessingError("Не удалось распарсить DOCX") from exc


def parse_txt(binary: bytes) -> str:
    for enc in ("utf-8", "utf-8-sig", "cp1251", "koi8-r", "latin-1"):
        try:
            return binary.decode(enc)
        except Exception:
            continue
    raise PreprocessingError("Не удалось определить кодировку TXT файла")


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\u200b", " ").replace("\ufeff", " ").replace("\xa0", " ")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    lines = [ln.strip(" \t") for ln in text.split("\n")]
    deduped: list[str] = []
    prev = None
    for line in lines:
        line = re.sub(r"\s+([,.;:!?])", r"\1", line)
        if not line:
            if prev != "":
                deduped.append("")
            prev = ""
            continue
        if line == prev:
            continue
        deduped.append(line)
        prev = line
    return "\n".join(deduped).strip()


def _extract_messages(text: str) -> list[Message]:
    if not text:
        return []
    lines = [ln.strip() for ln in clean_text(text).split("\n") if ln.strip()]
    parsed: list[dict] = []
    for line in lines:
        m = TIMESTAMPED_MESSAGE_RE.match(line)
        if m:
            parsed.append({
                "speaker": _normalize_speaker(m.group("speaker")),
                "text": m.group("text").strip(),
                "ts": _normalize_timestamp(m.group("ts")),
            })
            continue
        m = MESSAGE_SPLIT_RE.match(line)
        if m and _looks_like_real_speaker(m.group("speaker")):
            parsed.append({
                "speaker": _normalize_speaker(m.group("speaker")),
                "text": m.group("text").strip(),
                "ts": _normalize_timestamp(m.group("ts_bracket")),
            })
            continue
        if parsed and len(line.split()) <= 80:
            parsed[-1]["text"] = f"{parsed[-1]['text']} {line}".strip()
        else:
            parsed.append({"speaker": None, "text": line, "ts": None})

    if sum(1 for item in parsed if item.get("speaker")) < 2:
        return []

    speaker_roles = _infer_roles(parsed)
    messages: list[Message] = []
    for item in parsed:
        role = speaker_roles.get(item.get("speaker") or "")
        if not role:
            role = "client" if not messages else messages[-1].role
        messages.append(
            Message(
                role=role,
                text=item["text"],
                ts=item.get("ts"),
                speaker=item.get("speaker"),
            )
        )
    return _merge_adjacent(messages)


def _normalize_speaker(speaker: str | None) -> str | None:
    if not speaker:
        return None
    speaker = re.sub(r"\s+", " ", speaker).strip(" -–—")
    return speaker.strip()


def _normalize_timestamp(value: str | None) -> str | None:
    if not value:
        return None
    value = clean_text(value)
    if len(value) > 40:
        return None
    return value


def _looks_like_real_speaker(speaker: str | None) -> bool:
    if not speaker:
        return False
    s = speaker.strip().lower()
    if len(s) < 2 or len(s) > 40:
        return False
    if any(ch in s for ch in ["/", "\\", "http", "www", "@"]):
        return False
    return True


def _infer_roles(parsed: list[dict]) -> dict[str, str]:
    speakers = [item.get("speaker") for item in parsed if item.get("speaker")]
    counts = Counter(speakers)
    unique = list(counts.keys())
    if not unique:
        return {}

    roles: dict[str, str] = {}
    scores: dict[str, int] = {}
    explicit_client = explicit_contractor = None

    for speaker in unique:
        low = speaker.lower()
        if low in EXPLICIT_CLIENT_LABELS:
            explicit_client = speaker
        if low in EXPLICIT_CONTRACTOR_LABELS:
            explicit_contractor = speaker
        speaker_text = " ".join(item["text"] for item in parsed if item.get("speaker") == speaker).lower()
        client_score = sum(1 for hint in CLIENT_HINTS if hint in speaker_text)
        contractor_score = sum(1 for hint in CONTRACTOR_HINTS if hint in speaker_text)
        if parsed and parsed[0].get("speaker") == speaker:
            client_score += 2
        scores[speaker] = client_score - contractor_score

    if explicit_client:
        roles[explicit_client] = "client"
    if explicit_contractor:
        roles[explicit_contractor] = "contractor"

    remaining = [s for s in unique if s not in roles]
    if remaining:
        ordered = sorted(remaining, key=lambda s: (-scores.get(s, 0), -counts.get(s, 0), unique.index(s)))
        client_speaker = ordered[0]
        roles.setdefault(client_speaker, "client")
        contractor_candidates = [s for s in unique if s != client_speaker and s not in roles]
        if contractor_candidates:
            contractor = sorted(contractor_candidates, key=lambda s: (scores.get(s, 0), -counts.get(s, 0), unique.index(s)))[0]
            roles.setdefault(contractor, "contractor")

    for speaker in unique:
        roles.setdefault(speaker, "contractor" if speaker != unique[0] and roles.get(unique[0]) == "client" else "client")
    return roles


def _merge_adjacent(messages: list[Message]) -> list[Message]:
    if not messages:
        return []
    merged: list[Message] = [messages[0]]
    for msg in messages[1:]:
        prev = merged[-1]
        if msg.role == prev.role and msg.ts == prev.ts:
            prev.text = f"{prev.text}\n{msg.text}".strip()
        else:
            merged.append(msg)
    return merged


def anonymize_messages(messages: list[Message]) -> tuple[list[Message], dict]:
    state = {"name_map": {}, "placeholder_count": 0}
    anon_messages: list[Message] = []
    speaker_aliases: dict[str, str] = {}

    for msg in messages:
        speaker = msg.speaker
        if speaker and speaker.lower() not in EXPLICIT_CLIENT_LABELS | EXPLICIT_CONTRACTOR_LABELS:
            speaker_aliases.setdefault(speaker, _next_name_placeholder(state))
        anon_messages.append(
            Message(
                role=msg.role,
                text=anonymize_text(msg.text, state),
                ts=msg.ts,
                speaker=speaker_aliases.get(speaker, speaker),
            )
        )
    return anon_messages, state


def anonymize_text(text: str, state: dict | None = None) -> str:
    state = state or {"name_map": {}, "placeholder_count": 0}
    text = EMAIL_RE.sub("[EMAIL]", text)
    text = INN_RE.sub("[COMPANY_ID]", text)
    text = OGRN_RE.sub("[COMPANY_ID]", text)
    text = PHONE_RE.sub(_mask_phone, text)

    def repl_greeting(match: re.Match) -> str:
        name = match.group(1)
        return match.group(0).replace(name, _assign_name(name, state))

    text = GREETING_NAME_RE.sub(repl_greeting, text)

    def repl_speaker_name(match: re.Match) -> str:
        prefix, name = match.group(1), match.group(2)
        return f"{prefix}{_assign_name(name, state)}"

    text = SPEAKER_NAME_INLINE_RE.sub(repl_speaker_name, text)

    def repl_full_name(match: re.Match) -> str:
        name = match.group(1)
        return _assign_name(name, state)

    text = FULL_NAME_RE.sub(repl_full_name, text)
    return text


def _mask_phone(match: re.Match) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    if 10 <= len(digits) <= 15:
        return "[PHONE]"
    return match.group(0)


def _assign_name(name: str, state: dict) -> str:
    cleaned = name.strip()
    if cleaned.lower() in EXPLICIT_CLIENT_LABELS | EXPLICIT_CONTRACTOR_LABELS:
        return cleaned
    if cleaned not in state["name_map"]:
        state["name_map"][cleaned] = _next_name_placeholder(state)
    return state["name_map"][cleaned]


def _next_name_placeholder(state: dict) -> str:
    state["placeholder_count"] += 1
    return f"[NAME_{state['placeholder_count']}]"


def extract_entities(text: str) -> Entities:
    low = text.lower()
    stack = []
    for tech in TECH_STACK:
        if tech in low:
            stack.append(TECH_CANONICAL.get(tech, tech))
    stack = list(dict.fromkeys(stack))

    budget = None
    for match in BUDGET_RE.finditer(text):
        raw = clean_text(match.group(1))
        digits = re.sub(r"[^\d]", "", raw)
        if digits and len(digits) >= 4:
            budget = raw
            break

    deadline = None
    m = DEADLINE_RE.search(text)
    if m:
        deadline = clean_text(m.group(1))

    requirements = []
    seen = set()
    for match in REQUIREMENT_SENTENCE_RE.finditer(text):
        sentence = clean_text(match.group(1).strip(" :-–—"))
        sentence = sentence.rstrip(".,;: ")
        if '?' in sentence:
            continue
        if 6 <= len(sentence) <= 240 and sentence.lower() not in seen:
            seen.add(sentence.lower())
            requirements.append(sentence)
        if len(requirements) >= 8:
            break

    return Entities(
        budget=budget,
        deadline=deadline,
        stack=stack,
        requirements=requirements,
    )


def count_tokens(text: str) -> int:
    try:
        import tiktoken  # type: ignore

        encoding = tiktoken.get_encoding("cl100k_base")
        return len(encoding.encode(text))
    except Exception:
        words = re.findall(r"\w+|[^\w\s]", text, flags=re.UNICODE)
        return max(1, int(len(words) * 1.3))


def pack_for_agent(result: PreprocessingResult, token_limit: int = DEFAULT_TOKEN_LIMIT) -> str:
    messages = result.messages[:]
    attachments = result.attachments[:]
    entities = result.entities

    text = _render_agent_text(result.session_id, messages, attachments, entities)
    if len(text) <= MAX_AGENT_CHARS and count_tokens(text) <= token_limit:
        return text

    compressed_messages = _select_salient_messages(messages)
    compressed_attachments = [Attachment(type=a.type, text=_compress_blob(a.text, 3500)) for a in attachments]
    text = _render_agent_text(result.session_id, compressed_messages, compressed_attachments, entities, truncated=True)
    if len(text) <= MAX_AGENT_CHARS and count_tokens(text) <= token_limit:
        return text

    compressed_messages = _hard_trim_messages(compressed_messages, 10)
    compressed_attachments = [Attachment(type=a.type, text=_compress_blob(a.text, 1800)) for a in compressed_attachments]
    text = _render_agent_text(result.session_id, compressed_messages, compressed_attachments, entities, truncated=True)
    if len(text) <= MAX_AGENT_CHARS and count_tokens(text) <= token_limit:
        return text

    return text[:MAX_AGENT_CHARS]


def _render_agent_text(
    session_id: str,
    messages: list[Message],
    attachments: list[Attachment],
    entities: Entities,
    truncated: bool = False,
) -> str:
    lines: list[str] = [
        f"SESSION_ID: {session_id}",
        "ВХОД УЖЕ ПРОШЁЛ ДЕТЕРМИНИРОВАННУЮ ПРЕДОБРАБОТКУ.",
        "Персональные данные замаскированы.",
    ]
    if truncated:
        lines.append("[TRUNCATED] История была детерминированно сжата перед передачей в LLM.")

    lines.extend(
        [
            "",
            "СУЩНОСТИ:",
            f"- budget: {entities.budget or 'null'}",
            f"- deadline: {entities.deadline or 'null'}",
            f"- stack: {', '.join(entities.stack) if entities.stack else '[]'}",
        ]
    )
    if entities.requirements:
        lines.append("- extracted_requirements:")
        for item in entities.requirements:
            lines.append(f"  - {item}")

    lines.extend(["", "СООБЩЕНИЯ:"])
    for idx, msg in enumerate(messages, start=1):
        ts = f" [{msg.ts}]" if msg.ts else ""
        lines.append(f"{idx}. {msg.role.upper()}{ts}: {msg.text}")

    if attachments:
        lines.extend(["", "ВЛОЖЕНИЯ:"])
        for idx, att in enumerate(attachments, start=1):
            lines.append(f"[{idx}] TYPE={att.type}")
            lines.append(att.text)
            lines.append("")

    return "\n".join(lines).strip()


def _select_salient_messages(messages: list[Message]) -> list[Message]:
    if len(messages) <= 14:
        return messages
    head = messages[:4]
    tail = messages[-4:]
    middle = messages[4:-4]
    scored = sorted(middle, key=lambda m: _message_score(m), reverse=True)
    keep = head + scored[:6] + tail
    seen = set()
    ordered: list[Message] = []
    for msg in keep:
        key = (msg.role, msg.ts, msg.text)
        if key not in seen:
            seen.add(key)
            ordered.append(msg)
    return ordered


def _hard_trim_messages(messages: list[Message], limit: int) -> list[Message]:
    if len(messages) <= limit:
        return messages
    return messages[: limit // 2] + messages[-(limit - limit // 2):]


def _message_score(message: Message) -> int:
    text = message.text.lower()
    score = len(text) // 80
    keywords = [
        "нужно", "требуется", "должно", "важно", "обязательно", "срок", "дедлайн",
        "бюджет", "стоимость", "руб", "₽", "$", "react", "python", "figma",
        "api", "интеграц", "дизайн", "лендинг", "приложен", "seo", "реклама",
    ]
    score += sum(3 for kw in keywords if kw in text)
    if message.role == "client":
        score += 1
    return score


def _compress_blob(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    important = [p for p in paragraphs if _paragraph_is_important(p)]
    candidate = important if important else paragraphs
    shrunk = []
    total = 0
    for part in candidate:
        if total + len(part) + 1 > max_chars:
            break
        shrunk.append(part)
        total += len(part) + 1
    if not shrunk:
        return text[:max_chars]
    return "\n".join(shrunk)


def _paragraph_is_important(text: str) -> bool:
    low = text.lower()
    if any(k in low for k in ["нужно", "должно", "срок", "бюджет", "стоимость", "react", "python", "figma", "api", "kpi", "лендинг", "seo", "реклама"]):
        return True
    if BUDGET_RE.search(text) or DEADLINE_RE.search(text):
        return True
    return False
