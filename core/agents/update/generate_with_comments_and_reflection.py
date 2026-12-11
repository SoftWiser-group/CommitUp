import json
import sys
import re
import jinja2
import javalang
from pathlib import Path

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
Return one Java fenced code block containing only the complete updated test method.
Do not include placeholders or nested code fences.
"""

VIOLATED_JAVA_FORMAT_MESSAGE = """\
**FAILURE** : Your responded do not contain the correct answer
Return one Java fenced code block containing the complete updated test method with its @Test annotation.
Do not include placeholders or nested code fences.
"""


def candidate_fingerprint(code):
    """Compare Java tokens, ignoring whitespace and comments, preserving literals."""
    return tuple((type(token).__name__, token.value) for token in javalang.tokenizer.tokenize(code))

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
        semantic_plan=None,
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
        self.semantic_plan=semantic_plan
        self.repo=repo
        self.module_product=module_product
        self.package_product=package_product
        self.class_product=class_product
        self.old_product_diff=generate_diff_with_comments(old_product,product_code_with_comments)

    def test(self,new_test):
        self.environment.switch()
        self.environment.configure()
        self.environment.update_test(new_test)
        state, description, message = self.environment.test()
        return state, message
    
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
        method_source = ''
        if self.semantic_plan is not None:
            from core.semantic_alignment.pipeline import guidance
            prompt += guidance(self.semantic_plan)
            from core.semantic_alignment.api_context import related_public_methods, related_public_method_source, dependency_implementation_source
            try:
                methods = related_public_methods(self.environment.test_info['old_code'],
                    Path(JAVA_REPO_PATH) / self.repo / self.product_file_path)
                method_source = related_public_method_source(self.environment.test_info['old_code'],
                    Path(JAVA_REPO_PATH) / self.repo / self.product_file_path)
                dependencies = dependency_implementation_source(self.new_product,
                    Path(JAVA_REPO_PATH) / self.repo / self.product_file_path)
                if dependencies:
                    method_source += ('\nPossible implementations (dynamic selection is not established):\n' + dependencies)
            except (OSError, ValueError, IndexError, javalang.parser.JavaSyntaxError, javalang.tokenizer.LexerError):
                methods = []
                method_source = ''
            if methods:
                prompt += ('\nPublic methods declared in the new production class with names related to old test calls: '
                           + ', '.join(methods) + '. Names alone do not establish behavioral equivalence.\n')
            if method_source:
                prompt += ('\nRelated public method declarations and bodies from the new production class; '
                           'use their implementation as evidence, and do not assume equivalence from names alone:\n'
                           + method_source + '\n')
        self.llm.append_user_message(prompt)
        
        round = 6
        new_test_buffer, state_buffer ,coverage_buffer= None,-1,None
        failed_candidates = {}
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
            if self.semantic_plan is not None:
                from core.semantic_alignment.pipeline import candidate_issue
                issue = candidate_issue(self.environment.test_info['old_code'], new_test)
                if issue:
                    self.environment.console.printb(f'Semantic guard rejected candidate: {issue}')
                    self.llm.append_user_message(issue)
                    continue
                key = candidate_fingerprint(new_test)
                if key in failed_candidates:
                    self.environment.console.printb('Semantic guard rejected a repeated failing candidate')
                    previous_state, previous_message, previous_execution_feedback = failed_candidates[key]
                    self.llm.clear_history()
                    self.llm.append_user_message(
                        'This candidate has the same Java tokens as an earlier failing candidate. '
                        'Produce a different, complete Java test method in a java code block. '
                        'Preserve the test intent and assertions; follow the actual diagnostic and available API. '
                        'Do not infer the resulting object type solely from a call to a combining method.\n'
                        f'Original test:\n{self.environment.test_info["old_code"]}\n'
                        f'Test imports and setup:\n{self.import_info}\n{self.class_initialization}\n'
                        f'Production change:\n{self.old_product_diff}\n'
                        f'Failed candidate:\n{new_test}\nFailure state: {previous_state}\n'
                        f'Actual diagnostic:\n{previous_message}\n{previous_execution_feedback}\n'
                        + guidance(self.semantic_plan) + '\nRelated public API source:\n' + method_source)
                    continue
            state, message = self.test(new_test)
            execution_details = ''
            compiler_evidence = ''
            if self.semantic_plan is not None and state == 0:
                from core.semantic_alignment.compiler_api_evidence import compiler_api_evidence
                compiler_evidence = compiler_api_evidence(
                    str(message), Path(self.environment.environment) / self.environment.project)
                if compiler_evidence:
                    self.environment.console.printb(compiler_evidence)
            if self.semantic_plan is not None and state == 1:
                from core.semantic_alignment.execution_feedback import execution_feedback
                source_path = (Path(self.environment.environment) / self.environment.project /
                               self.environment.source_class_test)
                try:
                    source = source_path.read_text(encoding='utf-8')
                except OSError:
                    source = None
                class_name = '.'.join([self.environment.package_test_dot, self.environment.class_test])
                execution_details = execution_feedback(str(message), new_test, source, class_name, self.semantic_plan)
                self.environment.console.printb(execution_details)
            if self.semantic_plan is not None and state != 3:
                failed_candidates[key] = (state, str(message), execution_details + '\n' + compiler_evidence)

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
                if self.semantic_plan is not None:
                    # The legacy template's `trim` filter treats None as the
                    # nonempty string "None", so runtime failures can be
                    # mislabeled as compilation errors. Keep the baseline
                    # prompt unchanged while correcting semantic feedback.
                    if state == 1:
                        prompt = prompt.replace(
                            'The test method you generated is incorrect and cannot be compiled by Java compiler. This is the error messages returned by the Java compiler.',
                            'The generated test class compiled, but its JUnit execution reported failures or errors. '
                            'Distinguish the target test from other failing tests.')
                    prompt = prompt.replace('You can try to delete or comment out the line where the failure occurred in your answer if you do not have the certain solutions. I will give you further feedback after your attempt.', '')
                    prompt += '\nDo not delete or comment out assertions merely to resolve errors. Preserve the original test intent.'
                    prompt += ('\nTreat the structured analysis as a hypothesis; prioritize actual compiler diagnostics '
                               'and API source. Names alone do not prove behavioral equivalence.\n'
                               + execution_details + '\n' + compiler_evidence + '\n' + guidance(self.semantic_plan) + '\nRelated public API source:\n' + method_source)
                self.llm.append_user_message(prompt)
                continue
            else:
                return new_test, state, self.environment.generate_coverage
        return new_test_buffer, state_buffer ,coverage_buffer
