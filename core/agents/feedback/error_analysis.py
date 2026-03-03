import json
from pyexpat import model
import sys
import re
from turtle import mode


from core.agents.base_agent import BaseAgent
from core.llms.base_model import BaseLLM
from core.llms.llm_factory import LLMConfig,LLMFactory,SupportLLM
from data.load_data import load_data
from core.utils.get_code_diff import generate_full_diff
from core.utils.get_code_line_number import find_code_with_line_numbers
import jinja2

class Error_message_analyse(BaseAgent):
    def __init__(
            self,
            old_product:str,
            new_product:str,
            old_test:str,
            new_test:str,
            error_message:str,
            file_path:str,
            generate_llm: BaseLLM,
            *args, **kwargs
    ):
        super().__init__(llm=generate_llm, *args, **kwargs)
        self.old_product = old_product
        self.new_product = new_product
        self.old_test =old_test
        self.new_test = new_test
        self.error_message = error_message
        self.file_path = file_path

    def generate(self, *args, **kwargs):
        product_diff=generate_full_diff(self.old_product,self.new_product)
        test_diff=generate_full_diff(self.old_test,self.new_test)
        code_snippet=find_code_with_line_numbers(self.file_path,self.new_test)
        environment = jinja2.Environment(loader=jinja2.FileSystemLoader("core/prompts/"))
        template = environment.get_template("error_analysis.jinja2")
        context = {
            "error_message": self.error_message,
            "product_code_diff": product_diff,
            "test_code_diff": test_diff,
            "code_snippet": code_snippet,
        }
        prompt = template.render(context)
        return self.run(prompt)

    def _check_format(self, response: dict, *args, **kwargs):
        for field in ["explanation", "advice"]:
            if field not in response:
                return False, f"'{field}' is missing in the JSON object"
        return True, None

    def _check_semantics(self, response, *args, **kwargs):
        return True, None

    def _parse_response(self, response, *args, **kwargs):
        return response["explanation"], response["advice"]

    def _reach_max_round(self, *args, **kwargs):
        return "", "The model have reached the max number of chat round"