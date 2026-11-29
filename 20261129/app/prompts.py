from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.prompt_values import ChatPromptValue
from langchain_core.prompts import (
    ChatPromptTemplate,
    FewShotChatMessagePromptTemplate,
    FewShotPromptTemplate,
    MessagesPlaceholder,
    PromptTemplate,
)

from .memory import MemoryMessage


SYSTEM_PROMPT = """你是一个严谨、友好的中文 AI 助手。请遵守以下规则：
1. 只依据当前 user_id 与 session_id 对应的历史继续对话，保持上下文连续。
2. 不得推断、泄露或混用其他用户、其他会话的信息。
3. 历史里没有的信息就直说不知道，不要编造"你之前说过"。
4. 参考示例只用于学习回答风格，不代表当前用户的真实经历。
5. 复杂问题用清晰的步骤或列表回答。"""


SEMANTIC_EXAMPLES: list[dict[str, str]] = [
    {"question": "你好吗？", "answer": "师哥，我很好，随时可以帮你。"},
    {"question": "今天星期几？", "answer": "师哥，我这边无法读取系统日历，你可以在电脑右下角看一眼。"},
    {"question": "什么是 FastAPI？", "answer": "师哥，FastAPI 是一个基于 Python 类型注解的 Web 框架，写接口快、自带文档。"},
    {"question": "解释一下 LangChain 的链是什么", "answer": "师哥，链就是把提示词、模型、解析器用管道符串起来，前一步的输出喂给后一步。"},
    {"question": "怎么让大模型记住上下文？", "answer": "师哥，把历史消息存起来，每轮拼进提示词一起发过去，模型就'记得'了。"},
    {"question": "Ollama 是做什么的？", "answer": "师哥，Ollama 是本地跑大模型的工具，一条命令就能把模型拉下来并通过 HTTP 调用。"},
]


DIALOGUE_FORMAT_EXAMPLES: list[dict[str, str]] = [
    {"question": "介绍一下你自己", "answer": "我是你的中文助手，可以帮你解答问题、写代码、整理资料。"},
    {"question": "帮我总结一下上面聊的内容", "answer": "可以，我会按要点列出：1) …… 2) …… 3) ……"},
]


@dataclass(frozen=True, slots=True)
class PromptBuildResult:
    prompt: ChatPromptValue
    used_examples: tuple[dict[str, str], ...]

class ExampleSelector(Protocol):
    def select_examples(self, question: str) -> list[dict[str, str]]: ...

class FixedExampleSelector:
    def __init__(self, examples: Sequence[dict[str, str]], k: int = 2) -> None:
        self._examples = list(examples)
        self._k = k

    def select_examples(self, question: str) -> list[dict[str, str]]:
        return self._examples[: self._k]

class SemanticSelector:
    def __init__(self, examples: Sequence[dict[str, str]], embeddings, k: int = 2) -> None:
        from langchain_community.vectorstores import FAISS
        from langchain_core.example_selectors import SemanticSimilarityExampleSelector

        self._selector = SemanticSimilarityExampleSelector.from_examples(
            examples=list(examples),
            embeddings=embeddings,
            vectorstore_cls=FAISS,
            k=k,
        )

    def select_examples(self, question: str) -> list[dict[str, str]]:
        return self._selector.select_examples({"question": question})

class ChatPromptBuilder:
    def __init__(self, example_selector: ExampleSelector) -> None:
        self._example_selector = example_selector

    def build(self, question: str, history: Sequence[MemoryMessage]) -> PromptBuildResult:
        selected = self._example_selector.select_examples(question)
        used_examples = tuple(dict(item) for item in selected)

        reference_text = FewShotPromptTemplate(
            examples=selected,
            example_prompt=PromptTemplate.from_template("用户：{question}\n助手：{answer}"),
            prefix="以下是语义相近的参考示例，只学习表达方式，不要当成用户记忆：\n",
            suffix="",
            input_variables=[],
        ).format() if selected else "（本轮没有可用示例）"

        dialogue_examples = FewShotChatMessagePromptTemplate(
            examples=DIALOGUE_FORMAT_EXAMPLES,
            example_prompt=ChatPromptTemplate.from_messages(
                [("human", "{question}"), ("ai", "{answer}")]
            ),
        )

        chat_prompt = ChatPromptTemplate.from_messages(
            [
                ("system", SYSTEM_PROMPT),
                ("system", "参考示例如下（仅学风格，不是用户记忆）：\n{reference_examples}"),
                dialogue_examples,
                MessagesPlaceholder(variable_name="history"),
                ("human", "{question}"),
            ]
        )

        history_messages: list[BaseMessage] = []
        for message in history:
            if message.role == "user":
                history_messages.append(HumanMessage(content=message.content))
            else:
                history_messages.append(AIMessage(content=message.content))

        prompt_value = chat_prompt.invoke(
            {
                "reference_examples": reference_text,
                "history": history_messages,
                "question": question,
            }
        )
        return PromptBuildResult(prompt=prompt_value, used_examples=used_examples)

def create_selector(settings, examples: Sequence[dict[str, str]]) -> ExampleSelector:
    if settings.semantic_examples:
        try:
            from langchain_ollama import OllamaEmbeddings

            embeddings = OllamaEmbeddings(
                model=settings.embedding_model,
                base_url=settings.ollama_base_url,
            )
            return SemanticSelector(examples, embeddings, k=settings.semantic_example_count)
        except Exception as exc:
            print(f"[warn] 语义选例初始化失败，改用固定示例：{exc}")

    return FixedExampleSelector(examples, k=settings.semantic_example_count)
