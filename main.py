import json
import time
from pathlib import Path
from uuid import uuid4 as uuid
from argparse import ArgumentParser, BooleanOptionalAction
from dotenv import load_dotenv
import os
from core.llms.llm_factory import SupportLLM,LLMConfig,LLMFactory
from core.console import BoxedconsoleConfigs,get_boxed_console

load_dotenv()
JAVA_REPO_PATH = os.getenv("JAVA_REPO_PATH")
ROOT_PATH = os.getenv("ROOT_PATH")
RERANKER_PATH = os.getenv("RERANKER_PATH")

def parse_args():
    parser = ArgumentParser()
    parser.add_argument('-m',"--model",required=True,choices=SupportLLM.values())
    parser.add_argument('-t',"--temperature",default=0,type=float)
    parser.add_argument('--debug', action=BooleanOptionalAction, default=True)
    parser.add_argument('--semantic-alignment', action='store_true', help='Enable experimental semantic planning and assertion guard')
    parser.add_argument('--output-dir', type=Path, help='Write this invocation to a new, explicit output directory')

    parser.add_argument('-si','--start-index',default=0,type=int)
    parser.add_argument('-ei','--end-index',default=None,type=int)
    args = parser.parse_args()
    return args 

def load_args(args: ArgumentParser):
    model_name = args.model
    start_index = args.start_index
    end_index = args.end_index
    from data.load_data import load_data
    benchmark=load_data()
    model=SupportLLM(model_name)
    llm_config=LLMConfig(model,temperature=args.temperature,debug_mode=args.debug)

    return llm_config, start_index, end_index, benchmark


def require_valid_initial_test(result):
    state, description, message = result
    if state != 3:
        raise RuntimeError(f'Initial validation failed (state {state}): {description}: {message}')


def get_commit_summary(case):
    return case.get('summary_commit') or 'Not provided.'


def semantic_plan_failure_info(error):
    """Represent an exhausted semantic plan as a method failure, not a crash."""
    return {
        "new_test": None, "state": -2, "line_coverage": None,
        "semantic_alignment": True, "failure_reason": "semantic_plan_invalid",
        "failure_detail": str(error), "reference_test_match": None,
    }

def main():
    args = parse_args()
    llm_config, start_index, end_index, benchmark=load_args(args)
    debug_out_dir = args.output_dir.resolve() if args.output_dir else Path(__file__).parent / 'run_logs' / f"benchmark__{uuid()}"
    debug_out_dir.mkdir(parents=True)

    all_codebleu=[]
    for case_offset,case in enumerate(benchmark[start_index:end_index]):
        case_index = start_index+case_offset
        instance_id=case["instance_id"]
        project=case["project"]
        repo=case["repo"]
        commit=case["commit"]
        # Most benchmark records do not contain a generated summary.
        summary_commit=get_commit_summary(case)

        product_info=case["product_info"]
        test_info=case["test_info"]

        module_product=case["module_product"]
        module_test=case["module_test"]
        package_product=case["package_product"]
        package_test=case["package_test"]
        class_product=case["class_product"]
        class_test=case["class_test"]
        source_test=case["source_test"]
        target_test=case["target_test"]
        unit=case["unit"]
        cover=case["cover"]

        BoxedconsoleConfigs.out_dir=debug_out_dir / f"{case_index}__{instance_id}"
        BoxedconsoleConfigs.out_dir.mkdir(parents=True)
        if args.debug:
            print('='*100)
            print("Index        :",f"{case_index}__{instance_id}")
            print("Repo Commit  :",commit)
            print("Logging      :",BoxedconsoleConfigs.out_dir)
        
        console_box = get_boxed_console(
            box_title="CommitUp",
            box_bg_color='grey50',
            debug_mode=args.debug
        )
        from components import set_test_environment
        environment=set_test_environment(case,console_box)
        environment.switch()
        environment.configure()
        require_valid_initial_test(environment.get_init_test_res())
        case["init_coverage"]= environment.coverage
        print(f"The init coverage is {environment.coverage}")

        from components import intent_analysis
        production_filename=product_info["filename"]
        production_code_with_comments,test_code_with_comments=intent_analysis(
            product_info["old_code"],
            product_info["new_code"],
            test_info["old_code"],
            commit_message=summary_commit,
            file_path=f"{repo}/{production_filename}",
            llm_config=llm_config
        )
        console_box.printb(f"Production Code with Comments:\n{production_code_with_comments}\nTest Code with Comments:\n{test_code_with_comments}\n")

        from components import get_test_context,get_calling_context
        calling_context=get_calling_context(case,llm_config)
        console_box.printb(f"Calling Context:\n{calling_context}\n")
        test_filename=test_info["filename"]
        imports,initialization,previous_method=get_test_context(
            test_filename=f"{JAVA_REPO_PATH}/{repo}/{test_filename}",
            test_code=test_info["old_code"]
        )

        from components import retrieve
        sample_product_diff,sample_test_diff = retrieve(case)
        console_box.printb(f"Find Similar Co-evolution Pair:\nProduction Diff:\n{sample_product_diff}\nTest Diff:\n{sample_test_diff}\n")
    
        from components import generate_with_feedback
        semantic_plan = None
        if args.semantic_alignment:
            from core.semantic_alignment.pipeline import create_plan, SemanticPlanError
            from core.semantic_alignment.api_context import referenced_field_source, related_public_method_source, dependency_implementation_source
            import javalang
            try:
                production_file = Path(JAVA_REPO_PATH) / repo / production_filename
                production_context = (referenced_field_source(product_info['new_code'], production_file) + '\n' +
                                      related_public_method_source(test_info['old_code'], production_file) + '\n' +
                                      dependency_implementation_source(product_info['new_code'], production_file))
            except (OSError, ValueError, IndexError, javalang.parser.JavaSyntaxError, javalang.tokenizer.LexerError):
                production_context = ''
            try:
                semantic_plan = create_plan(case, LLMFactory.create(llm_config),
                                            test_setup=initialization, production_context=production_context)
            except SemanticPlanError as exc:
                # This is a method outcome, not an infrastructure error. Keep
                # it in the denominator and retain the full interaction log.
                case["generate_info"] = semantic_plan_failure_info(exc)
                with open(f"{debug_out_dir}/{case_index}__{instance_id}/result.json", 'w') as result_file:
                    json.dump(case, result_file, indent=2)
                continue
            (BoxedconsoleConfigs.out_dir / 'semantic_plan.json').write_text(
                semantic_plan.model_dump_json(indent=2), encoding='utf-8')
        new_test,state,coverage=generate_with_feedback(
            case=case,
            environment=environment,
            generate_llm_config=llm_config,
            product_code_with_comments=production_code_with_comments,
            test_code_with_comments=test_code_with_comments,
            sample_product=sample_product_diff,
            sample_test=sample_test_diff,
            import_info=imports,
            class_initialization=initialization,
            previous_method=previous_method,
            calling_context=calling_context,
            semantic_plan=semantic_plan,
        )
        console_box.printb(f"New Test Code :\n{new_test}\n")
        
        with open(f"{debug_out_dir}/{case_index}__{instance_id}/result.json",'w') as result_file:
            generate_info={}
            generate_info["new_test"]=new_test
            generate_info["state"]=state
            generate_info["line_coverage"]=coverage
            generate_info["semantic_alignment"]=args.semantic_alignment
            generate_info["reference_test_match"]=environment.reference_match
            case["generate_info"]=generate_info
            json.dump(case,result_file,indent=2)

if __name__ == "__main__":
    main()
