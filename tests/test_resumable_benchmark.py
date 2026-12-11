import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from experiments import resumable_benchmark as runner


class ResumeTest(unittest.TestCase):
    def test_completed_case_is_skipped_and_changed_input_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'repos' / 'subject' / '.git').mkdir(parents=True)
            dataset = root / 'dataset.json'
            database = root / 'database.json'
            dataset.write_text('[]')
            database.write_text('[]')
            stub = root / 'run-local.sh'
            stub.write_text('''#!/usr/bin/env python3
import json, pathlib, sys
args=sys.argv
out=pathlib.Path(args[args.index('--output-dir')+1])/'0__case'
out.mkdir(parents=True)
(out/'result.json').write_text(json.dumps({'instance_id':'case','generate_info':{'state':0}}))
''')
            stub.chmod(0o755)
            run = root / 'run'
            argv = ['runner', '--run-dir', str(run), '--method', 'commitup', '--start-index', '0', '--end-index', '1']
            env = {'JAVA_REPO_PATH': str(root / 'repos'), 'DATASET_PATH': str(dataset), 'COMMITUP_RAG_DATABASE': str(database)}
            with patch.object(runner, 'ROOT', root), patch.object(runner, 'fingerprint', return_value='code'), \
                 patch.object(runner, 'load_data', return_value=[{'instance_id': 'case', 'repo': 'subject'}]), \
                 patch.dict(os.environ, env), patch('sys.argv', argv):
                runner.main()
                runner.main()
                state = json.loads((run / 'progress.json').read_text())
                self.assertEqual('completed', state['cases']['0']['status'])
                self.assertEqual(1, len(state['cases']['0']['attempts']))
                database.write_text('[1]')
                with self.assertRaises(SystemExit):
                    runner.main()


if __name__ == '__main__':
    unittest.main()
