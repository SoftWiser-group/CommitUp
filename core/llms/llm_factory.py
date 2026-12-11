from dataclasses import dataclass, field
from enum import Enum, unique
from typing import List
from core.llms.base_model import BaseLLM

@unique
class SupportLLM(Enum):
    GPT_4o = 'gpt-4o'
    Deepseek = 'deepseek-chat'
    Qwen = 'qwen7b'
    Qwen_ollama = 'qwen7b-ollama'
    Qwen3_ollama = 'qwen3-8b-ollama'
    InferenceDeepseekV41Flash1017 = 'deepseek-v4.1-flash-1017'
    OfficialDeepseekFlash = 'deepseek-flash'

    @classmethod
    def values(cls):
        return [x.value for x in cls]

    @classmethod
    def names(cls):
        return [x.name for x in cls]


@dataclass
class LLMConfig:
    llm: SupportLLM
    debug_mode: bool = field(default=False)
    temperature: float = field(default=0.8)
    sample: int = field(default=1)
    max_tokens: int = field(default=8192)
    top_p:int =field(default=0.95)


class LLMFactory:
    _created_llms: List[BaseLLM] = []

    @classmethod
    def create(cls, config: LLMConfig, *args, **kwargs):
        if config.llm == SupportLLM.Deepseek:
            from core.llms.deepseek import DeepSeek_Chat
            create_model = DeepSeek_Chat
        elif config.llm == SupportLLM.GPT_4o:
            from core.llms.openai_model import GPT_4O
            create_model = GPT_4O
        elif config.llm == SupportLLM.Qwen:
            from core.llms.vllm import QwenVllm
            create_model = QwenVllm
        elif config.llm == SupportLLM.Qwen_ollama:
            from core.llms.local_ollama import QwenCoder25_7b
            create_model = QwenCoder25_7b
        elif config.llm == SupportLLM.Qwen3_ollama:
            from core.llms.local_ollama import Qwen3_8b
            create_model = Qwen3_8b
        elif config.llm == SupportLLM.InferenceDeepseekV41Flash1017:
            from core.llms.llm_inference import LLMInference
            create_model = LLMInference
        elif config.llm == SupportLLM.OfficialDeepseekFlash:
            from core.llms.llm_inference import LLMInference
            create_model = lambda **kwargs: LLMInference(model='deepseek-flash', **kwargs)
        else:
            raise NotImplementedError("Not supported:" + config.llm.name)
        llm = create_model(
            debug_mode=config.debug_mode,
            temperature=config.temperature,
            sample=config.sample,
            max_tokens=config.max_tokens,
            *args, **kwargs
        )
        cls._created_llms.append(llm)
        return llm

    @classmethod
    def destroy(cls, llm):
        llm.destroy()


