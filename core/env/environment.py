import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import signal
from tqdm import trange
import xml.etree.ElementTree as ET
from core.utils.maven_diagnostics import compiler_diagnostics, retry_unforked_diagnostics
from xml.dom import minidom

from codebleu import calc_codebleu
from lxml import html
from dotenv import load_dotenv
load_dotenv()
JAVA_REPO_PATH = os.getenv("JAVA_REPO_PATH")


def run_candidate_test(command, timeout):
    """Bound the entire Maven process group, including forked test JVMs."""
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, errors='replace', start_new_session=True)
    try:
        output, _ = process.communicate(timeout=timeout)
        return subprocess.CompletedProcess(command, process.returncode, output), False
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        output, _ = process.communicate()
        return subprocess.CompletedProcess(command, process.returncode, output), True
    except BaseException:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.communicate()
        raise

class Environment:
    root = os.getcwd()
    environment=JAVA_REPO_PATH

    def __init__(self):
        self.project = None
        self.commit = None

        self.module_product = None
        self.module_test = None
        self.package_product = None
        self.package_test = None
        self.class_product = None
        self.class_test = None

        self.source_test = None
        self.target_test = None
        self.unit = None
        self.cover = None

        self.package_product_dot = None
        self.package_test_dot = None

        self.source_class_test = None
        self.target_class_test = None
        self.unit_package_class_test = None
        self.cover_class_product = None
        self.cover_jacoco = None

        self.coverage = None
        self.console = None

        self.product_info = None
        self.test_info = None

        self.generate_coverage=None
        self.reference_match = None

    def set(self, project, commit, product_info, test_info,
            module_product, module_test, package_product, package_test, class_product, class_test,
            source_test, target_test, unit, cover, console):

        self.project = project
        self.commit = commit

        self.module_product = module_product
        self.module_test = module_test
        self.package_product = package_product
        self.package_test = package_test
        self.class_product = class_product
        self.class_test = class_test

        self.source_test = source_test
        self.target_test = target_test
        self.unit = unit
        self.cover = cover

        self.package_product_dot = ".".join(self.package_product.split("/"))
        self.package_test_dot = ".".join(self.package_test.split("/"))

        self.source_class_test = "/".join([
            self.module_test, self.source_test, self.package_test, self.class_test + ".java"])
        self.target_class_test = "/".join([
            self.module_test, self.target_test, self.package_test, self.class_test + ".class"])
        self.unit_package_class_test = "/".join([
            self.module_test, self.unit, ".".join([self.package_test_dot, self.class_test, "txt"])])
        self.cover_class_product = "/".join([
            self.module_product, self.cover, self.package_product_dot, self.class_product + ".html"])
        self.cover_jacoco = "/".join([
            self.module_product, self.cover, "jacoco.csv"])

        self.product_info=product_info
        self.test_info=test_info
        self.coverage=0.0
        self.generate_coverage=0.0

        self.console = console
        self.console.printb("=" * 20)
        self.console.printb(f"Let's Test {self.project} {self.commit}!")
        self.console.printb("=" * 20)

    def status(self):
        os.chdir("/".join([self.environment, self.project]))
        command = "git status"
        op = os.popen(command)
        op.close()
        os.chdir(self.root)

    def switch(self):
        self._checkout(self.commit)

    def _checkout(self, revision):
        if not re.fullmatch(r'[0-9a-fA-F]{40}\^?', revision):
            raise ValueError('Subject revision must be a full commit hash, optionally followed by ^')
        for command in (['git', 'reset', '--hard'], ['git', 'checkout', '-f', revision]):
            result = subprocess.run(command, cwd=Path(self.environment) / self.project,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, errors='replace', check=False)
            if result.returncode:
                raise RuntimeError(f'Subject checkout failed (exit {result.returncode}): {result.stdout[-4000:]}')
    
    def switch_old(self):
        self._checkout(self.commit + '^')

    def add_jacoco_for_maven(self,pom_path):
        try:
            tree = ET.parse(pom_path)
            root = tree.getroot()
        except ET.ParseError as e:
            print(f"Error parsing pom.xml: {e}")
            return
        ns = {'mvn': 'http://maven.apache.org/POM/4.0.0'}
        ET.register_namespace('', ns['mvn'])
        build = root.find('mvn:build', ns)
        if build is None:
            build = ET.SubElement(root, '{%s}build' % ns['mvn'])
        plugins = build.find('mvn:plugins', ns)
        if plugins is None:
            plugins = ET.SubElement(build, '{%s}plugins' % ns['mvn'])
        for plugin in plugins.findall('mvn:plugin', ns):
            artifact_id = plugin.find('mvn:artifactId', ns)
            if artifact_id is not None and artifact_id.text == 'jacoco-maven-plugin':
                print("JaCoCo plugin already exists in pom.xml")
                return
        jacoco_plugin = ET.SubElement(plugins, '{%s}plugin' % ns['mvn'])
        ET.SubElement(jacoco_plugin, '{%s}groupId' % ns['mvn']).text = 'org.jacoco'
        ET.SubElement(jacoco_plugin, '{%s}artifactId' % ns['mvn']).text = 'jacoco-maven-plugin'
        ET.SubElement(jacoco_plugin, '{%s}version' % ns['mvn']).text = '0.8.7'
        executions = ET.SubElement(jacoco_plugin, '{%s}executions' % ns['mvn'])
        execution1 = ET.SubElement(executions, '{%s}execution' % ns['mvn'])
        ET.SubElement(execution1, '{%s}id' % ns['mvn']).text = 'default-prepare-agent'
        goals1 = ET.SubElement(execution1, '{%s}goals' % ns['mvn'])
        ET.SubElement(goals1, '{%s}goal' % ns['mvn']).text = 'prepare-agent'
        execution2 = ET.SubElement(executions, '{%s}execution' % ns['mvn'])
        ET.SubElement(execution2, '{%s}id' % ns['mvn']).text = 'default-report'
        ET.SubElement(execution2, '{%s}phase' % ns['mvn']).text = 'test'
        goals2 = ET.SubElement(execution2, '{%s}goals' % ns['mvn'])
        ET.SubElement(goals2, '{%s}goal' % ns['mvn']).text = 'report'
        rough_string = ET.tostring(root, encoding='utf-8', method='xml')
        reparsed = minidom.parseString(rough_string)
        pretty_xml = reparsed.toprettyxml(indent="    ", encoding='utf-8')
        pretty_xml = b'\n'.join([line for line in pretty_xml.splitlines() if line.strip()])
        try:
            with open(pom_path, 'wb') as f:
                f.write(pretty_xml)
        except IOError as e:
            print(f"Error writing to pom.xml: {e}")

    def configure(self):
        destination_file_path = os.path.join(self.environment, self.project,"pom.xml")
        self.add_jacoco_for_maven(destination_file_path)

    def back_method(self, new_test, old_test):
        test_file = open("/".join([self.environment, self.project, self.source_class_test]), mode="r", encoding="utf-8")
        code_test = test_file.read()
        test_file.close()
        code_test = code_test.replace(new_test, old_test)
        test_file = open("/".join([self.environment, self.project, self.source_class_test]), mode="w", encoding="utf-8")
        char_num = test_file.write(code_test)
        test_file.close()

    def update_test(self,generate_test):
        test_file_path="/".join([self.environment,self.project,self.source_class_test])
        with open(test_file_path,'r') as f:
            code_test=f.read()
        # Python reads source files with universal newlines, whereas some
        # benchmark entries retain CRLF or CR line endings in JSON.
        reference = self.test_info["new_code"].replace('\r\n', '\n').replace('\r', '\n')
        count = code_test.count(reference) if reference else 0
        if not reference or count > 1:
            raise ValueError('Expected the target reference test exactly once before replacing it')
        if count == 1:
            code_test = code_test.replace(reference, generate_test, 1)
            self.reference_match = {'mode': 'exact', 'reference_mismatch': False}
        else:
            from core.env.method_locator import locate_test_method
            try:
                start, end = locate_test_method(code_test, reference, self.class_test)
            except ValueError as exc:
                raise ValueError('Expected the target reference test exactly once before replacing it; '
                                 f'could not locate a unique test method: {exc}') from exc
            actual = code_test[start:end]
            self.reference_match = {
                'mode': 'unique_test_signature', 'reference_mismatch': True,
                'reference_sha256': hashlib.sha256(reference.encode('utf-8')).hexdigest(),
                'source_method_sha256': hashlib.sha256(actual.encode('utf-8')).hexdigest(),
            }
            code_test = code_test[:start] + generate_test + code_test[end:]
        with open(test_file_path,'w') as f:
            f.write(code_test)
    
    def update_old_test(self,generate_test):
        test_file_path="/".join([self.environment,self.project,self.source_class_test])
        with open(test_file_path,'r') as f:
            code_test=f.read()
        code_test=code_test.replace(self.test_info["old_code"],generate_test)
        with open(test_file_path,'w') as f:
            f.write(code_test)
        
    def update_product(self,generate_product):
        product_file_path="/".join([self.environment,self.project,self.product_info["filename"]])
        with open(product_file_path,'r') as f:
            code_product=f.read()
        code_product=code_product.replace(self.product_info["new_code"],generate_product)
        with open(product_file_path,'w') as f:
            f.write(code_product)

    def get_init_test_res(self):
        try:
            self.generate_coverage = 0.0
            os.chdir("/".join([self.environment, self.project]))
            self.console.printb("get init test result")
            clean = subprocess.run(['mvn', 'clean'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, errors='replace', check=False)
            if clean.returncode:
                raise RuntimeError(f'Maven clean failed (exit {clean.returncode}): {clean.stdout[-4000:]}')
            build = subprocess.run(['mvn', 'test', '-DfailIfNoTests=false', '-Dtest=' + '/'.join([self.package_test, self.class_test])],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace', check=False)
            result = build.stdout

            # compile error
            if not os.path.exists(self.target_class_test):
                if not re.search(r'COMPILATION ERROR|Compilation failure', result, re.IGNORECASE):
                    raise RuntimeError(f'Maven failed before compiling the target test (exit {build.returncode}): {result[-4000:]}')
                state = 0
                description = "compile error"
                # collect the compile error messages, parse the compile error messages from the java compiler output
                message = compiler_diagnostics(result)
            # compile success
            else:
                # read the unit test result, collect the unit test messages
                report_file = open(self.unit_package_class_test, mode='r', encoding="utf-8")
                report = report_file.read()
                report_file.close()

                # unit test failure
                if "FAILURE" in report:
                    state = 1
                    description = "unit test failure"
                    message = report
                # unit test success
                else:
                    if build.returncode:
                        raise RuntimeError(f'Maven failed despite a non-failing target report (exit {build.returncode}): {result[-4000:]}')
                    executed = re.search(r'Tests run:\s*(\d+)', report)
                    skipped = re.search(r'Skipped:\s*(\d+)', report)
                    if not executed or int(executed.group(1)) == 0 or (skipped and int(skipped.group(1)) >= int(executed.group(1))):
                        raise RuntimeError('Target test report has no executed, non-skipped tests')
                    # read the coverage test result, collect the coverage messages
                    coverage_file = open(self.cover_jacoco, mode="r", encoding="utf-8")
                    coverage_csv = csv.reader(coverage_file)
                    coverage = 0.0
                    for row in coverage_csv:
                        if row[1] == self.package_product_dot and row[2] == self.class_product:
                            # branch coverage
                            # line_missed = int(row[5])
                            # line_covered = int(row[6])
                            # line coverage
                            line_missed = int(row[7])
                            line_covered = int(row[8])
                            line_coverage = line_covered / (line_missed + line_covered)
                            coverage = line_coverage
                            break
                    self.coverage = coverage
                    coverage_file.close()

                    # uncover
                    if coverage < self.coverage:
                        state = 2
                        description = "uncover, coverage：" + str(coverage)
                        # collect the coverage messages
                        tree = html.parse(self.cover_class_product)
                        xpath1 = '//td[@id="a0"]/a/text()'
                        element = tree.xpath(xpath1)
                        message = "uncover：" + str(element[0])
                    # cover
                    else:
                        state = 3
                        description = "pass, coverage：" + str(coverage)
                        message = ""
            self.console.printb(f"Get Initial State: {state}, Initial Coverage: {self.coverage}")
            return state, description, message
        except Exception as e:
            print(e)
            return 0, "initial validation error", str(e)
        finally:
            os.chdir(self.root)

    def test(self):
        self.generate_coverage=0.0
        os.chdir("/".join([self.environment, self.project]))
        try:
            return self._test_in_project()
        finally:
            os.chdir(self.root)

    def _test_in_project(self):
        self.console.printb("test update testcase")
        clean = subprocess.run(['mvn', 'clean'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, errors='replace', check=False)
        if clean.returncode:
            raise RuntimeError(f'Maven clean failed (exit {clean.returncode}): {clean.stdout[-4000:]}')
        timeout = int(os.getenv('COMMITUP_CANDIDATE_TIMEOUT', '120'))
        if timeout <= 0:
            raise ValueError('COMMITUP_CANDIDATE_TIMEOUT must be positive')
        build, timed_out = run_candidate_test(
            ['mvn', 'test', '-DfailIfNoTests=false', '-Dtest=' + '/'.join([self.package_test, self.class_test])], timeout)
        if timed_out:
            message = f'Candidate test execution timed out after {timeout} seconds; inspect loops and waiting for shared state.'
            self.console.printb(f'Update Got Unit Test Timeout: {message}')
            return 1, 'unit test timeout', message
        result = build.stdout

        # compile error
        if not os.path.exists(self.target_class_test):
            if not re.search(r'COMPILATION ERROR|Compilation failure', result, re.IGNORECASE):
                raise RuntimeError(f'Maven failed before compiling the target test (exit {build.returncode}): {result[-4000:]}')
            state = 0
            description = "compile error"
            # collect the compile error messages, parse the compile error messages from the java compiler output
            message = retry_unforked_diagnostics(result, Path.cwd(), '/'.join([self.package_test, self.class_test]))
            self.console.printb(f"Update Got Compile Error:\n{message}")
        # compile success
        else:
            # read the unit test result, collect the unit test messages
            report_file = open(self.unit_package_class_test, mode='r', encoding="utf-8")
            report = report_file.read()
            report_file.close()

            # unit test failure
            if "FAILURE" in report:
                state = 1
                description = "unit test failure"
                message = report
                self.console.printb(f"Update Got Unit Test Failure:\n{message}")
            # unit test success
            else:
                if build.returncode:
                    raise RuntimeError(f'Maven failed despite a non-failing target report (exit {build.returncode}): {result[-4000:]}')
                executed = re.search(r'Tests run:\s*(\d+)', report)
                skipped = re.search(r'Skipped:\s*(\d+)', report)
                if not executed or int(executed.group(1)) == 0 or (skipped and int(skipped.group(1)) >= int(executed.group(1))):
                    raise RuntimeError('Target test report has no executed, non-skipped tests')
                # read the coverage test result, collect the coverage messages
                coverage_file = open(self.cover_jacoco, mode="r", encoding="utf-8")
                coverage_csv = csv.reader(coverage_file)
                coverage = 0.0
                for row in coverage_csv:
                    if row[1] == self.package_product_dot and row[2] == self.class_product:
                        # branch coverage
                        # line_missed = int(row[5])
                        # line_covered = int(row[6])
                        # line coverage
                        line_missed = int(row[7])
                        line_covered = int(row[8])
                        line_coverage = line_covered / (line_missed + line_covered)
                        coverage = line_coverage
                        break
                coverage_file.close()
                self.generate_coverage=coverage

                # uncover
                if coverage < self.coverage:
                    state = 2
                    description = "uncover, coverage:" + str(coverage)
                    # collect the coverage messages
                    tree = html.parse(self.cover_class_product)
                    xpath1 = '//td[@id="a0"]/a/text()'
                    element = tree.xpath(xpath1)
                    message = "uncover:" + str(element[0])
                    self.console.printb(f"Update Got Uncover:\n{message}")
                # cover
                else:
                    state = 3
                    description = "pass, coverage：" + str(coverage)
                    message = ""
                    self.console.printb(f"Update Success with coverage :{coverage}")
        return state, description, message

    def get_codeBLEU(self,generate_test):
        result = calc_codebleu([self.test_info["new_code"]], [generate_test], lang="java", weights=(0.25, 0.25, 0.25, 0.25), tokenizer=None)["codebleu"]
        return result
