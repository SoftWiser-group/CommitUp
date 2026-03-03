import openai
from core.llms.base_model import BaseLLM
from dotenv import load_dotenv
import os
load_dotenv()
DEEPSEEK_KEY = os.getenv("DEEPSEEK_API_KEY")

class DeepSeek(BaseLLM):
    def __init__(self, model: str, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.model = model

    def call_deepseek(self, model_name, messages, *, temperature, sample, max_tokens):
        config = {
            "model": model_name,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "n": sample,
            "messages": messages,
        }
        ret = None
        retries = 0
        client = openai.OpenAI(base_url="https://api.deepseek.com/v1", api_key=DEEPSEEK_KEY)

        while ret is None and retries < 5:
            try:
                ret = client.chat.completions.create(**config)
            except Exception as e:
                print(e)
            retries += 1
        return ret.choices[0].message.content

    def do_query(self) -> str:
        return self.call_deepseek(
            self.model,
            [m.to_json() for m in self.history],
            temperature=self.temperature,
            sample=self.sample,
            max_tokens=self.max_tokens
        )

class DeepSeek_Chat(DeepSeek):
    def __init__(self, *args, **kwargs):
        super().__init__(model='deepseek-chat', *args, **kwargs)
        

if __name__ == '__main__':
    message = "Hello! Who are you?"
    model_ = DeepSeek_Chat(debug_mode=True)
    model_.append_user_message(message)
    model_.query()