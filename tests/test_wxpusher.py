import unittest
from unittest.mock import patch

import requests

from onepush import all_providers, get_notifier, notify
from onepush.exceptions import NotificationError


class WxPusherTests(unittest.TestCase):
    def setUp(self):
        post = patch('onepush.providers.wxpusher.requests.post')
        self.post = post.start()
        self.addCleanup(post.stop)
        self.response = self.post.return_value
        self.response.status_code = 200
        self.response.json.return_value = {'code': 1000, 'data': [{'code': 1000}]}
        self.options = {'spt': 'SPT_example', 'content': 'Backup complete'}

    def test_registry(self):
        self.assertIn('wxpusher', all_providers())
        self.assertEqual(get_notifier('wxpusher').params, {
            'required': ['spt', 'content'], 'optional': ['title'],
        })

    def test_plain_text_with_proxy(self):
        proxies = {'https': 'http://proxy.example:8080'}
        result = notify('wxpusher', title='备份', proxies=proxies, **self.options)
        self.assertIs(result, self.response)
        self.post.assert_called_once_with(
            'https://wxpusher.zjiecode.com/api/send/message/simple-push',
            json={'spt': 'SPT_example', 'content': '备份\n\nBackup complete', 'contentType': 1},
            proxies=proxies, timeout=10, allow_redirects=False,
        )

    def test_content_only(self):
        get_notifier('wxpusher').notify(**self.options)
        self.assertEqual(self.post.call_args[1]['json']['content'], 'Backup complete')

    def test_invalid_input_stays_local(self):
        for invalid in ({'spt': None}, {'spt': 'invalid'}, {'content': ' '}, {'title': 1}):
            with self.subTest(invalid=invalid), self.assertRaises(NotificationError):
                notify('wxpusher', **dict(self.options, **invalid))
        self.post.assert_not_called()

    def test_tls_error_is_not_retried(self):
        self.post.side_effect = requests.exceptions.SSLError('SPT_example')
        with self.assertRaises(NotificationError) as caught:
            notify('wxpusher', **self.options)
        self.assertNotIn('SPT_example', str(caught.exception))
        self.post.assert_called_once()

    def test_http_error(self):
        self.response.status_code = 307
        with self.assertRaisesRegex(NotificationError, '307'):
            notify('wxpusher', **self.options)

    def test_invalid_json(self):
        self.response.json.side_effect = ValueError()
        with self.assertRaisesRegex(NotificationError, 'JSON'):
            notify('wxpusher', **self.options)

    def test_recipient_rejected(self):
        self.response.json.return_value['data'] = [{'code': 1001, 'status': 'SPT_example'}]
        with self.assertRaisesRegex(NotificationError, 'recipient.*1001') as caught:
            notify('wxpusher', **self.options)
        self.assertNotIn('SPT_example', str(caught.exception))

    def test_requires_one_accepted_recipient(self):
        ok = {'code': 1000}
        for result in (
            None, {'code': 1001, 'data': [ok]}, dict(ok, success=False, data=[ok]),
            ok, dict(ok, data=[]), dict(ok, data=[ok, ok]), dict(ok, data=[None]),
            dict(ok, data=[{'code': '1000'}]), dict(ok, data=[dict(ok, success=False)]),
        ):
            self.response.json.return_value = result
            with self.subTest(result=result), self.assertRaises(NotificationError):
                notify('wxpusher', **self.options)
