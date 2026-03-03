import json
import sys
import re
import jinja2

from core.env.environment import Environment
from core.agents.base_agent import BaseAgent
from core.llms.base_model import BaseLLM
from core.llms.llm_factory import LLMConfig,LLMFactory,SupportLLM
from data.load_data import load_data
from core.utils.get_code_diff import generate_diff_with_comments
from core.agents.feedback.error_analysis import Error_message_analyse
from core.agents.feedback.error_locate import Error_Locator
from main import JAVA_REPO_PATH


INVALID_JAVA_OBJECT_MESSAGE = """\
**FAILURE** : Your response is not a valid JAVA Code object.
Your response should strictly do follow the following format:
```java
<Your Updated Test Code>
```
Please fix the above shown issues and response again.
## Your Response ##
"""

VIOLATED_JAVA_FORMAT_MESSAGE = """\
**FAILURE** : Your responded do not contain the correct answer
Your response should contain the "@Test" and the test code:
```java
<Your Updated Test Code>
```
Please fix the above shown issues and response again.
## Your Response ##
"""

class Generate_with_comments_and_reflection():
    def __init__(
        self,
        old_product:str,
        new_product:str,
        product_code_with_comments:str,
        test_code_with_comments:str,
        sampled_product:str,
        sampled_test:str,
        import_info:str,
        class_initialization:str,
        previous_method:str,
        calling_context:str,
        test_file_path:str,
        product_file_path:str,
        repo:str,
        module_product:str,
        package_product:str,
        class_product:str,
        environment:Environment,
        generate_llm: BaseLLM,
        llm_config: LLMConfig,
        *args, **kwargs
    ):
        self.llm=generate_llm

        self.old_product = old_product
        self.new_product=new_product
        
        self.product_code_with_comments = product_code_with_comments
        self.test_code_with_comments = test_code_with_comments

        self.sampled_product=sampled_product
        self.sampled_test=sampled_test

        self.import_info=import_info
        self.class_initialization=class_initialization
        self.previous_method=previous_method
        self.calling_context=calling_context

        self.test_file_path=test_file_path
        self.product_file_path=product_file_path

        self.environment=environment
        self.generate_llm=generate_llm
        self.llm_config=llm_config
        self.repo=repo
        self.module_product=module_product
        self.package_product=package_product
        self.class_product=class_product
        self.old_product_diff=generate_diff_with_comments(old_product,product_code_with_comments)

    def test(self,new_test):
        try:
            self.environment.switch()
            self.environment.configure()
            self.environment.update_test(new_test)
            state, description, message = self.environment.test()
            return state, message
        except Exception as e:
            return 0,e
    
    def find_string_in_file(self, file_path, target_string):
        with open(file_path, 'r', encoding='utf-8') as file:
            lines = file.readlines()
        target_lines = target_string.splitlines()
        num_target_lines = len(target_lines)
        for i in range(len(lines)):

            if target_lines[0] in lines[i]:
                print(lines[i])
                flag=1
                for j in range(i,i+num_target_lines):
                    if target_lines[j-i] in lines[j]:
                        flag*=1
                if flag:
                    return i+1,i+num_target_lines
        return None, None

    def generate(self):
        self.llm.clear_history()
        prompt_environment = jinja2.Environment(loader=jinja2.FileSystemLoader("core/prompts/"))
        template = prompt_environment.get_template("init_generate.jinja2")
        context = {
            "old_product_diff": self.old_product_diff,
            "old_test_with_comments": self.test_code_with_comments,
            "sampled_product": self.sampled_product,
            "sampled_test": self.sampled_test,
            "import_info": self.import_info,
            "class_initialization": self.class_initialization,
            "previous_method": self.previous_method,
            "calling_context": self.calling_context
        }
        prompt = template.render(context)
        self.llm.append_user_message(prompt)
        
        round = 6
        new_test_buffer, state_buffer ,coverage_buffer= None,-1,None
        for _ in range(round):
            response,err = self.llm.parse_java_response(self.llm.query())
            if response is None:
                self.llm.append_user_message(
                    INVALID_JAVA_OBJECT_MESSAGE
                )
                round += 1
                continue
            if "@Test" not in response:
                self.llm.append_user_message(
                    VIOLATED_JAVA_FORMAT_MESSAGE
                )
                round += 1
                continue
            
            new_test = response
            state, message = self.test(new_test)

            if state_buffer<state:
                new_test_buffer=new_test
                state_buffer=state
                coverage_buffer=self.environment.generate_coverage

            if state!=3:
                error_locator_agent=Error_Locator(
                    file_path=self.test_file_path,
                    target_method=new_test,
                    error_message=message,
                    locate_llm=LLMFactory.create(self.llm_config)
                )
                
                if state==0 or state==1:
                    error_content=error_locator_agent.locate()
                else:
                    start, end = self.find_string_in_file(f"{JAVA_REPO_PATH}/{self.repo}/{self.product_file_path}", self.new_product)
                    error_content=error_locator_agent.get_uncovered_lines(self.repo,self.module_product,self.package_product,self.class_product,start, end)

                error_analysis = ""
                try:
                    error_analyzer = Error_message_analyse(
                        old_product=self.old_product,
                        new_product=self.new_product,
                        old_test=self.test_code_with_comments,
                        new_test=new_test,
                        error_message=message,
                        file_path=self.test_file_path,
                        generate_llm=LLMFactory.create(self.llm_config),
                    )
                    explanation, advice = error_analyzer.generate()
                    if explanation or advice:
                        error_analysis = f"Root Cause Analysis:\n{explanation}\n\nRepair Advice:\n{advice}"
                except Exception:
                    error_analysis = ""

                compile_error=None
                unit_test_failure=None
                uncover=None
                if state==0:
                    compile_error=1
                elif state==1:
                    unit_test_failure=1
                else:
                    uncover=1
                prompt_environment = jinja2.Environment(loader=jinja2.FileSystemLoader("core/prompts/"))
                template = prompt_environment.get_template("feedback.jinja2")
                context = {
                    "compile_error": compile_error,
                    "unit_test_failure":unit_test_failure,
                    "uncover":uncover,
                    "error_message":message,
                    "error_content":error_content,
                    "error_analysis":error_analysis,
                }
                prompt = template.render(context)
                self.llm.append_user_message(prompt)
                continue
            else:
                return new_test, state, self.environment.generate_coverage
        return new_test_buffer, state_buffer ,coverage_buffer
