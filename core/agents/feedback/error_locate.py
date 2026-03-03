import re
import sys
from core.agents.base_agent import BaseAgent
from core.llms.base_model import BaseLLM
from core.llms.llm_factory import LLMConfig,LLMFactory,SupportLLM
import jinja2
from lxml import html
from dotenv import load_dotenv
import os

load_dotenv()
JAVA_REPO_PATH = os.getenv("JAVA_REPO_PATH")

INVALID_MARKDOWN_OBJECT_MESSAGE = """\
**FAILURE** : Your response is not a valid Markdown object.
Your response should strictly do follow the following format:
```markdown
path/to/file:<line number>
a.java:11
...
```
Please fix the above shown issues and response again.
## Your Response ##
"""

INVALID_FILE_MESSAGE="""\
**FAILURE** : {error_message}
Your response should strictly do follow the following format:
```markdown
path/to/file:<line number>
a.java:11
...
```
Please fix the above shown issues and response again.
## Your Response ##
"""


class Error_Locator():
    def __init__(
        self,
        file_path:str,
        target_method:str,
        error_message:str,
        locate_llm: BaseLLM,
        *args, **kwargs
    ):
        self.max_chat_round=3
        self.llm=locate_llm
        self.file_path=file_path
        self.target_method=target_method
        self.error_message = error_message

    def read_nth_line(self,filepath,line_number):
        try:
            with open(filepath, 'r', encoding='utf-8') as file:
                lines = file.readlines()
            if line_number <= len(lines):
                return lines[line_number - 1].strip(),True
            else:
                return f"File {filepath} Not Have Line {line_number}",False
        except FileNotFoundError:
            return f"File {filepath} Not exist,The File should be {self.file_path}",False
        except Exception as e:
            return f"Error：{e}",False

    def get_uncovered_lines(self,repo, module_product, package_product, class_product,start_index,end_index):
        try:
            package_product_dot = ".".join(package_product.split("/"))
            cover_class_product = "/".join([
                module_product, "target/site/jacoco", package_product_dot, class_product + ".java.html"])
            report_path = f"{JAVA_REPO_PATH}/{repo}/{cover_class_product}"
            tree = html.parse(report_path)
            spans = tree.xpath("//span[contains(@class,'nc')]")
            missed_lines = []
            for span in spans:
                line_id = span.get("id")
                if line_id and len(line_id) > 1 and line_id[1:].isdigit():
                    line_number = line_id[1:]
                    code_content = (span.text_content() or "").strip()
                    missed_lines.append({"line_number": line_number, "code": code_content})

            miss_lines_content=""
            for missed_line in missed_lines:
                if start_index is not None and end_index is not None and int(missed_line['line_number'])>=int(start_index) and int(missed_line['line_number'])<=int(end_index):
                    miss_lines_content+=f"Line {missed_line['line_number']} (Not Covered): {missed_line['code']}\n"
            return miss_lines_content
        except Exception as e:
            print(e)
            return ""


    def locate(self):
        self.llm.clear_history()
        environment = jinja2.Environment(loader=jinja2.FileSystemLoader("core/prompts/"))
        template = environment.get_template("error_locate.jinja2")
        context = {
            "file_path": self.file_path,
            "target_method": self.target_method,
            "error_message": self.error_message,
        }
        prompt = template.render(context)
        self.llm.append_user_message(prompt)

        for _ in range(self.max_chat_round):
            response,err_msg = self.llm.parse_markdown_response(self.llm.query())
            if response is None:
                self.llm.append_user_message(
                    INVALID_MARKDOWN_OBJECT_MESSAGE
                )
                continue
            result=""
            file_error_message=""
            try:
                for file_line_pair in response:
                    filepath,line=file_line_pair.split(':')
                    content,state=self.read_nth_line(filepath,int(line))
                    if state:
                        result=result+f"{line}|{content}\n"
                    else:
                        file_error_message=file_error_message+content+'\n'
                if file_error_message=="":
                    return result
                else:
                    self.llm.append_user_message(
                        INVALID_FILE_MESSAGE.format(
                            error_message=file_error_message
                        )
                    )
                    continue
            except:
                return ""
        return ""
