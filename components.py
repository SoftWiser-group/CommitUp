import os
from pathlib import Path
import json
import warnings
from core.llms.llm_factory import LLMFactory,LLMConfig
from main import JAVA_REPO_PATH

def intent_analysis(
    old_product: str,
    new_product: str,
    old_test: str,
    commit_message:str,
    file_path:str,
    llm_config: LLMConfig,
):
    from core.agents.intent_analysis.production_code_intent import Production_code_intent_agent
    production_code_intent_llm=LLMFactory.create(llm_config)
    production_code_intent_agent=Production_code_intent_agent(
        old_product,
        new_product,
        commit_message,
        file_path,
        production_code_intent_llm
    )
    production_code_with_comments=production_code_intent_agent.assert_comments()
    from core.agents.intent_analysis.test_code_intent import Test_code_intent_agent
    test_code_intent_llm=LLMFactory.create(llm_config)
    test_code_intent_agent=Test_code_intent_agent(
        old_product,
        production_code_with_comments,
        old_test,
        test_code_intent_llm
    )
    test_code_with_comments=test_code_intent_agent.assert_comments()
    return production_code_with_comments,test_code_with_comments

def get_test_context(
    test_filename:str,
    test_code:str
):
    from core.agents.test_context.get_test_context import extract_imports_from_java_file,extract_initialization,extract_method_name_from_source,get_previous_method
    imports=extract_imports_from_java_file(test_filename)
    initialization=extract_initialization(test_filename)
    method_name=extract_method_name_from_source(test_code)
    previous = get_previous_method(test_filename,method_name)
    previous_method = previous[1] if previous is not None else ''
    return imports,initialization,previous_method

def get_calling_context(
    case:dict,
    llm_config: LLMConfig
):
    from core.agents.calling_context.get_calling_map import get_all_callmap
    from core.agents.test_context.get_test_context import extract_method_name_from_source,get_method_start_end_lines
    from core.agents.calling_context.calling_method_choose import Calling_method_choose_agent
    try:
        get_all_callmap(case)
    except FileNotFoundError as exc:
        warnings.warn(f'Calling context unavailable for {case["instance_id"]}: {exc}', RuntimeWarning)
        return ''
    finally:
        os.chdir(Path(__file__).parent)
    with open(f"core/agents/calling_context/calling_map/json/{case['instance_id']}.json",'r') as fo:
        callmap=json.load(fo)
    function_name=extract_method_name_from_source(case["product_info"]["new_code"])
    function_key=f"{case['package_product']}/{case['class_product']}/{function_name}".replace("/",".")
    candidate_methods=[]
    for key,value in callmap.items():
        if function_key in key:
            candidate_methods=value
            break
    if candidate_methods==[]:
        return ""
    else:
        calling_method_choose_agent=Calling_method_choose_agent(
            old_product=case["product_info"]["old_code"],
            new_product=case["product_info"]["new_code"],
            old_test=case["test_info"]["old_code"],
            possible_method_names=candidate_methods,
            generate_llm=LLMFactory.create(llm_config)
        )
        choosed_method=calling_method_choose_agent.choose()
        if choosed_method==[]:
            return ""
        else:
            calling_context_code=""
            for signature in choosed_method:
                s = signature.strip()
                if "(" not in s or ")" not in s:
                    raise ValueError(f"Invalid signature (missing parentheses): {signature}")
                head = s[:s.index("(")]
                parts = head.split(".")
                if len(parts) < 3:
                    raise ValueError(f"Invalid signature (too short): {signature}")
                method_name = parts[-1]
                class_name = parts[-2]
                package = ".".join(parts[:-2])
                file_name = f"{class_name}.java"
                path = package.replace(".", "/") + f"/{file_name}" if package else file_name

                repo=case["repo"]
                module_product=case["module_product"]
                method_file=f"{JAVA_REPO_PATH}/{repo}/{module_product}/src/main/java/{path}"
                start, end, src_code = get_method_start_end_lines(method_file, method_name)
                calling_context_code+=f"{src_code}\n\n"
            return calling_context_code

def retrieve(case):
    from core.rag.retrieve_ont_shot import retrieve_best_pair
    from core.utils.get_code_diff import generate_full_diff
    import os
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    from FlagEmbedding import FlagLLMReranker
    from main import RERANKER_PATH
    import torch

    device = os.getenv("RERANKER_DEVICE")
    if not device and torch.cuda.is_available():
        capability = torch.cuda.get_device_capability(0)
        architecture = f"sm_{capability[0]}{capability[1]}"
        supported = any(
            arch.startswith("sm_") and arch[3:].isdigit()
            and int(arch[3:]) // 10 == capability[0]
            and int(arch[3:]) % 10 <= capability[1]
            for arch in torch.cuda.get_arch_list()
        )
        if not supported:
            print(f"PyTorch does not support {architecture}; using CPU for reranking.")
            device = "cpu"
    reranker = FlagLLMReranker(RERANKER_PATH, use_fp16=device != "cpu", devices=device)
    database_path = Path(os.getenv('COMMITUP_RAG_DATABASE', 'core/rag/database.json'))
    with database_path.open(encoding='utf-8') as f:
        db=json.load(f)
    product_code_diff = generate_full_diff(case["product_info"]["old_code"],case["product_info"]["new_code"])
    retrieved_product_diff,retrieved_test_diff=retrieve_best_pair(product_code_diff,db,reranker)
    return retrieved_product_diff,retrieved_test_diff

def set_test_environment(case,console_box):
    from core.env.environment import Environment
    project_ = case["repo"]
    commit_ = case["commit"]
    
    module_product_ = case["module_product"]
    module_test_ = case["module_test"]
    package_product_ = case["package_product"]
    package_test_ = case["package_test"]
    class_product_ = case["class_product"]
    class_test_ = case["class_test"]

    source_test_ = case["source_test"]
    target_test_ = case["target_test"]
    unit_ = case["unit"]
    cover_ = case["cover"]

    product_info=case["product_info"]
    test_info=case["test_info"]
    environment = Environment()
    environment.set(
        project_, commit_,product_info,test_info,
        module_product_, module_test_, package_product_, package_test_, class_product_, class_test_,
        source_test_, target_test_, unit_, cover_, console_box)
    return environment


def generate_with_feedback(
    case,
    environment,
    generate_llm_config,
    product_code_with_comments,
    test_code_with_comments,
    sample_product,
    sample_test,
    import_info,
    class_initialization,
    previous_method,
    calling_context,
    semantic_plan=None,
):
    from main import JAVA_REPO_PATH
    from core.agents.update.generate_with_comments_and_reflection import Generate_with_comments_and_reflection
    repo=case["repo"]
    product_info=case["product_info"]
    test_info=case["test_info"]
    old_product = product_info["old_code"]
    new_product = product_info["new_code"]
    
    test_file_name=test_info["filename"]
    test_file_path=f"{JAVA_REPO_PATH}/{repo}/{test_file_name}"
    product_file_path=product_info["filename"]
    
    generate_with_comments_and_reflection_agent=Generate_with_comments_and_reflection(
        old_product=old_product,
        new_product=new_product,
        product_code_with_comments=product_code_with_comments,
        test_code_with_comments=test_code_with_comments,
        sampled_product=sample_product,
        sampled_test=sample_test,
        import_info=import_info,
        class_initialization=class_initialization,
        previous_method=previous_method,
        calling_context=calling_context,
        test_file_path=test_file_path,
        product_file_path=product_file_path,
        repo=repo,
        module_product = case["module_product"],
        package_product = case["package_product"],
        class_product = case["class_product"],
        environment=environment,
        generate_llm=LLMFactory.create(generate_llm_config),
        llm_config=generate_llm_config,
        semantic_plan=semantic_plan,
    )
    new_test,state,coverage=generate_with_comments_and_reflection_agent.generate()
    return new_test,state,coverage
