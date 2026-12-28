from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
import inkbridge_auto as auto
import inkbridge_receive_context as receiver


class SessionTest(unittest.TestCase):
    def test_session(self):
        doc = '11111111-1111-4111-8111-111111111111'
        name = f'ib-1234567899312-d{doc}-p{doc}-P-10_10_110_110.png'
        old = name.replace('9312', '9311')
        unknown = name.replace('-p' + doc, '-punknown')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stop = root / 'stop'
            publisher = Mock()
            publisher.ready.return_value = [(name[:-4],doc)]
            replies = [{old}, {old, unknown, name}, {old, unknown, name}]
            with (patch.object(auto, 'ROOT', root), patch.object(auto, 'STOP', stop),
                  patch.object(receiver, 'outbox_names', side_effect=replies),
                  patch.object(receiver, 'ssh', return_value=bytes(24)) as ssh,
                  patch.object(receiver, 'complete_png', return_value=True),
                  patch.object(auto.agent, 'process') as process,
                  patch.object(auto.time, 'sleep') as sleep):
                sleep.side_effect = lambda n: stop.touch() if sleep.call_count == 2 else None
                auto.watch('tablet', publisher, 'codex')
                ssh.assert_called_once()
                self.assertIn(name, ssh.call_args.args[1])
                process.assert_called_once()
                publisher.publish.assert_called_once_with('tablet',root,name[:-4],doc)
                self.assertFalse((root / old).exists())
                self.assertFalse((root / unknown).exists())


if __name__ == '__main__':
    unittest.main()
