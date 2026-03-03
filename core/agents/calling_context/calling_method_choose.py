import difflib
import json
import re
import jinja2

from core.llms.base_model import BaseLLM
from core.llms.llm_factory import LLMConfig,LLMFactory,SupportLLM
from core.utils.get_code_diff import generate_full_diff,compare_java_code

INVALID_JSON_OBJECT_MESSAGE = """\
**FAILURE** : Your response is not a valid JSON object.
Your response should strictly do follow the following format:
```json
{
    "method_names":[<method_name_1>,<method_name_2>,...] (if no additional method bodies are needed, set this filed to [])
}
```
Please fix the above shown issues and response again.
## Your Response ##
"""

ERROR_MESSAGE="""\
**FAILURE** : Your response lack the necessary key.
Your response should strictly do follow the following format:
```json
{
    "method_names":[<method_name_1>,<method_name_2>,...] (if no additional method bodies are needed, set this filed to [])
}
```
Please fix the above shown issues and response again.
## Your Response ##
"""


class Calling_method_choose_agent():
    def __init__(
        self,
        old_product: str,
        new_product: str,
        old_test:str,
        possible_method_names:str,
        generate_llm: BaseLLM,
        *args, **kwargs
    ):
        self.llm=generate_llm
        self.max_chat_round=5
        self.old_product = old_product
        self.new_product = new_product
        self.old_test=old_test
        self.possible_method_names=possible_method_names
        self.code_diff=generate_full_diff(self.old_product,self.new_product)

    def choose(self, *args, **kwargs):
        self.llm.clear_history()
        environment = jinja2.Environment(loader=jinja2.FileSystemLoader("core/prompts/"))
        template = environment.get_template("calling_method_choose.jinja2")
        context = {
            "product_code_diff": self.code_diff,
            "old_test": self.old_test,
            "possible_method_names": self.possible_method_names
        }
        prompt = template.render(context)
        self.llm.append_user_message(prompt)

        for _ in range(self.max_chat_round):
            response,esg = self.llm.parse_json_response(self.llm.query())
            if response is None:
                self.llm.append_user_message(
                    INVALID_JSON_OBJECT_MESSAGE
                )
                continue
            if not "method_names" in response.keys():
                self.llm.append_user_message(
                    ERROR_MESSAGE
                )
                continue
            return response["method_names"]
        return ""