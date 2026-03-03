import csv
import json
import os
from pathlib import Path
import re
from tqdm import trange
import xml.etree.ElementTree as ET
from xml.dom import minidom

from codebleu import calc_codebleu
from lxml import html
from dotenv import load_dotenv
load_dotenv()
JAVA_REPO_PATH = os.getenv("JAVA_REPO_PATH")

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
        os.chdir("/".join([self.environment, self.project]))
        command = "git reset --hard"
        op = os.popen(command)
        op.close()

        command = "git checkout -f " + self.commit
        op = os.popen(command)
        op.close()
        os.chdir(self.root)
    
    def switch_old(self):
        os.chdir("/".join([self.environment, self.project]))
        command = "git reset --hard"
        op = os.popen(command)
        op.close()

        command = "git checkout -f " + self.commit + '^'
        op = os.popen(command)
        op.close()
        os.chdir(self.root)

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
        code_test=code_test.replace(self.test_info["new_code"],generate_test)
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
            op = os.popen("mvn clean")
            op.close()

            op = os.popen("mvn test -DfailIfNoTests=false -Dtest=" + "/".join([self.package_test, self.class_test]))
            result = op.read()
            op.close()

            # compile error
            if not os.path.exists(self.target_class_test):
                state = 0
                description = "compile error"
                # collect the compile error messages, parse the compile error messages from the java compiler output
                error_list = re.findall('\[ERROR] (.*\n(?: +.*\n)*)', result)
                message = ""
                for e in error_list:
                    message += e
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
            os.chdir(self.root)
            self.console.printb(f"Get Initial State: {state}, Initial Coverage: {self.coverage}")
            return state, description, message
        except Exception as e:
            print(e)
            return 0,"","error"

    def test(self):
        self.generate_coverage=0.0
        os.chdir("/".join([self.environment, self.project]))
        self.console.printb("test update testcase")
        op = os.popen("mvn clean")
        op.close()

        op = os.popen("mvn test -DfailIfNoTests=false -Dtest=" + "/".join([self.package_test, self.class_test]))
        result = op.read()
        op.close()

        # compile error
        if not os.path.exists(self.target_class_test):
            state = 0
            description = "compile error"
            # collect the compile error messages, parse the compile error messages from the java compiler output
            error_list = re.findall('\[ERROR] (.*\n(?: +.*\n)*)', result)
            message = ""
            for e in error_list:
                if "-> [Help 1]" in e:
                    break
                message += f"[ERROR] {e}"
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
        os.chdir(self.root)

        return state, description, message

    def get_codeBLEU(self,generate_test):
        result = calc_codebleu([self.test_info["new_code"]], [generate_test], lang="java", weights=(0.25, 0.25, 0.25, 0.25), tokenizer=None)["codebleu"]
        return result