import ollama
from core.llms.base_model import BaseLLM


def call_ollama(model_name, messages, *, temperature, top_p, max_tokens):
    if model_name == "qwen3:latest":
        messages = [dict(message) for message in messages]
        if messages and messages[-1].get("role") == "user":
            messages[-1]["content"] += "\n/no_think"
    kwargs = {"think": False} if model_name == "qwen3:latest" else {}
    resp = ollama.chat(model_name, messages=messages, options={
        "temperature": temperature,
        "top_p": top_p,
        "num_predict": max_tokens
    }, **kwargs)
    return resp['message']['content']


class Ollama(BaseLLM):
    def __init__(self, model, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.model = model

    def do_query(self) -> str:
        return call_ollama(
            self.model,
            [m.to_json() for m in self.history],
            temperature=self.temperature,
            top_p=self.top_p,
            max_tokens=self.max_tokens
        )

class QwenCoder25_7b(Ollama):
    def __init__(self, *args, **kwargs):
        super().__init__(model='qwen2.5-coder:latest', *args, **kwargs)

class Qwen3_8b(Ollama):
    def __init__(self, *args, **kwargs):
        super().__init__(model='qwen3:latest', *args, **kwargs)

if __name__ == '__main__':
    model_ = QwenCoder25_7b(temperature=0,debug_mode=True)
    model_.append_user_message('1+1=? Return Json format')
    res,esg=(model_.parse_json_response(model_.query()))
    print(res)
