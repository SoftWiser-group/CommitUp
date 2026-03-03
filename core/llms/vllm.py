from openai import OpenAI
from core.llms.base_model import BaseLLM


client = OpenAI(
    base_url="http://localhost:8000/v1",
    api_key="EMPTY"
)

class Vllm(BaseLLM):
    def __init__(self, model: str, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.model = model

    def call_vllm(self, model_name, messages, *, temperature, top_p, max_tokens):
        ret = None
        retries = 0
        while ret is None and retries < 5:
            try:
                ret = client.chat.completions.create(
                    model=model_name,
                    messages=messages,
                    temperature=temperature,
                    top_p=top_p,
                    max_tokens=max_tokens
                )
            except Exception as e:
                print(e)
            retries += 1
        return ret.choices[0].message.content

    def do_query(self) -> str:
        return self.call_vllm(
            self.model,
            [m.to_json() for m in self.history],
            temperature=self.temperature,
            top_p=self.top_p,
            max_tokens=self.max_tokens
        )

class QwenVllm(Vllm):
    def __init__(self,*args,**kwargs):
        super().__init__("Qwen2.5-Coder-7B-Instruct",*args,**kwargs)


if __name__=="__main__":
    model_ = QwenVllm(temperature=0.8,debug_mode=True)
    model_.append_user_message("hello")
    model_.query()