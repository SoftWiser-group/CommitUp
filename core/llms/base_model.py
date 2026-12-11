from abc import abstractmethod
from dataclasses import dataclass
from typing import Optional, List, Literal
import pyjson5 as json5
import re
from core.console import get_boxed_console


@dataclass
class FunctionCall:
    name: Optional[str] = None
    arguments: Optional[str] = None
    reasoning: Optional[str] = None
    pycode: Optional[str] = None

    def to_json(self):
        obj = {}
        if self.name is not None:
            obj["name"] = self.name
        if self.arguments is not None:
            obj["arguments"] = self.arguments
        if self.reasoning is not None:
            obj["reasoning"] = self.reasoning
        if self.pycode is not None:
            obj["pycode"] = self.pycode
        return obj if len(obj) != 0 else None


@dataclass
class ChatMessage:
    role: Literal["user", "assistant", "system", "function"]
    content: str = None
    name: Optional[str] = None
    function_call: Optional[FunctionCall] = None

    def to_json(self):
        obj = {
            'role': self.role,
            'content': ''
        }
        if self.content is not None:
            obj["content"] = self.content
        if self.name is not None:
            obj["name"] = self.name
        if self.function_call is not None:
            obj["function_call"] = self.function_call.to_json()
        return obj


class BaseLLM:
    DEBUG_OUTPUT_SYSTEM_COLOR = "red"
    DEBUG_OUTPUT_ASSISTANT_COLOR = "yellow"
    DEBUG_OUTPUT_USER_COLOR = "blue"
    DEBUG_OUTPUT_FUNCTION_COLOR = "green"

    def __init__(self, *, debug_mode=False, temperature=0, sample=1, top_p=1,max_tokens=4096) -> None:
        self.history = []
        self.debug_mode = debug_mode
        self.console = get_boxed_console(debug_mode=debug_mode)
        self.temperature = temperature
        self.sample = sample
        self.top_p=top_p
        self.max_tokens = max_tokens

    def is_debug_mode(self):
        return self.debug_mode

    def destroy(self):
        pass

    def query(self) -> str:
        r = self.do_query()
        self.append_assistant_message(r)
        return r

    def get_history(self) -> List[ChatMessage]:
        return self.history

    def clear_history(self):
        self.history = []

    def append_system_message(self, content: str):
        self.append_message(ChatMessage(
            role="system", content=content
        ))

    def append_user_message(self, content: str):
        self.append_message(ChatMessage(
            role="user", content=content
        ))

    def append_assistant_message(self, content: str):
        self.append_message(ChatMessage(
            role="assistant", content=content
        ))

    def append_message(self, message: ChatMessage):
        color = {
            'system': BaseLLM.DEBUG_OUTPUT_SYSTEM_COLOR,
            'user': BaseLLM.DEBUG_OUTPUT_USER_COLOR,
            'function': BaseLLM.DEBUG_OUTPUT_FUNCTION_COLOR,
            'assistant': BaseLLM.DEBUG_OUTPUT_ASSISTANT_COLOR,
        }[message.role]
        if message.role == "assistant" and message.function_call is not None:
            fn_reason = message.function_call.reasoning
            fn_name = message.function_call.name
            fn_args = message.function_call.arguments
            formatted_message = f"{fn_reason}\n\nCall Function:{fn_name}(**){fn_args}"
        else:
            formatted_message = message.content
        self.console.printb(
            formatted_message,
            title=message.role.capitalize(),
            background=color
        )
        self.history.append(message)

    @staticmethod
    def parse_json_response(r, drop_newline_symbol=True):
        try:
            if r == "Inputs tokens out of max length":
                raise Exception('Inputs tokens out of max length')
            json_pattern = r'```json(.*?)```'
            match = re.search(json_pattern, r, re.DOTALL)
            
            if match:
                content = match.group(1).strip()
                if drop_newline_symbol:
                    content = content.replace('\n', ' ')
                return json5.loads(content), None
            
            if '{' not in r:
                raise Exception('Missing the left, matching curly brace({)')
            if '}' not in r:
                raise Exception('Missing the right, matching curly brace(})')
            r = r[r.find('{'):r.rfind('}') + 1]
            if drop_newline_symbol:
                r = r.replace('\n', ' ')
            return json5.loads(r), None
        except Exception as e:
            return None, getattr(e, 'message', str(e))

    @staticmethod
    def parse_markdown_response(r, drop_newline_symbol=False):
        try:
            if r == "Inputs tokens out of max length":
                raise Exception('Inputs tokens out of max length')
            markdown_pattern = r'```markdown(.*?)```'
            match = re.search(markdown_pattern, r, re.DOTALL)
            
            if match:
                content = match.group(1).strip()
                if drop_newline_symbol:
                    content = ' '.join(content.split())
                    return content, None
                else:
                    lines = content.splitlines()
                    return lines, None
            else:
                raise Exception("No markdown code block found in the response")
                
        except Exception as e:
            return None, getattr(e, 'message', str(e))

    @staticmethod
    def parse_java_response(r, drop_newline_symbol=False):
        try:
            if r == "Inputs tokens out of max length":
                raise Exception('Inputs tokens out of max length')
            # A model may echo an example fence before its real code, including
            # nested opening fences. Look ahead so each opening is considered.
            matches = list(re.finditer(r'(?=```java(?![\w])[ \t]*(?:\r?\n)?(.*?)```)', r, re.DOTALL | re.IGNORECASE))
            if matches:
                candidates = [match.group(1).strip() for match in matches]
                content = next((item for item in candidates if '@Test' in item), candidates[0])
                if drop_newline_symbol:
                    content = ' '.join(content.split())
                    return content, None
                else:
                    return content, None
            else:
                raise Exception("No java code block found in the response")
                
        except Exception as e:
            return None, getattr(e, 'message', str(e))
    

    @abstractmethod
    def do_query(self) -> str:
        pass
