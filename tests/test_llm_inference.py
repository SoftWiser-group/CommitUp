import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from core.llms.llm_factory import LLMConfig, LLMFactory, SupportLLM


class InferenceTest(unittest.TestCase):
    def test_gateway_receives_model_and_conversation(self):
        reply = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='ok'))])
        env = {'LLM_INFERENCE_BASE_URL': 'https://inference.example/v1', 'LLM_INFERENCE_API_KEY': 'test-key'}
        with patch.dict(os.environ, env, clear=False), patch('core.llms.llm_inference.OpenAI') as factory:
            factory.return_value.chat.completions.create.return_value = reply
            model = LLMFactory.create(LLMConfig(SupportLLM.InferenceDeepseekV41Flash1017, temperature=0))
            model.append_user_message('hello')
            self.assertEqual('ok', model.query())
            factory.assert_called_once_with(base_url=env['LLM_INFERENCE_BASE_URL'], api_key='test-key')
            args = factory.return_value.chat.completions.create.call_args.kwargs
            self.assertEqual('deepseek-v4.1-flash-1017', args['model'])
            self.assertEqual([{'role': 'user', 'content': 'hello'}], args['messages'])

    def test_requires_gateway_credentials_without_using_deepseek_key(self):
        env = {'DEEPSEEK_API_KEY': 'different-provider', 'LLM_INFERENCE_BASE_URL': 'https://example.com/v1', 'LLM_INFERENCE_API_KEY': ''}
        with patch.dict(os.environ, env, clear=False):
            with self.assertRaisesRegex(ValueError, 'LLM_INFERENCE_API_KEY'):
                LLMFactory.create(LLMConfig(SupportLLM.InferenceDeepseekV41Flash1017))

    def test_rejects_url_credentials(self):
        with patch.dict(os.environ, {'LLM_INFERENCE_BASE_URL': 'https://user:pass@example.com/v1', 'LLM_INFERENCE_API_KEY': 'key'}):
            with self.assertRaisesRegex(ValueError, 'without credentials'):
                LLMFactory.create(LLMConfig(SupportLLM.InferenceDeepseekV41Flash1017))

    def test_official_flash_uses_official_model_and_disables_thinking(self):
        reply = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='ok'))])
        env = {'LLM_INFERENCE_BASE_URL': 'https://api.deepseek.com', 'LLM_INFERENCE_API_KEY': 'test-key'}
        with patch.dict(os.environ, env), patch('core.llms.llm_inference.OpenAI') as factory:
            factory.return_value.chat.completions.create.return_value = reply
            model = LLMFactory.create(LLMConfig(SupportLLM.OfficialDeepseekFlash))
            model.append_user_message('hello')
            model.query()
            args = factory.return_value.chat.completions.create.call_args.kwargs
            self.assertEqual('deepseek-flash', args['model'])
            self.assertEqual({'thinking': {'type': 'disabled'}}, args['extra_body'])
