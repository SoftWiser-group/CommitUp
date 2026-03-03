import openai
from core.llms.base_model import BaseLLM
from dotenv import load_dotenv
import os
load_dotenv()
OPENAI_URL=os.getenv("OPENAI_API_URL")
OPENAI_KEY = os.getenv("OPENAI_API_KEY")

class OpenAI(BaseLLM):
    def __init__(self, model: str, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.model = model

    def call_openai(self, model_name, messages, *, temperature, sample, max_tokens):
        config = {
            "model": model_name,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "n": sample,
            "messages": messages,
        }
        ret = None
        retries = 0
        client = openai.OpenAI(
            base_url=OPENAI_URL,
            api_key=OPENAI_KEY,
        )
        while ret is None and retries < 5:
            try:
                ret = client.chat.completions.create(**config)
            except Exception as e:
                print(e)
            retries += 1
        return ret.choices[0].message.content

    def do_query(self) -> str:
        return self.call_openai(
            self.model,
            [m.to_json() for m in self.history],
            temperature=self.temperature,
            sample=self.sample,
            max_tokens=self.max_tokens
        )
    
class GPT_4O(OpenAI):
    def __init__(self, *args, **kwargs):
        super().__init__(model='openai/gpt-4o-2024-08-06', *args, **kwargs)


if __name__ == '__main__':
    message = '''who are you?'''
    model_ = GPT_4O(debug_mode=True)
    model_.append_user_message(message)
    model_.query()