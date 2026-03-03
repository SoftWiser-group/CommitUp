import json
import time
from pathlib import Path
from uuid import uuid4 as uuid
from argparse import ArgumentParser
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
    parser.add_argument('--debug',default=True,type=bool)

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

def main():
    args = parse_args()
    llm_config, start_index, end_index, benchmark=load_args(args)
    if args.debug:
        debug_out_dir = Path(__file__).parent / 'run_logs' / f"benchmark__{uuid()}"
        if not debug_out_dir.exists():
            debug_out_dir.mkdir(parents=True)

    all_codebleu=[]
    for case_offset,case in enumerate(benchmark[start_index:end_index]):
        case_index = start_index+case_offset
        instance_id=case["instance_id"]
        project=case["project"]
        repo=case["repo"]
        commit=case["commit"]
        summary_commit=case["summary_commit"]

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

        if args.debug:
            BoxedconsoleConfigs.out_dir=debug_out_dir / f"{case_index}__{instance_id}"
            BoxedconsoleConfigs.out_dir.mkdir(parents=True)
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
        environment.get_init_test_res()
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
            test_code=test_code_with_comments
        )

        from components import retrieve
        sample_product_diff,sample_test_diff = retrieve(case)
        console_box.printb(f"Find Similar Co-evolution Pair:\nProduction Diff:\n{sample_product_diff}\nTest Diff:\n{sample_test_diff}\n")
    
        from components import generate_with_feedback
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
        )
        console_box.printb(f"New Test Code :\n{new_test}\n")
        
        with open(f"{debug_out_dir}/{case_index}__{instance_id}/result.json",'w') as result_file:
            generate_info={}
            generate_info["new_test"]=new_test
            generate_info["state"]=state
            generate_info["line_coverage"]=coverage
            case["generate_info"]=generate_info
            json.dump(case,result_file,indent=2)

if __name__ == "__main__":
    main()
