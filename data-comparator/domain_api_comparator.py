#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Domain API Response Comparator.

Compares API responses of up to three domains field by field and writes one
Markdown report plus an optional JSON detail file. Every extra domain is
compared against the same baseline, so a three domain run performs round 1
(B vs A) and round 2 (C vs A), both merged into a single report.

Design notes
------------
* Config (base url / access key / secret key / default params) comes either from
  dashboard HTML files or from a named profile in a JSON file (--profile).
* One profile is shared by all sides; per side domains still come from
  --a/--b/--c. CLI values always win over the config source.
* All sides share the same signing rule (HMAC-SHA1 over path + timestamp), but
  every side logs in separately and keeps its own device/user token.
* Volatile fields (tokens, timestamps, signatures) are ignored by default and
  host names inside URLs are normalised before comparison.

Examples
--------
Running without arguments uses --profile os10 and the three default domains.

Two domains (B vs A):
    python domain_api_comparator.py --a OS10-prod-QA.html --b OS10-prod-QA-JDK17.html
    python domain_api_comparator.py --a https://saas.zeasn.tv --b https://saas-17.zeasn.tv
    python domain_api_comparator.py --a-html OS10-acc-QA.html --b-html OS10-acc-QA-JDK17.html \\
        --a https://acc-saas.zeasn.tv --b https://acc-saas-17.zeasn.tv

Three domains (B vs A + C vs A):
    python domain_api_comparator.py --a https://saas.zeasn.tv \\
        --b https://saas.wtvcld.com --c https://saas.wcldservice.com
    python domain_api_comparator.py OS10-prod-QA.html \\
        https://saas.zeasn.tv https://saas.wtvcld.com https://saas.wcldservice.com

Three domains with one shared profile:
    python domain_api_comparator.py --profile os10 --a https://saas.zeasn.tv \\
        --b https://saas.wtvcld.com --c https://saas.wcldservice.com

Exit code: 0 when every compared endpoint matches, 1 when differences exist,
2 when the configuration is invalid or a round could not run at all.
"""

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import socket
import sys
import time
from datetime import datetime

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)

DEFAULT_A_HTML = 'OS10-prod-QA.html'
DEFAULT_B_HTML = 'OS10-prod-QA-JDK17.html'
DEFAULT_PROFILE_NAME = 'os10'
DEFAULT_PROFILE_FILE = 'profiles.json'
# Used only when no domain is given on the command line, so a bare invocation
# runs the standard three domain comparison.
DEFAULT_URL_A = 'https://saas.zeasn.tv'
DEFAULT_URL_B = 'https://saas.wtvcld.com'
DEFAULT_URL_C = 'https://saas.wcldservice.com'
LABELS_FILE = 'report_labels_zh.json'

# Field names that always differ between two live environments.
IGNORED_KEY_PATTERNS = (
    'token',
    'signature',
    'sign',
    'nonce',
    'timestamp',
    'servertime',
    'requestid',
    'traceid',
    'requesttime',
    'costtime',
    'expire',
    'secretkey',
    'appsecret',
)

# Arrays whose order is not guaranteed across environments: compare as a set.
ORDERLESS_ARRAY_KEYS = (
    'categories',
    'tags',
    'labels',
    'genres',
    'keywords',
    'contributors',
)

# Arrays of media items whose order is produced by a recommender: match by id.
# Column content dataList keeps strict order (display order matters there).
ORDERLESS_BY_ID_KEYS = (
    'recommend',
    'choices',
    'ad',
)

# Column content types whose item list is produced by a live recommender.
# The list keeps changing on the same domain, so comparing it by index across
# two domains is pure noise; such nodes are compared as an unordered set by id
# (still catching missing or changed items, ignoring order and rotation).
VOLATILE_CONTENT_TYPES = {
    21,   # live recommendation feed (e.g. Whale TV+, Movie & Series)
    6,    # partner secondary recommendation (Mvmnt, Dazn)
    20,   # trending feed (reshuffles per request)
}

# content.type values whose payload is produced by a recommender: the item list
# changes between requests, so only compare how many items come back.
COUNT_ONLY_TYPES = (
    'video recommendation',   # contentType 10, e.g. Movies/TV Shows/Live Recommended
    'live recommendation',    # contentType 11, e.g. Live/Lives
)

# Exact key names that only reflect operations or stats, never a real defect.
IGNORED_KEY_EXACT = (
    'downloads',
    'downloadcount',
    'downloadnum',
    'playcount',
    'viewcount',
    'views',
    'popularity',
    'hotvalue',
)

MISSING_IN_B = 'MISSING_IN_B'
MISSING_IN_A = 'MISSING_IN_A'
TYPE_DIFF = 'TYPE_DIFF'
VALUE_DIFF = 'VALUE_DIFF'
COUNT_DIFF = 'COUNT_DIFF'

STATUS_PASS = 'PASS'
STATUS_COUNT = 'COUNT_DIFF'
STATUS_SCHEMA = 'SCHEMA_DIFF'
STATUS_VALUE = 'VALUE_DIFF'
STATUS_ERROR = 'ERROR'
STATUS_SKIP = 'SKIPPED'

ENGLISH_LABELS = {
    'title': 'Domain API Response Comparison Report',
    'side_a': 'Side A',
    'side_b': 'Side B',
    'resolved_ip': 'Resolved IP',
    'generated_at': 'Generated at',
    'config_source': 'Config source',
    'summary': 'Summary',
    'endpoints': 'Endpoints compared',
    'passed': 'Passed',
    'differences': 'Differences',
    'errors': 'Errors',
    'skipped': 'Skipped (live feed)',
    'skipped_help': 'Live-feed nodes (contentType 21/20/9/6) change on every request, '
                    'so they are skipped by default. Use --compare-volatile to compare '
                    'them as unordered sets.',
    'col_endpoint': 'Endpoint',
    'col_api_path': 'API Path',
    'mark_pass': 'OK',
    'mark_issue': 'X',
    'cell_legend': '`OK` means every field matched, `X` is followed by the status '
                   'and the number of differences, `-` means the round did not '
                   'compare that endpoint.',
    'col_status': 'Status',
    'col_count_a': 'Count A',
    'col_count_b': 'Count B',
    'col_count_side': 'count',
    'col_issues': 'Issues',
    'col_detail': 'Main difference',
    'detail': 'Difference details',
    'detail_help': 'Path points into the JSON payload; {i} is the array index.',
    'col_path': 'Path',
    'col_kind': 'Kind',
    'col_value_a': 'Value A (first)',
    'col_value_b': 'Value B (first)',
    'col_hits': 'Hits',
    'no_diff': 'No field level difference found.',
    'conclusion': 'Conclusion',
    'all_match': 'All compared endpoints match.',
    'has_diff': 'Differences found, review the table above.',
    'truncated': 'Detail list truncated, see the JSON file for the full list.',
    'params_mismatch': 'Device parameter mismatch between A and B (see appendix).',
    'appendix': 'Appendix: compared request parameters',
    'only_a': 'Only in A',
    'only_b': 'Only in B',
    'col_round': 'Round',
    'col_total': 'Compared',
    'col_pass': 'Identical',
    'col_diff': 'Differences',
    'col_error': 'Failed',
    'col_skip': 'Skipped',
    'col_rate': 'Pass rate',
    'col_param': 'Parameter',
    'col_value_counterpart': 'Value counterpart',
    'side_counterpart': 'Counterpart',
    'params_same': 'device parameters are identical on both sides',
    'round_b_vs_a': 'B vs A',
    'round_c_vs_a': 'C vs A',
}


def load_labels(lang):
    labels = dict(ENGLISH_LABELS)
    if lang == 'en':
        return labels
    path = os.path.join(SCRIPT_DIR, LABELS_FILE)
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            labels.update(json.load(handle))
    except Exception as exc:
        print('[warn] cannot load labels from %s (%s), falling back to English' % (path, exc))
    return labels


def resolve_ips(host):
    """Resolve a host name to all of its IPv4 addresses."""
    try:
        infos = socket.getaddrinfo(host, None, socket.AF_INET)
    except Exception as exc:
        return ['resolve failed: %s' % exc]
    ips = []
    for info in infos:
        ip = info[4][0]
        if ip not in ips:
            ips.append(ip)
    return ips or ['resolve failed: no A record']


class SideConfig(object):
    """One side of the comparison: domain, credentials and default params."""

    def __init__(self, name, base_url, access_key, secret_key, params,
                 html_file=None, config_source=None):
        self.name = name
        self.base_url = base_url.rstrip('/')
        self.access_key = access_key
        self.secret_key = secret_key
        self.params = dict(params or {})
        self.html_file = html_file
        self.config_source = config_source or (
            'html:%s' % os.path.basename(html_file) if html_file else 'cli')
        self.host = re.sub(r'^https?://', '', self.base_url).split('/')[0]
        self.ips = resolve_ips(self.host)

    def ip_text(self):
        return ', '.join(self.ips)

    def __repr__(self):
        return '<SideConfig %s %s>' % (self.name, self.base_url)


def parse_html_config(file_path):
    """Parse API_BASE_URL / keys / DEFAULT_PARAMS out of a dashboard HTML file."""
    if not os.path.exists(file_path):
        raise IOError('HTML file not found: %s' % file_path)
    with open(file_path, 'r', encoding='utf-8') as handle:
        content = handle.read()

    def grab(pattern, label):
        match = re.search(pattern, content)
        if not match:
            raise ValueError('cannot find %s in %s' % (label, file_path))
        return match.group(1)

    base_url = grab(r"const\s+API_BASE_URL\s*=\s*['\"]([^'\"]+)['\"]", 'API_BASE_URL')
    access_key = grab(r"const\s+ACCESS_KEY\s*=\s*['\"]([^'\"]+)['\"]", 'ACCESS_KEY')
    secret_key = grab(r"const\s+SECRET_KEY\s*=\s*['\"]([^'\"]+)['\"]", 'SECRET_KEY')

    params_match = re.search(r"const\s+DEFAULT_PARAMS\s*=\s*\{(.*?)\n\s*\};", content, re.DOTALL)
    if not params_match:
        raise ValueError('cannot find DEFAULT_PARAMS in %s' % file_path)
    params = parse_js_object(params_match.group(1))
    return {'API_BASE_URL': base_url, 'ACCESS_KEY': access_key,
            'SECRET_KEY': secret_key, 'DEFAULT_PARAMS': params}


def parse_js_object(js_content):
    """Very small JS object literal parser, good enough for DEFAULT_PARAMS."""
    params = {}
    for raw_line in js_content.splitlines():
        line = raw_line.split('//')[0].strip().rstrip(',')
        match = re.match(r"^([A-Za-z_][\w]*)\s*:\s*(.*)$", line)
        if not match:
            continue
        key, value = match.group(1), match.group(2).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        else:
            value = value.strip()
            value = re.sub(r"\s*//.*$", '', value)
            if value in ("''", '""'):
                value = ''
        params[key] = value
    return params


NO_CONFIG_VALUES = ('', 'none', 'null', 'no', '-', 'off')


def resolve_config_path(path_arg, default_name):
    """Resolve a config file path: absolute, under project root, or script dir."""
    candidate = path_arg or default_name
    if os.path.isabs(candidate):
        return candidate
    project_path = os.path.join(PROJECT_DIR, candidate)
    if os.path.exists(project_path):
        return project_path
    return os.path.join(SCRIPT_DIR, candidate)


def load_profile_config(profile_name, profile_file=None):
    """Load one named profile with the same shape as parse_html_config().

    Returns (config, source). The source string is short enough for the report
    header and never contains credentials.
    """
    if not profile_name or str(profile_name).strip().lower() in NO_CONFIG_VALUES:
        raise ValueError('--profile requires a profile name')
    path = resolve_config_path(profile_file, DEFAULT_PROFILE_FILE)
    if not os.path.exists(path):
        raise IOError('profile file not found: %s' % path)
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            profiles = json.load(handle)
    except Exception as exc:
        raise IOError('cannot read profile file %s: %s' % (path, exc))
    if not isinstance(profiles, dict):
        raise ValueError('profile file must contain a JSON object: %s' % path)
    if profile_name not in profiles:
        names = ', '.join(sorted(key for key in profiles if isinstance(key, str)))
        raise ValueError('profile %s not found in %s (available: %s)'
                         % (profile_name, path, names or '-'))
    raw = profiles[profile_name]
    if not isinstance(raw, dict):
        raise ValueError('profile %s must be a JSON object' % profile_name)

    config = {}
    for field in ('ACCESS_KEY', 'SECRET_KEY'):
        value = raw.get(field)
        if value is None or not str(value).strip():
            raise ValueError('profile %s is missing %s' % (profile_name, field))
        config[field] = str(value)
    # Base URL is optional: every round takes domains from --a/--b/--c.
    base_url = raw.get('API_BASE_URL')
    if base_url is not None and str(base_url).strip():
        config['API_BASE_URL'] = str(base_url)
    params = raw.get('DEFAULT_PARAMS')
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise ValueError('profile %s has invalid DEFAULT_PARAMS, expected an object' % profile_name)
    config['DEFAULT_PARAMS'] = dict((str(key), '' if value is None else str(value))
                                    for key, value in params.items())
    source = 'profile:%s (%s)' % (profile_name, os.path.basename(path))
    return config, source


def resolve_side(name, html_arg, url_arg, key_arg, secret_arg,
                 config=None, config_source=None):
    """Build a SideConfig from a profile, an HTML file, CLI values, or a mix.

    A caller supplied config bypasses HTML parsing entirely. CLI values still
    take precedence over every config source.
    """
    html_path = None
    if config is None:
        if html_arg is not None and str(html_arg).strip().lower() in NO_CONFIG_VALUES:
            html_arg = None
        if html_arg:
            html_path = html_arg if os.path.isabs(html_arg) else os.path.join(PROJECT_DIR, html_arg)
            if not os.path.exists(html_path):
                html_path = os.path.join(SCRIPT_DIR, html_arg)
            if not os.path.exists(html_path):
                raise IOError('HTML file not found: %s' % html_arg)
            config = parse_html_config(html_path)
    config = config or {}
    source = config_source or (
        'html:%s' % os.path.basename(html_path) if html_path else 'cli')

    base_url = url_arg or config.get('API_BASE_URL')
    if not base_url:
        raise ValueError('side %s has no base URL, pass --%s (or set API_BASE_URL in the profile)'
                         % (name, name))
    access_key = key_arg or config.get('ACCESS_KEY', '')
    secret_key = secret_arg or config.get('SECRET_KEY', '')
    if not access_key or not secret_key:
        raise ValueError('side %s is missing credentials, pass --%s-key/--%s-secret or --profile'
                         % (name, name, name))

    return SideConfig(name, base_url, access_key, secret_key,
                      config.get('DEFAULT_PARAMS', {}), html_path, source)


def is_ignored_key(key):
    """True when the field must not take part in the comparison.

    Fuzzy patterns cover volatile auth/time fields; IGNORED_KEY_EXACT covers
    statistics fields such as downloads that always drift between domains.
    """
    lowered = str(key).lower()
    if lowered in IGNORED_KEY_EXACT:
        return True
    return any(pattern in lowered for pattern in IGNORED_KEY_PATTERNS)


def json_type_name(value):
    if value is None:
        return 'null'
    if isinstance(value, bool):
        return 'bool'
    if isinstance(value, (int, float)):
        return 'number'
    if isinstance(value, str):
        return 'string'
    if isinstance(value, list):
        return 'array'
    if isinstance(value, dict):
        return 'object'
    return type(value).__name__


def shorten(value, limit=160):
    if isinstance(value, (dict, list)):
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    else:
        text = value if isinstance(value, str) else repr(value)
    if text is None:
        return 'null'
    text = str(text).replace('\n', ' ').replace('|', '/')
    if len(text) > limit:
        text = text[:limit] + '...'
    return text


def api_error_of(payload):
    """Return an error message when the API answered with a business error."""
    if isinstance(payload, dict):
        code = payload.get('errorCode')
        if code not in (0, '0', None):
            return 'errorCode=%s %s' % (code, payload.get('errorMsg', ''))
    return None


def count_items(payload, counter='data'):
    """Count comparable items so the report shows real volumes.

    counter='data' counts payload['data'] entries; counter='column_content'
    counts data[].content.dataList entries returned by the column content API.
    """
    if not isinstance(payload, dict):
        return 0
    if counter == 'column_content':
        total = 0
        for item in payload.get('data') or []:
            content = (item or {}).get('content') or {}
            total += len(content.get('dataList') or [])
        return total
    if counter == 'search':
        total = 0
        for group in payload.get('data') or []:
            total += len((group or {}).get('resultList') or [])
        return total
    data = payload.get('data')
    if isinstance(data, list):
        return len(data)
    return 1 if data else 0


class JsonDiffer(object):
    """Recursive field level diff between two JSON payloads."""

    def __init__(self, host_a, host_b, orderless_top=False, list_limit=0):
        self.host_a = host_a
        self.host_b = host_b
        self.diffs = []
        self.diff_count = 0
        self.max_diffs = 200
        self.truncated = False
        # Recommender endpoints return the same items in a different order.
        self.orderless_top = orderless_top
        # Only compare the first N entries of dataList (0 means all).
        self.list_limit = list_limit

    def normalize(self, value):
        """Mask environment specific host names so URLs compare equal."""
        if not isinstance(value, str):
            return value
        text = value
        for host in (self.host_a, self.host_b):
            if not host:
                continue
            text = text.replace('https://' + host, 'https://{host}')
            text = text.replace('http://' + host, 'http://{host}')
            text = text.replace(host, '{host}')
        return text

    def is_orderless(self, path):
        """True when this array is compared as an unordered set."""
        key = re.sub(r'\[\d+\]$', '', path).split('.')[-1].lower()
        return key in ORDERLESS_ARRAY_KEYS

    def is_orderless_by_id(self, path):
        """True when the array comes from a recommender and drifts in order."""
        key = re.sub(r'\[\d+\]$', '', path).split('.')[-1].lower()
        if key in ORDERLESS_BY_ID_KEYS:
            return True
        # Recommender endpoints put their list directly in $.data.
        return self.orderless_top and key == 'data'

    def identity_of(self, item):
        """Identity used to align recommender items between the two sides."""
        if not isinstance(item, dict):
            return None
        value = item.get('value')
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except Exception:
                value = None
        if isinstance(value, dict) and value.get('id') is not None:
            return '%s|%s|%s' % (item.get('objectType') or value.get('objectType'),
                                 value.get('id'), value.get('sourceId'))
        for key in ('id', 'videoId', 'programId', 'channelId'):
            if item.get(key) is not None:
                return '%s=%s' % (key, item[key])
        return None

    def compare_orderless_by_id(self, node_a, node_b, path, depth):
        """Align recommender items by identity, then diff matched pairs.

        The recommender returns the same items in a different order per domain,
        so comparing by index reports every description/cover as changed.
        """
        map_a = {}
        map_b = {}
        for key in ('a', 'b'):
            index = map_a if key == 'a' else map_b
            items = node_a if key == 'a' else node_b
            for item in items:
                ident = self.identity_of(item)
                if ident is not None:
                    index.setdefault(ident, item)
        if not map_a or not map_b:
            self.compare_orderless(node_a, node_b, path, depth)
            return
        for ident, item_a in map_a.items():
            if ident not in map_b:
                self.add('%s[%s]' % (path, ident), MISSING_IN_B, item_a, '')
            else:
                self.compare(item_a, map_b[ident], '%s[%s]' % (path, ident), depth + 1)
        for ident, item_b in map_b.items():
            if ident not in map_a:
                self.add('%s[%s]' % (path, ident), MISSING_IN_A, '', item_b)

    def canonical(self, item):
        """Stable text form of an element, used to match unordered entries."""
        if isinstance(item, (dict, list)):
            return json.dumps(item, ensure_ascii=False, sort_keys=True)
        return repr(item)

    def compare_search_groups(self, payload_a, payload_b):
        """Compare search results group by group.

        The search API returns [{matchScore, resultList, searchType}, ...]; the
        group order and the item order can drift, so groups are matched by
        searchType and items by identity.
        """
        groups_a = (payload_a or {}).get('data') or []
        groups_b = (payload_b or {}).get('data') or []
        map_a = {}
        map_b = {}
        for group in groups_a:
            if isinstance(group, dict) and group.get('searchType'):
                map_a.setdefault(group['searchType'], group)
        for group in groups_b:
            if isinstance(group, dict) and group.get('searchType'):
                map_b.setdefault(group['searchType'], group)

        for search_type in map_a:
            path = '$.data[%s]' % search_type
            if search_type not in map_b:
                self.add(path, MISSING_IN_B, map_a[search_type].get('resultList'), '')
                continue
            self.compare(map_a[search_type], map_b[search_type], path)
        for search_type in map_b:
            if search_type not in map_a:
                self.add('$.data[%s]' % search_type, MISSING_IN_A, '',
                         map_b[search_type].get('resultList'))

    def compare_orderless(self, node_a, node_b, path, depth):
        """Match elements by content instead of by index.

        Categories/tags come back in a different order per environment, so the
        index-by-index comparison reports noise; matching by canonical text
        keeps real additions or removals visible.
        """
        remaining = list(node_b)
        only_in_a = []
        for item_a in node_a:
            text_a = self.canonical(self._normalized_copy(item_a))
            matched = None
            for item_b in remaining:
                text_b = self.canonical(self._normalized_copy(item_b))
                if text_a == text_b:
                    matched = item_b
                    break
            if matched is None:
                only_in_a.append(item_a)
            else:
                remaining.remove(matched)
        for item in only_in_a:
            self.add(path, MISSING_IN_B, item, '')
        for item in remaining:
            self.add(path, MISSING_IN_A, '', item)

    def _normalized_copy(self, node):
        """Replace hosts inside strings so URL differences do not break matching."""
        if isinstance(node, str):
            return self.normalize(node)
        if isinstance(node, list):
            return [self._normalized_copy(item) for item in node]
        if isinstance(node, dict):
            return dict((key, self._normalized_copy(value)) for key, value in node.items())
        return node

    def add(self, path, kind, value_a, value_b):
        self.diff_count += 1
        if len(self.diffs) >= self.max_diffs:
            self.truncated = True
            return
        self.diffs.append({
            'path': path,
            'kind': kind,
            'value_a': shorten(value_a),
            'value_b': shorten(value_b),
        })

    def compare(self, node_a, node_b, path='$', depth=0):
        if depth > 40:
            return
        if isinstance(node_a, dict) and isinstance(node_b, dict):
            for key in node_a:
                if key not in node_b:
                    if not is_ignored_key(key):
                        self.add('%s.%s' % (path, key), MISSING_IN_B, node_a[key], '')
            for key in node_b:
                if key not in node_a:
                    if not is_ignored_key(key):
                        self.add('%s.%s' % (path, key), MISSING_IN_A, '', node_b[key])
            for key in node_a:
                if key in node_b and not is_ignored_key(key):
                    self.compare(node_a[key], node_b[key], '%s.%s' % (path, key), depth + 1)
            return
        if isinstance(node_a, list) and isinstance(node_b, list):
            key = re.sub(r'\[\d+\]$', '', path).split('.')[-1].lower()
            if self.list_limit and key == 'datalist':
                # Large provider lists rotate at the tail; the head is stable
                # enough to be worth diffing, so only take the first N items.
                node_a = node_a[:self.list_limit]
                node_b = node_b[:self.list_limit]
            if len(node_a) != len(node_b):
                self.add(path, COUNT_DIFF, 'len=%d' % len(node_a), 'len=%d' % len(node_b))
            if self.is_orderless(path):
                self.compare_orderless(node_a, node_b, path, depth)
                return
            if self.is_orderless_by_id(path):
                self.compare_orderless_by_id(node_a, node_b, path, depth)
                return
            for index in range(min(len(node_a), len(node_b))):
                self.compare(node_a[index], node_b[index], '%s[%d]' % (path, index), depth + 1)
            return
        if json_type_name(node_a) != json_type_name(node_b):
            self.add(path, TYPE_DIFF, node_a, node_b)
            return
        if self.normalize(node_a) != self.normalize(node_b):
            self.add(path, VALUE_DIFF, node_a, node_b)


class DomainClient(object):
    """Thin signed HTTP client for one domain."""

    def __init__(self, side, timeout=30, retries=3, retry_delay=2, verbose=True):
        self.side = side
        self.timeout = timeout
        self.retries = retries
        self.retry_delay = retry_delay
        self.verbose = verbose
        self.device_token = None
        self.user_token = None

    def log(self, message):
        if self.verbose:
            print('    [%s] %s' % (self.side.name, message))

    def check_network(self):
        parsed = re.sub(r'^https?://', '', self.side.base_url)
        host = parsed.split('/')[0].split(':')[0]
        port = 443 if self.side.base_url.startswith('https') else 80
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(10)
        try:
            return sock.connect_ex((host, port)) == 0
        except Exception:
            return False
        finally:
            sock.close()

    def auth_header(self, request_path):
        ts = str(int(time.time() * 1000))
        digest = hmac.new(self.side.secret_key.encode('utf-8'),
                          (request_path + ts).encode('utf-8'),
                          hashlib.sha1).digest()
        signature = base64.b64encode(digest).decode('utf-8')
        return '%s:%s:%s' % (self.side.access_key, signature, ts)

    def request(self, method, path, data=None):
        """Return parsed JSON body, raise on transport or decode failure."""
        url = self.side.base_url + path
        last_error = None
        for attempt in range(self.retries):
            try:
                headers = {'Content-Type': 'application/x-www-form-urlencoded'}
                if method.lower() == 'post':
                    headers['Authorization'] = self.auth_header(path)
                response = requests.request(method, url, headers=headers, data=data,
                                            timeout=self.timeout, verify=False)
                if response.status_code != 200:
                    raise IOError('HTTP %s from %s' % (response.status_code, url))
                return response.json()
            except Exception as exc:
                last_error = exc
                self.log('attempt %d/%d failed: %s' % (attempt + 1, self.retries, exc))
                if attempt < self.retries - 1:
                    time.sleep(self.retry_delay)
        raise IOError('request failed after %d attempts: %s' % (self.retries, last_error))

    def login(self):
        """Fetch device token and user token; returns True on success."""
        params = self.side.params
        print('  [%s] device sign -> %s' % (self.side.name, self.side.base_url))
        body = '&'.join('%s=%s' % (k, v) for k, v in params.items())
        result = self.request('post', '/auth-api/api/v1/auth/deviceSign', body)
        if str(result.get('errorCode')) != '0':
            raise IOError('deviceSign failed: %s' % result.get('errorMsg'))
        self.device_token = result.get('data', {}).get('token')
        print('  [%s] device token: %s...' % (self.side.name, str(self.device_token)[:16]))

        login_params = {
            'productId': params.get('productId', ''),
            'brandId': params.get('brandId', ''),
            'deviceSetId': '',
            'mac': params.get('mac', ''),
            'deviceType': params.get('deviceType', ''),
            'deviceName': '',
        }
        body = '&'.join('%s=%s' % (k, v) for k, v in login_params.items())
        result = self.request('post', '/user/device/login', body)
        if str(result.get('errorCode')) != '0':
            raise IOError('user login failed: %s' % result.get('errorMsg'))
        self.user_token = result.get('data', {}).get('userToken')
        print('  [%s] user token: %s...' % (self.side.name, str(self.user_token)[:16]))
        return True


FIXED_ENDPOINTS = [
    {
        'name': 'column list',
        'path': '/sp/api/device/v1/column?token={token}',
    },
    {
        'name': 'column tokenDetail',
        'path': '/sp/api/device/v1/column/tokenDetail?token={token}',
    },
    {
        'name': 'video recommend',
        'path': ('/sp/api/device/v1/video/recommend?token={token}&userToken={user_token}'
                 '&videoType=MOVIE&size=30&needPoster=true&imgStyle=0&imgWidth=800'),
        'count_only': True,
    },
    {
        'name': 'video recommend ad',
        'path': ('/sp/api/device/v1/video/recommend/ad?token={token}'
                 '&searchType=REC_CHANNEL&size=1&scopeId=1&typeWeight=100&supportAD=true'
                 '&moreFields=description,tags,source,background,cover'
                 '&posterShape&posterWidth&posterHeight&iconShape&iconWidth&iconHeight'
                 '&position=LAUNCHER&userToken={user_token}'),
        'count_only': True,
    },
    {
        'name': 'video recommend choices',
        'path': ('/sp/api/device/v1/video/recommend/choices?token={token}'
                 '&objectTypes=REC_CHANNEL,REC_PROGRAM,MOVIE,SEASON&size=30'
                 '&moreFields=description,backgroud,releaseTime,categories,scores,contributors,'
                 'bindSource,views,source,tags,rating,defaultLangCode,updateTime,series,'
                 'seasonNumber,episodeCount,duration,liveStartTime,liveEndTime,liveState'
                 '&posterShape&posterWidth&posterHeight&iconShape=HORIZONTAL'
                 '&iconWidth&iconHeight&userToken={user_token}'),
        'count_only': True,
    },
    {
        'name': 'search byContentType',
        'path': ('/sp/api/device/v1/search/byContentType?token={token}'
                 '&searchType=MOVIE%2CSEASON%2CSHORTVIDEO%2CAPP%2CACTOR%2CREC_CHANNEL_PROGRAM'
                 '&txt={keyword}&size=30&needPoster=true&regionId={region_id}'
                 '&appChannel={app_channel}'),
        'orderless_top': True,
        'search_group': True,
    },
    {
        'name': 'column content (all)',
        'path': '/sp/api/device/v1/column/content?token={token}&columnIds={column_ids}',
    },
]


def extract_leaf_nodes(data, parent_path=''):
    """Flatten the column tree into leaf nodes, same rule as the old script."""
    nodes = []
    for item in data or []:
        if not isinstance(item, dict):
            continue
        name = item.get('name', '')
        current_path = '%s/%s' % (parent_path, name) if parent_path else name
        children = item.get('children')
        if children:
            nodes.extend(extract_leaf_nodes(children, current_path))
        else:
            nodes.append({'id': item.get('id'), 'name': name, 'path': current_path})
    return nodes


def collect_content_types(payload):
    """Map column id -> (contentType, type) from the raw column tree payload."""
    mapping = {}

    def walk(items):
        for item in items or []:
            if not isinstance(item, dict):
                continue
            if item.get('id') is not None:
                mapping[str(item['id'])] = (item.get('contentType'), item.get('type'))
            walk(item.get('children'))

    walk((payload or {}).get('data') or [])
    return mapping


def content_type_of(payload):
    """Read data[0].content.type from a column content response.

    This is the field shown in the dashboard (e.g. "Video Recommendation"),
    not the numeric contentType of the column tree node.
    """
    for item in (payload or {}).get('data') or []:
        content = (item or {}).get('content') or {}
        if content.get('type'):
            return content['type']
    return None


def is_count_only(node_type):
    """True when the node type only allows an item-count comparison."""
    value = str(node_type or '').strip().lower()
    if not value:
        return False
    return any(pattern == value or pattern in value for pattern in COUNT_ONLY_TYPES)


def discover_columns(payload):
    """Return (leaf nodes, all column ids) from a column list response."""
    data = (payload or {}).get('data') or []
    nodes = extract_leaf_nodes(data)
    ids = []

    def walk(items):
        for item in items or []:
            if not isinstance(item, dict):
                continue
            if item.get('id') is not None:
                ids.append(str(item['id']))
            walk(item.get('children'))

    walk(data)
    return nodes, ids


class DomainComparisonRunner(object):
    """Drives the A/B comparison and collects per endpoint results."""

    def __init__(self, side_a, side_b, args):
        self.side_a = side_a
        self.side_b = side_b
        self.args = args
        self.client_a = DomainClient(side_a, timeout=args.timeout, retries=args.retries)
        self.client_b = DomainClient(side_b, timeout=args.timeout, retries=args.retries)
        self.results = []
        self.param_diff = {}

    def fetch(self, client, path):
        """Fetch one endpoint; returns (payload, error message)."""
        try:
            payload = client.request('get', path)
            return payload, None
        except Exception as exc:
            return None, str(exc)

    def build_path(self, template, client, column_ids=None):
        return template.format(
            token=client.device_token or '',
            user_token=client.user_token or '',
            column_ids=column_ids or '',
            keyword=self.args.keyword,
            region_id=self.args.region_id,
            app_channel=self.args.app_channel,
        )

    def masked_path(self, path, client):
        """Request path with volatile token values replaced by placeholders."""
        text = str(path)
        for value, placeholder in ((client.device_token, '{token}'),
                                   (client.user_token, '{user_token}')):
            if value:
                text = text.replace(str(value), placeholder)
        return text

    def compare_payloads(self, name, payload_a, payload_b, error_a, error_b,
                         path='', counter='data', orderless_top=False, count_only=False,
                         list_limit=0):
        """Compare two payloads and record the outcome.

        Business errors (errorCode != 0) are reported as ERROR instead of being
        diffed, otherwise two identical failures would look like a PASS with 0/0.

        count_only=True only compares how many items came back, which is what
        recommender payloads (content.type = Video Recommendation) allow.
        """
        result = {
            'name': name,
            'path': path,
            'status': STATUS_PASS,
            'diff_total': 0,
            'diff_shown': 0,
            'count_a': count_items(payload_a, counter),
            'count_b': count_items(payload_b, counter),
            'diffs': [],
            'truncated': False,
            'error': '',
            'count_only': bool(count_only),
        }
        business_error_a = api_error_of(payload_a)
        business_error_b = api_error_of(payload_b)
        if error_a or error_b or business_error_a or business_error_b:
            result['status'] = STATUS_ERROR
            result['error'] = 'A: %s | B: %s' % (error_a or business_error_a or '-',
                                                 error_b or business_error_b or '-')
            self.results.append(result)
            return result

        if count_only:
            # Recommender payloads reshuffle on every request, so only the item
            # count is stable enough to compare across domains.
            if result['count_a'] != result['count_b']:
                result['status'] = STATUS_COUNT
                result['diff_total'] = 1
                result['diff_shown'] = 1
                result['diffs'] = [{
                    'path': '$dataList',
                    'kind': COUNT_DIFF,
                    'value_a': 'len=%d' % result['count_a'],
                    'value_b': 'len=%d' % result['count_b'],
                }]
            self.results.append(result)
            return result

        differ = JsonDiffer(self.side_a.host, self.side_b.host, orderless_top=orderless_top,
                            list_limit=list_limit)
        if counter == 'search':
            differ.compare_search_groups(payload_a, payload_b)
        else:
            differ.compare(payload_a, payload_b)
        result['diff_total'] = differ.diff_count
        result['diff_shown'] = len(differ.diffs)
        result['diffs'] = differ.diffs
        result['truncated'] = differ.truncated
        kinds = set(diff['kind'] for diff in differ.diffs)
        if differ.diff_count == 0:
            result['status'] = STATUS_PASS
        elif kinds & set([MISSING_IN_A, MISSING_IN_B, TYPE_DIFF]):
            result['status'] = STATUS_SCHEMA
        elif kinds == set([COUNT_DIFF]):
            result['status'] = STATUS_COUNT
        else:
            result['status'] = STATUS_VALUE
        self.results.append(result)
        return result

    def run(self):
        print('A: %s (%s)' % (self.side_a.base_url, self.side_a.name))
        print('%s: %s (%s)' % (self.side_b.name, self.side_b.base_url, self.side_b.name))
        self.param_diff = compare_params(self.side_a.params, self.side_b.params)

        print('\n[1/3] login')
        try:
            self.client_a.login()
        except Exception as exc:
            print('[error] side A login failed: %s' % exc)
            raise
        try:
            self.client_b.login()
        except Exception as exc:
            print('[error] side B login failed: %s' % exc)
            raise

        print('\n[2/3] compare fixed endpoints')
        for endpoint in FIXED_ENDPOINTS:
            name = endpoint['name']
            if self.args.skip_fixed and 'column list' not in name:
                continue
            if '{column_ids}' in endpoint['path']:
                # Column content is compared per node in run_column_nodes().
                print('  - %s: skipped, covered by node comparison' % name)
                continue
            print('  - %s' % name)
            paths = {
                'a': self.build_path(endpoint['path'], self.client_a),
                'b': self.build_path(endpoint['path'], self.client_b),
            }
            payload_a, error_a = self.fetch(self.client_a, paths['a'])
            payload_b, error_b = self.fetch(self.client_b, paths['b'])
            result = self.compare_payloads(
                name, payload_a, payload_b, error_a, error_b,
                path=self.masked_path(paths['a'], self.client_a),
                counter='search' if endpoint.get('search_group') else 'data',
                orderless_top=endpoint.get('orderless_top', False),
                count_only=endpoint.get('count_only', False))
            print('    %s (A=%d B=%d diffs=%d)%s' % (
                result['status'], result['count_a'], result['count_b'], result['diff_total'],
                ' [count only]' if endpoint.get('count_only') else ''))
            time.sleep(self.args.delay)

        if self.args.only == 'fixed':
            print('\n[3/3] skip column content nodes (--only fixed)')
            return self.results

        print('\n[3/3] compare column content nodes')
        self.run_column_nodes()
        return self.results

    def run_column_nodes(self):
        payload_a, error_a = self.fetch(self.client_a,
                                        self.build_path('/sp/api/device/v1/column?token={token}',
                                                        self.client_a))
        payload_b, error_b = self.fetch(self.client_b,
                                        self.build_path('/sp/api/device/v1/column?token={token}',
                                                        self.client_b))
        if error_a or error_b:
            print('  skipped: cannot load column tree (%s / %s)' % (error_a or '-', error_b or '-'))
            return
        nodes_a, ids_a = discover_columns(payload_a)
        nodes_b, ids_b = discover_columns(payload_b)
        path_map = {}
        for node in nodes_b + nodes_a:
            if node.get('id') is not None:
                path_map[str(node['id'])] = node['path']
        content_type_map = collect_content_types(payload_a)
        content_type_map.update(collect_content_types(payload_b))
        ordered = [str(n['id']) for n in nodes_a if n.get('id') is not None]
        for node in nodes_b:
            node_id = str(node.get('id'))
            if node.get('id') is not None and node_id not in ordered:
                ordered.append(node_id)
        if self.args.max_nodes:
            ordered = ordered[:self.args.max_nodes]
        print('  %d nodes in A, %d nodes in B, %d unique ids to compare'
              % (len(nodes_a), len(nodes_b), len(ordered)))

        template = '/sp/api/device/v1/column/content?token={token}&columnIds={column_ids}'
        for index, column_id in enumerate(ordered, 1):
            label = path_map.get(column_id, column_id)
            node_path = self.masked_path(
                template.format(token=self.client_a.device_token, column_ids=column_id),
                self.client_a)
            if column_id not in ids_a:
                self.results.append({
                    'name': 'column content: %s (id=%s)' % (label, column_id),
                    'path': node_path,
                    'status': STATUS_SCHEMA, 'diff_total': 1, 'diff_shown': 1,
                    'count_a': 0, 'count_b': 1, 'truncated': False, 'error': '',
                    'diffs': [{'path': '$', 'kind': MISSING_IN_A,
                               'value_a': '', 'value_b': 'column exists only in B'}],
                })
                continue
            if column_id not in ids_b:
                self.results.append({
                    'name': 'column content: %s (id=%s)' % (label, column_id),
                    'path': node_path,
                    'status': STATUS_SCHEMA, 'diff_total': 1, 'diff_shown': 1,
                    'count_a': 1, 'count_b': 0, 'truncated': False, 'error': '',
                    'diffs': [{'path': '$', 'kind': MISSING_IN_B,
                               'value_a': 'column exists only in A', 'value_b': ''}],
                })
                continue
            content_type = (content_type_map.get(column_id) or (None, None))[0]
            volatile = content_type in VOLATILE_CONTENT_TYPES

            payload_a, error_a = self.fetch(self.client_a, template.format(
                token=self.client_a.device_token, column_ids=column_id))
            payload_b, error_b = self.fetch(self.client_b, template.format(
                token=self.client_b.device_token, column_ids=column_id))

            # data[0].content.type is what the dashboard shows, e.g.
            # "Video Recommendation"; such payloads only allow a count check.
            body_type = content_type_of(payload_a) or content_type_of(payload_b)
            # Live feeds are never byte-identical, but their item count still is
            # a meaningful signal, so they are compared by count (not skipped).
            count_only = is_count_only(body_type) or volatile
            suffix = 'contentType=%s' % content_type
            if body_type:
                suffix += ', type=%s' % body_type

            result = self.compare_payloads(
                'column content: %s (id=%s, %s)' % (label, column_id, suffix),
                payload_a, payload_b, error_a, error_b,
                path=self.masked_path(template.format(token=self.client_a.device_token,
                                                      column_ids=column_id),
                                      self.client_a),
                counter='column_content', orderless_top=volatile,
                count_only=count_only, list_limit=self.args.list_limit)
            tag = ''
            if count_only:
                tag = ' [count only]'
            elif volatile:
                tag = ' [live feed, order ignored]'
            print('  - [%d/%d] %s (id=%s, %s)' % (index, len(ordered), label, column_id, suffix))
            print('    %s (A=%d B=%d diffs=%d)%s' % (
                result['status'], result['count_a'], result['count_b'], result['diff_total'], tag))
            time.sleep(self.args.delay)


def compare_params(params_a, params_b):
    """Return parameter keys whose values differ between the two sides."""
    diff = {}
    for key in sorted(set(list(params_a.keys()) + list(params_b.keys()))):
        value_a = params_a.get(key)
        value_b = params_b.get(key)
        if value_a != value_b:
            diff[key] = [value_a, value_b]
    return diff


def write_text_file(path, content):
    """Always write UTF-8 with LF line endings."""
    with open(path, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write(content.replace('\r\n', '\n'))


def summarize(results):
    summary = {'total': len(results), 'pass': 0, 'diff': 0, 'error': 0, 'skipped': 0}
    for result in results:
        if result['status'] == STATUS_PASS:
            summary['pass'] += 1
        elif result['status'] == STATUS_ERROR:
            summary['error'] += 1
        elif result['status'] == STATUS_SKIP:
            summary['skipped'] += 1
        else:
            summary['diff'] += 1
    return summary


# Internal round names stay ASCII so the console output is readable on any
# Windows code page; the report swaps them for the localised label.
ROUND_LABEL_KEYS = {
    'B vs A': 'round_b_vs_a',
    'C vs A': 'round_c_vs_a',
}


def report_round_label(label, labels):
    """Localised round name used inside the report."""
    return labels.get(ROUND_LABEL_KEYS.get(label, ''), label)


def endpoint_rows(runners):
    """Merge every round into one row per endpoint so the report has one table.

    An endpoint that only exists in one round simply gets a '-' cell for the
    rounds that never compared it; the row order follows the first round that
    reported it.
    """
    order = []
    cells = {}
    for runner in runners:
        for result in runner.results:
            name = result['name']
            if name not in cells:
                order.append(name)
                cells[name] = {}
            cells[name][runner.label] = result
    rows = []
    for name in order:
        by_round = cells[name]
        first = list(by_round.values())[0]
        rows.append({
            'name': name,
            'rounds': by_round,
            'count_a': first['count_a'],
            'path': first.get('path', ''),
        })
    return rows


def api_path_cell(path, limit=120):
    """Request path cell, wrapped in backticks so it reads as code."""
    if not path:
        return '-'
    return '`%s`' % shorten(path, limit)


def round_cell_text(result, labels):
    """One round cell: a single mark when identical, marked status otherwise.

    Repeating the status twice ('[PASS] PASS') only made the table noisy, so an
    identical endpoint keeps one mark and everything else carries its status
    plus the number of differences.
    """
    if result is None:
        return '-'
    if result['status'] == STATUS_PASS:
        return labels['mark_pass']
    text = '%s %s' % (labels['mark_issue'], result['status'])
    if result.get('diff_total'):
        text += ' (%d)' % result['diff_total']
    return text


def first_issue_text(by_round, runners, limit=110):
    """First real difference of the row, prefixed by the round's side name."""
    for runner in runners:
        result = by_round.get(runner.label)
        if not result:
            continue
        side = runner.side_b.name
        if result.get('error'):
            return shorten('%s (%s)' % (side, result['error']), limit)
        if result.get('diffs'):
            first = result['diffs'][0]
            return shorten('%s: %s %s' % (side, first['path'], first['kind']), limit)
    return ''


def build_multi_markdown(runners, side_a, labels, detail_limit=20):
    """Build one report covering every round (B vs A, and C vs A if present)."""
    lines = []
    lines.append('# %s' % labels['title'])
    lines.append('')
    lines.append('- %s: `%s`%s' % (labels['side_a'], side_a.base_url,
                                    ' (%s)' % os.path.basename(side_a.html_file) if side_a.html_file else ''))
    lines.append('  - %s: `%s`' % (labels['resolved_ip'], side_a.ip_text()))
    for runner in runners:
        lines.append('- %s: `%s`%s' % (report_round_label(runner.label, labels),
                                        runner.side_b.base_url,
                                        ' (%s)' % os.path.basename(runner.side_b.html_file)
                                        if runner.side_b.html_file else ''))
        lines.append('  - %s: `%s`' % (labels['resolved_ip'], runner.side_b.ip_text()))
    lines.append('- %s: `%s`' % (labels['config_source'], side_a.config_source))
    lines.append('- %s: %s' % (labels['generated_at'],
                                datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
    lines.append('')
    lines.append('## 1. %s' % labels['summary'])
    lines.append('')
    lines.append('| %s | %s | %s | %s | %s | %s | %s |' % (
        labels['col_round'], labels['col_total'], labels['col_pass'],
        labels['col_diff'], labels['col_error'], labels['col_skip'], labels['col_rate']))
    lines.append('| --- | --- | --- | --- | --- | --- | --- |')
    for runner in runners:
        part = summarize(runner.results)
        compared = part['total'] - part['skipped']
        rate = (part['pass'] * 100.0 / compared) if compared else 0.0
        lines.append('| %s | %d | %d | %d | %d | %d | %.1f%% |' % (
            report_round_label(runner.label, labels), part['total'], part['pass'],
            part['diff'], part['error'], part['skipped'], rate))
    lines.append('')
    if any(summarize(r.results)['skipped'] for r in runners):
        lines.append('> %s' % labels['skipped_help'])
        lines.append('')

    section = 2
    lines.append('## %d. %s' % (section, labels['col_endpoint']))
    lines.append('')
    header = [labels['col_endpoint'], labels['col_api_path'], labels['col_count_a']]
    # One count column per round keeps the item counts of every domain side by
    # side, which is the first thing to look at when a status turns red.
    header.extend('%s %s' % (runner.side_b.name, labels['col_count_side'])
                  for runner in runners)
    header.extend(report_round_label(runner.label, labels) for runner in runners)
    header.append(labels['col_detail'])
    lines.append('| %s |' % ' | '.join(header))
    lines.append('| %s |' % ' | '.join(['---'] * len(header)))
    for row in endpoint_rows(runners):
        cells = [row['name'].replace('|', '/'), api_path_cell(row['path']),
                 str(row['count_a'])]
        for runner in runners:
            result = row['rounds'].get(runner.label)
            cells.append('-' if result is None else str(result['count_b']))
        cells.extend(round_cell_text(row['rounds'].get(runner.label), labels)
                     for runner in runners)
        cells.append(first_issue_text(row['rounds'], runners))
        lines.append('| %s |' % ' | '.join(cells))
    lines.append('')
    lines.append('> %s' % labels['cell_legend'])
    lines.append('')
    section += 1

    lines.append('## %d. %s' % (section, labels['detail']))
    lines.append('')
    lines.append('> %s' % labels['detail_help'])
    lines.append('')
    detail_rows = []
    for runner in runners:
        for result in runner.results:
            for diff in result['diffs'][:detail_limit]:
                detail_rows.append((report_round_label(runner.label, labels), result, diff))
    if detail_rows:
        lines.append('| %s | %s | %s | %s | %s | %s |' % (
            labels['col_round'], labels['col_endpoint'], labels['col_path'],
            labels['col_kind'], labels['col_value_a'], labels['col_value_counterpart']))
        lines.append('| --- | --- | --- | --- | --- | --- |')
        for round_name, result, diff in detail_rows:
            lines.append('| %s | %s | %s | %s | %s | %s |' % (
                round_name, result['name'].replace('|', '/'), diff['path'],
                diff['kind'], diff['value_a'], diff['value_b']))
        truncated = [result for runner in runners for result in runner.results
                     if result['diff_total'] > detail_limit]
        if truncated:
            lines.append('')
            lines.append('> %s (%d)' % (labels['truncated'], detail_limit))
    else:
        lines.append(labels['no_diff'])
    lines.append('')
    section += 1

    lines.append('## %d. %s' % (section, labels['conclusion']))
    lines.append('')
    for runner in runners:
        part = summarize(runner.results)
        if part['diff'] == 0 and part['error'] == 0:
            lines.append('- **%s**: %s' % (report_round_label(runner.label, labels),
                                          labels['all_match']))
        else:
            lines.append('- **%s**: %s (%s %d, %s %d)' % (
                report_round_label(runner.label, labels), labels['has_diff'],
                labels['differences'], part['diff'], labels['errors'], part['error']))
    if any(runner.param_diff for runner in runners):
        lines.append('')
        lines.append('- %s' % labels['params_mismatch'])
    lines.append('')
    section += 1

    lines.append('## %d. %s' % (section, labels['appendix']))
    lines.append('')
    if any(runner.param_diff for runner in runners):
        lines.append('| %s | %s | %s | %s |' % (
            labels['col_round'], labels['col_param'], labels['side_a'],
            labels['side_counterpart']))
        lines.append('| --- | --- | --- | --- |')
        for runner in runners:
            if not runner.param_diff:
                continue
            for key in sorted(runner.param_diff):
                value_a, value_b = runner.param_diff[key]
                lines.append('| %s | %s | %s | %s |' % (
                    report_round_label(runner.label, labels), key,
                    shorten(value_a, 60), shorten(value_b, 60)))
    else:
        lines.append('- %s' % labels['params_same'])
    lines.append('')
    lines.append('---')
    lines.append('*generated by domain_api_comparator.py*')
    return '\n'.join(lines) + '\n'


def build_multi_json(runners, side_a):
    payload = {
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'side_a': {'name': side_a.name, 'base_url': side_a.base_url, 'host': side_a.host,
                   'ips': side_a.ips, 'html_file': side_a.html_file,
                   'config_source': side_a.config_source, 'params': side_a.params},
        'rounds': [],
    }
    for runner in runners:
        payload['rounds'].append({
            'label': runner.label,
            'side_b': {'name': runner.side_b.name, 'base_url': runner.side_b.base_url,
                       'host': runner.side_b.host, 'ips': runner.side_b.ips,
                       'html_file': runner.side_b.html_file,
                       'config_source': runner.side_b.config_source,
                       'params': runner.side_b.params},
            'param_diff': runner.param_diff,
            'summary': summarize(runner.results),
            'results': runner.results,
        })
    return json.dumps(payload, ensure_ascii=False, indent=2)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        usage='%(prog)s [HTML] [DOMAIN_A] [DOMAIN_B] [DOMAIN_C] [options]',
        description='Compare API responses of two or three domains: '
                    'B vs A, plus C vs A when a third domain is given.')
    # Positional shorthand: one HTML shared by all sides plus the domains.
    parser.add_argument('html', nargs='?',
                        help='HTML config shared by all sides, e.g. OS10-prod-QA.html')
    parser.add_argument('domain_a', nargs='?', help='base URL of side A')
    parser.add_argument('domain_b', nargs='?', help='base URL of side B')
    parser.add_argument('--a', dest='url_a', help='base URL of side A, e.g. https://saas.zeasn.tv')
    parser.add_argument('--b', dest='url_b', help='base URL of side B, e.g. https://saas-17.zeasn.tv')
    parser.add_argument('--a-html', dest='html_a', default=None,
                        help='HTML config for side A (default: %s)' % DEFAULT_A_HTML)
    parser.add_argument('--b-html', dest='html_b', default=None,
                        help='HTML config for side B (default: same as --a-html, '
                             'or %s when neither is given)' % DEFAULT_B_HTML)
    parser.add_argument('--profile', dest='profile_name', default=DEFAULT_PROFILE_NAME,
                        help='named profile shared by all sides, e.g. os10; pass none '
                             'to fall back to HTML config (default: %s)' % DEFAULT_PROFILE_NAME)
    parser.add_argument('--profile-file', dest='profile_file',
                        help='profile JSON file (default: %s next to the script)'
                             % DEFAULT_PROFILE_FILE)
    parser.add_argument('domain_c', nargs='?', help='optional base URL of side C')
    parser.add_argument('--c', dest='url_c',
                        help='optional base URL of a third domain; when given, the run '
                             'compares B vs A and C vs A')
    parser.add_argument('--c-html', dest='html_c', default=None,
                        help='HTML config for side C (default: same as side A)')
    parser.add_argument('--c-key', dest='key_c', help='override access key of side C')
    parser.add_argument('--c-secret', dest='secret_c', help='override secret key of side C')
    parser.add_argument('--label-c', dest='label_c', default='C', help='display name of side C')
    parser.add_argument('--a-key', dest='key_a', help='override access key of side A')
    parser.add_argument('--b-key', dest='key_b', help='override access key of side B')
    parser.add_argument('--a-secret', dest='secret_a', help='override secret key of side A')
    parser.add_argument('--b-secret', dest='secret_b', help='override secret key of side B')
    parser.add_argument('--only', default='all',
                        help='what to compare: all | fixed | nodes (default: all)')
    parser.add_argument('--max-nodes', dest='max_nodes', type=int, default=0,
                        help='limit the number of column nodes tested, 0 means no limit')
    parser.add_argument('--list-limit', dest='list_limit', type=int, default=10,
                        help='only compare the first N entries of dataList '
                             '(default: 10, 0 means all)')
    parser.add_argument('--delay', type=float, default=0.3,
                        help='sleep between requests in seconds (default: 0.3)')
    parser.add_argument('--timeout', type=int, default=30, help='request timeout in seconds')
    parser.add_argument('--retries', type=int, default=3, help='retry count per request')
    parser.add_argument('--lang', default='zh', choices=['zh', 'en'],
                        help='report language, zh needs report_labels_zh.json (default: zh)')
    parser.add_argument('--output-dir', dest='output_dir', default=SCRIPT_DIR,
                        help='report output directory (default: script directory)')
    parser.add_argument('--label-a', dest='label_a', default='A', help='display name of side A')
    parser.add_argument('--label-b', dest='label_b', default='B', help='display name of side B')
    parser.add_argument('--skip-fixed', dest='skip_fixed', action='store_true',
                        help='only compare column content nodes')
    # Search API parameters.
    parser.add_argument('--keyword', default='batman',
                        help='search keyword for the search API (default: batman)')
    parser.add_argument('--region-id', dest='region_id', default='65524',
                        help='regionId for the search API (default: 65524)')
    parser.add_argument('--app-channel', dest='app_channel', default='freely',
                        help='appChannel for the search API (default: freely)')
    parser.add_argument('--compare-volatile', dest='compare_volatile', action='store_true',
                        help='also compare live-feed nodes (contentType 21/20/9/6), '
                             'order is ignored but content drift still reported')
    return parser.parse_args(argv)


def apply_html_defaults(args):
    """Resolve config and domains from positional args and options.

    Priority: options (--a/--b/--c, --a-html/--b-html/--c-html) over positional
    (<HTML> <DOMAIN_A> <DOMAIN_B> <DOMAIN_C>). In profile mode the HTML defaults
    are skipped because one profile is shared by all sides. When no domain is
    given at all, the standard three domain set is used as the default.
    """
    if args.profile_name and str(args.profile_name).strip().lower() in NO_CONFIG_VALUES:
        args.profile_name = None
    if args.html:
        if args.html_a is None:
            args.html_a = args.html
        if args.html_b is None:
            args.html_b = args.html
        if args.html_c is None:
            args.html_c = args.html
    if args.domain_a and not args.url_a:
        args.url_a = args.domain_a
    if args.domain_b and not args.url_b:
        args.url_b = args.domain_b
    if args.domain_c and not args.url_c:
        args.url_c = args.domain_c
    if not (args.url_a or args.url_b or args.url_c):
        args.url_a = DEFAULT_URL_A
        args.url_b = DEFAULT_URL_B
        args.url_c = DEFAULT_URL_C
    if not args.profile_name:
        if args.html_a is None:
            args.html_a = DEFAULT_A_HTML
        if args.html_b is None:
            args.html_b = args.html_a
        if args.html_c is None:
            args.html_c = args.html_a
    return args


def main(argv=None):
    args = apply_html_defaults(parse_args(argv))
    labels = load_labels(args.lang)

    profile_config = None
    profile_source = None
    if args.profile_name:
        if args.html or args.html_a or args.html_b or args.html_c:
            print('[warn] HTML config is ignored because --profile is set')
        try:
            profile_config, profile_source = load_profile_config(
                args.profile_name, args.profile_file)
        except Exception as exc:
            print('[error] %s' % exc)
            return 2

    try:
        side_a = resolve_side('a', args.html_a, args.url_a, args.key_a, args.secret_a,
                              profile_config, profile_source)
        side_b = resolve_side('b', args.html_b, args.url_b, args.key_b, args.secret_b,
                              profile_config, profile_source)
    except Exception as exc:
        print('[error] %s' % exc)
        return 2
    side_a.name = args.label_a or side_a.name
    side_b.name = args.label_b or side_b.name

    print('=' * 60)
    print('domain api comparator')
    print('=' * 60)
    print('config source: %s' % side_a.config_source)
    print('side A: %s  -> %s' % (side_a.base_url, side_a.ip_text()))
    print('side B: %s  -> %s' % (side_b.base_url, side_b.ip_text()))
    if args.only == 'nodes':
        args.skip_fixed = True

    runners = []
    runner = DomainComparisonRunner(side_a, side_b, args)
    try:
        runner.run()
    except Exception as exc:
        print('[error] comparison aborted (B vs A): %s' % exc)
        if not runner.results:
            return 2
    runner.label = 'B vs A'
    runner.side_b_label = side_b.host
    runners.append(runner)

    side_c = None
    if args.url_c:
        try:
            side_c = resolve_side('c', args.html_c, args.url_c, args.key_c, args.secret_c,
                                  profile_config, profile_source)
            side_c.name = args.label_c or side_c.name
        except Exception as exc:
            print('[error] side C config failed: %s' % exc)
            return 2
        print('\n' + '#' * 60)
        print('# second round: C vs A')
        print('# side C: %s  -> %s' % (side_c.base_url, side_c.ip_text()))
        print('#' * 60)
        runner_c = DomainComparisonRunner(side_a, side_c, args)
        try:
            runner_c.run()
        except Exception as exc:
            print('[error] comparison aborted (C vs A): %s' % exc)
            if not runner_c.results:
                return 2
        runner_c.label = 'C vs A'
        runner_c.side_b_label = side_c.host
        runners.append(runner_c)

    if not os.path.isdir(args.output_dir):
        os.makedirs(args.output_dir)
    stamp = datetime.now().strftime('%Y%m%d_%H%M')
    # File names stay short: timestamp first, then the config profile (or
    # 'html' for the legacy mode). Domains are already listed in the report.
    config_tag = re.sub(r'[^A-Za-z0-9_.-]+', '_', str(args.profile_name or 'html')).strip('_')
    config_tag = config_tag.upper() or 'HTML'
    md_path = os.path.join(args.output_dir, '%s_%s_Domain_API_Diff_Report.md'
                           % (stamp, config_tag))
    json_path = os.path.join(args.output_dir, '%s_%s_Domain_API_Diff_Detail.json'
                             % (stamp, config_tag))

    write_text_file(md_path, build_multi_markdown(runners, side_a, labels))
    write_text_file(json_path, build_multi_json(runners, side_a))

    totals = {'total': 0, 'pass': 0, 'diff': 0, 'error': 0, 'skipped': 0}
    for item in runners:
        part = summarize(item.results)
        for key in totals:
            totals[key] += part[key]
    print('\n' + '=' * 60)
    for item in runners:
        part = summarize(item.results)
        print('%-9s compared=%-4d passed=%-4d diff=%-4d error=%d'
              % (item.label, part['total'], part['pass'], part['diff'], part['error']))
    print('markdown report    : %s' % md_path)
    print('json detail        : %s' % json_path)
    print('=' * 60)
    return 0 if totals['diff'] == 0 and totals['error'] == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
