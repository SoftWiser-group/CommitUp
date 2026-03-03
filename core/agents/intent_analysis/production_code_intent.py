import difflib
import json
import re
import jinja2
from core.utils.get_code_diff import compare_java_code

from tqdm import trange

from core.agents.base_agent import BaseAgent
from core.llms.base_model import BaseLLM
from core.llms.llm_factory import LLMConfig,LLMFactory,SupportLLM
from core.utils.get_code_diff import generate_full_diff,compare_java_code

INVALID_JAVA_OBJECT_MESSAGE = """\
**FAILURE** : Your response is not a valid Java object.
Your response should strictly do follow the following format:
```java
<new_product_code_with_comments>
```
Please fix the above shown issues and response again.
## Your Response ##
"""

ERROR_CODE_MESSAGE="""\
**FAILURE** : After your generation, the code differs from before. 
The problem occurs at:
{error_message}

Your response should strictly do follow the following format:
```java
<new_product_code_with_comments>
```
Please fix the above shown issues and response again.
## Your Response ##
"""


class Production_code_intent_agent():
    def __init__(
        self,
        old_product: str,
        new_product: str,
        commit_message:str,
        file_path:str,
        generate_llm: BaseLLM,
        *args, **kwargs
    ):
        self.llm=generate_llm
        self.max_chat_round=5
        self.old_product = old_product
        self.new_product = new_product
        self.commit_message=commit_message
        self.file_path=file_path
        self.code_diff=generate_full_diff(self.old_product,self.new_product)

    def assert_comments(self, *args, **kwargs):
        self.llm.clear_history()
        environment = jinja2.Environment(loader=jinja2.FileSystemLoader("core/prompts/"))
        template = environment.get_template("production_code_intent.jinja2")
        context = {
            "file_name": self.file_path,
            "code_diff": self.code_diff,
            "commit_message": self.commit_message
        }
        prompt = template.render(context)
        self.llm.append_user_message(prompt)

        for _ in range(self.max_chat_round):
            response,esg = self.llm.parse_java_response(self.llm.query())
            if response is None:
                self.llm.append_user_message(
                    INVALID_JAVA_OBJECT_MESSAGE
                )
                continue
            if_match,message=compare_java_code(self.new_product,response)
            if not if_match:
                self.llm.append_user_message(
                    ERROR_CODE_MESSAGE.format(error_message=message)
                )
                continue
            return response
        return ""