"""Configurable OpenAI-compatible inference gateway adapter."""
import os
from urllib.parse import urlsplit

from openai import OpenAI

from core.llms.base_model import BaseLLM


class LLMInference(BaseLLM):
    def __init__(self, model='deepseek-v4.1-flash-1017', *args, **kwargs):
        super().__init__(*args, **kwargs)
        base_url = os.environ.get('LLM_INFERENCE_BASE_URL', '').strip()
        api_key = os.environ.get('LLM_INFERENCE_API_KEY', '').strip()
        if not base_url or not api_key:
            raise ValueError('Set LLM_INFERENCE_BASE_URL and LLM_INFERENCE_API_KEY for the inference gateway')
        parsed = urlsplit(base_url)
        if parsed.scheme not in {'http', 'https'} or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError('LLM_INFERENCE_BASE_URL must be an HTTP(S) base URL without credentials, query or fragment')
        self.model = model
        self.client = OpenAI(base_url=base_url, api_key=api_key)

    def do_query(self):
        provider_options = {'extra_body': {'thinking': {'type': 'disabled'}}} if self.model == 'deepseek-flash' else {}
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[message.to_json() for message in self.history],
            temperature=self.temperature,
            top_p=self.top_p,
            n=self.sample,
            max_tokens=self.max_tokens,
            **provider_options,
        )
        if not response.choices or not response.choices[0].message.content:
            raise ValueError('Inference gateway returned no text content')
        return response.choices[0].message.content
