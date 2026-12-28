import re
from typing import ClassVar

import requests

from ..core import Provider
from ..exceptions import NotificationError


class WxPusher(Provider):
    name = 'wxpusher'
    base_url = 'https://wxpusher.zjiecode.com/api/send/message/simple-push'
    _params: ClassVar[dict] = {
        'required': ['spt', 'content'],
        'optional': ['title'],
    }

    def _prepare_url(self, **kwargs):
        self.url = self.base_url
        return self.url

    def _prepare_data(self, spt=None, content=None, title=None, **kwargs):
        if not isinstance(spt, str) or not re.fullmatch(r'SPT_[A-Za-z0-9_-]+', spt.strip()):
            raise NotificationError('WxPusher requires a Simple Push Token (SPT)')
        if not isinstance(content, str) or not content.strip():
            raise NotificationError('WxPusher requires non-empty text content')
        if title is not None and not isinstance(title, str):
            raise NotificationError('WxPusher title must be text')
        self.data = {
            'spt': spt.strip(),
            'content': self.process_message(title, content),
            'contentType': 1,
        }
        return self.data

    @staticmethod
    def _check_result(result, scope):
        code = result.get('code') if isinstance(result, dict) else None
        if type(code) is not int:
            raise NotificationError(f'WxPusher returned an invalid {scope} code')
        if code != 1000 or result.get('success', True) is not True:
            raise NotificationError(f'WxPusher rejected the {scope} (code {code})')

    def _send_message(self):
        # Keep TLS verification on, disable redirects and avoid logging response bodies.
        try:
            response = requests.post(
                self.url, json=self.data, proxies=self.proxies,
                timeout=10, allow_redirects=False,
            )
        except requests.RequestException:
            raise NotificationError('WxPusher request failed') from None
        if response.status_code != 200:
            raise NotificationError(f'WxPusher returned HTTP {response.status_code}')
        try:
            result = response.json()
        except ValueError:
            raise NotificationError('WxPusher returned invalid JSON') from None

        # A successful request can still contain a failed recipient.
        self._check_result(result, 'request')
        targets = result.get('data')
        if not isinstance(targets, list) or len(targets) != 1:
            raise NotificationError('WxPusher expected one recipient result')
        self._check_result(targets[0], 'recipient')
        return response
