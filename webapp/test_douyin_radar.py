"""抖店对标雷达改动的回归检查：默认分类预置、视频号连接默认关（不装证书、不改代理）；
12-17 把关官整改：扫码登录、关掉原版自动更新、页面不露黑话、抖音排最前、左下角名字一行。"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from flask import Flask

import accounts

HERE = Path(__file__).resolve().parent


class DouyinRadarTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.enterContext(patch.object(accounts, 'DB', root / 'library.sqlite3'))
        self.enterContext(patch.dict(accounts.JOBS, {}, clear=True))
        app = Flask(__name__)
        accounts.register(app, lambda: {}, SimpleNamespace(VAULT=root / 'vault', LIBRARY_SUBDIR='视频拆解库'),
                          SimpleNamespace(chat=lambda *a, **k: '{}'), None)
        self.client = app.test_client()

    def names(self):
        return [x['name'] for x in self.client.get('/api/library/categories').get_json()['items']]

    def test_fresh_install_has_ecommerce_categories(self):
        self.assertEqual(set(self.names()), set(accounts.DEFAULT_CATEGORIES))

    def test_deleted_presets_do_not_come_back(self):
        for name in accounts.DEFAULT_CATEGORIES:
            self.client.delete('/api/library/categories', json={'name': name})
        self.assertEqual(self.names(), ['未分类'])
        self.assertEqual(self.names(), ['未分类'], '再读一次也不塞回预置分类')

    def test_new_category_keeps_presets(self):
        self.client.post('/api/library/categories', json={'name': '直播间'})
        self.assertEqual(set(self.names()), {*accounts.DEFAULT_CATEGORIES, '直播间'})

    def test_wx_helper_off_by_default_never_launches(self):
        with patch.object(accounts, '_popen_wx_helper', return_value=True) as popen, \
                patch.object(accounts, 'wx_helper_listening', return_value=False):
            self.assertFalse(accounts.wx_helper_opted_in())
            self.assertFalse(accounts.trigger_wx_helper_async(force=True))
            self.assertFalse(accounts.trigger_wx_helper_async(force=False, only_if_wechat_running=False))
            self.assertFalse(accounts.ensure_wx_helper(wait=0))
            popen.assert_not_called()
        self.assertIs(self.client.get('/api/library/settings').get_json()['wx_helper_enabled'], False)

    def test_opt_in_then_launches_and_can_turn_off(self):
        self.client.post('/api/library/settings', json={'wx_helper_enabled': True})
        self.assertTrue(accounts.wx_helper_opted_in())
        with patch.object(accounts, '_popen_wx_helper', return_value=False) as popen, \
                patch.object(accounts, 'wx_helper_listening', return_value=False):
            accounts.ensure_wx_helper(wait=0)
            popen.assert_called_once()
        self.client.post('/api/library/settings', json={'wx_helper_enabled': False})
        self.assertFalse(accounts.wx_helper_opted_in())
        # 保存别的设置（不带这个键）不改开关
        self.client.post('/api/library/settings', json={'wx_api': 'http://127.0.0.1:2026'})
        self.assertFalse(accounts.wx_helper_opted_in())

    # ---- 12-17 整改 B2：扫码登录 ----
    def test_qr_login_saves_cookie_and_never_returns_it(self):
        fake = {'ok': True, 'cookie': 'sessionid=SECRET123; ttwid=x', 'meta': {'has_session': True}}
        with patch.object(accounts, 'douyin_call', return_value=fake) as call:
            r = self.client.post('/api/library/douyin/qr-login', json={})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('SECRET123', r.get_data(as_text=True), '登录信息不回给页面')
        self.assertEqual(call.call_args[0][0]['action'], 'qr_login')
        self.assertTrue(self.client.get('/api/library/settings').get_json()['has_cookie'])

    def test_qr_login_without_session_is_refused(self):
        with patch.object(accounts, 'douyin_call', return_value={'ok': True, 'cookie': 'ttwid=x', 'meta': {'has_session': False}}):
            r = self.client.post('/api/library/douyin/qr-login', json={})
        self.assertEqual(r.status_code, 400)
        self.assertIn('扫码登录抖音', r.get_json()['error'])
        self.assertFalse(self.client.get('/api/library/settings').get_json()['has_cookie'])

    def test_qr_login_only_one_window(self):
        accounts._QR_LOGIN_LOCK.acquire()
        try:
            with patch.object(accounts, 'douyin_call') as call:
                r = self.client.post('/api/library/douyin/qr-login', json={})
            call.assert_not_called()
        finally:
            accounts._QR_LOGIN_LOCK.release()
        self.assertEqual(r.status_code, 400)
        self.assertIn('登录窗口已经开着了', r.get_json()['error'])


class _FakePage:
    def __init__(self, browser):
        self.browser = browser

    async def goto(self, *a, **k):
        return None

    async def wait_for_selector(self, *a, **k):
        return None

    def is_closed(self):
        return self.browser.closed


class _FakeContext:
    def __init__(self, browser):
        self.browser = browser

    async def add_init_script(self, path=None, **k):
        self.browser.scripts.append(path)

    async def new_page(self):
        return _FakePage(self.browser)

    async def cookies(self):
        self.browser.polls += 1
        if self.browser.close_after and self.browser.polls >= self.browser.close_after:
            self.browser.closed = True
            raise RuntimeError('Target page, context or browser has been closed')
        out = [{'name': 'ttwid', 'value': 'x', 'domain': '.douyin.com'}, {'name': 'other', 'value': 'y', 'domain': '.example.com'}]
        if self.browser.login_after and self.browser.polls >= self.browser.login_after:
            out.append({'name': 'sessionid', 'value': 'abc', 'domain': '.douyin.com'})
        return out


class _FakeBrowser:
    def __init__(self, login_after=0, close_after=0):
        self.login_after, self.close_after, self.polls, self.closed, self.headless = login_after, close_after, 0, False, None
        self.scripts = []

    async def new_context(self, **k):
        return _FakeContext(self)

    def is_connected(self):
        return not self.closed

    async def close(self):
        self.closed = True


class QrLoginFlowTests(unittest.TestCase):
    """douyin_browser.qr_login 的几种结局，不开真浏览器。"""

    def run_flow(self, browser, timeout_s=10):
        import asyncio
        import douyin_browser as db

        class _PW:
            async def __aenter__(self):
                return SimpleNamespace(chromium=None)

            async def __aexit__(self, *a):
                return False

        async def launch(pw, headless=True):
            browser.headless = headless
            return browser

        async def no_sleep(*a, **k):
            return None

        with patch('playwright.async_api.async_playwright', return_value=_PW()), \
                patch.object(db, '_launch_chromium', launch), patch.object(db.asyncio, 'sleep', no_sleep):
            return asyncio.run(db.qr_login(timeout_s=timeout_s, poll_s=0))

    def test_header_keeps_only_douyin_and_needs_live_session(self):
        import douyin_browser as db
        h = db.cookies_to_header([{'name': 'a', 'value': '1', 'domain': '.douyin.com'}, {'name': 'a', 'value': '2', 'domain': 'www.douyin.com'},
                                  {'name': 'x', 'value': '9', 'domain': '.qq.com'}, {'name': '', 'value': 'z', 'domain': '.douyin.com'}])
        self.assertEqual(h, 'a=2')
        self.assertFalse(db.login_done('ttwid=1; LOGIN_STATUS=1'), '只有登录标记、没有会话 Cookie 不算')
        self.assertTrue(db.login_done('sessionid=abc'))
        self.assertFalse(db.login_done('sessionid=abc; sid_guard=abc%7C1000%7C10%7Cx'), '会话已过期不算')

    def test_success_pops_a_visible_window_and_returns_session(self):
        b = _FakeBrowser(login_after=3)
        res = self.run_flow(b)
        self.assertIs(b.headless, False, '扫码要弹出看得见的窗口')
        self.assertTrue(b.scripts and b.scripts[0].endswith('stealth.min.js'), '照 MediaCrawler 先注入抹痕脚本')
        self.assertTrue(res['meta']['has_session'])
        self.assertIn('sessionid=abc', res['cookie'])
        self.assertNotIn('other=', res['cookie'], '别的网站的 Cookie 不带')
        self.assertTrue(b.closed, '登录好了窗口自己关')

    def test_closed_window_says_so_in_plain_words(self):
        with self.assertRaises(ValueError) as ctx:
            self.run_flow(_FakeBrowser(close_after=2))
        self.assertIn('登录窗口被关掉了', str(ctx.exception))

    def test_timeout_says_so_and_closes_window(self):
        import douyin_browser as db
        b = _FakeBrowser()
        clock = iter(range(0, 10000, 7))
        with patch.object(db.asyncio, 'get_running_loop', return_value=SimpleNamespace(time=lambda: next(clock))):
            with self.assertRaises(ValueError) as ctx:
                self.run_flow(b, timeout_s=10)
        self.assertIn('还没扫码', str(ctx.exception))
        self.assertTrue(b.closed)


class UpdatesOffTests(unittest.TestCase):
    """B4：原版自动更新整个关掉——一更新就会换回原版 VideoHot、放出视频号证书页。"""

    def test_backend_never_checks_downloads_or_installs(self):
        import updater
        with patch.object(updater.requests, 'get', side_effect=AssertionError('不许去 GitHub 查原版')):
            info = updater.check_for_updates(force=True)
            self.assertFalse(info['has_update'])
            for res in (updater.start_download(auto_install=True), updater.trigger_install()):
                self.assertFalse(res['ok'])
                self.assertIn('不自动更新', res['error'])

    def test_frontend_has_no_update_entry(self):
        html = (HERE / 'workspace.html').read_text(encoding='utf-8')
        app = (HERE / 'js' / 'app.js').read_text(encoding='utf-8')
        self.assertNotIn('检查软件更新', html)
        self.assertNotIn('<button type="button" id="asideVersionBtn"', html, '版本号只显示、不能点')
        self.assertNotIn('\nupdater.initAutoUpdater();', app, '启动时不查更新')
        self.assertNotIn('updater.mountSettingsUpdater(', app, '设置页不挂更新卡')


class PlainWordsTests(unittest.TestCase):
    """B1 / B2 / B4：主窗口和设置页不露黑话；抖音排最前；扫码为主、手动粘贴收进高级；左下角名字一行。"""
    JARGON = ('Obsidian', 'SQLite', '开源工作台', '零云端锁定', '<kbd>', 'FFmpeg', 'ASR', 'npm ', 'tools/local-asr', 'MCP Server')

    def test_home_hero_has_no_jargon(self):
        js = (HERE / 'integration.js').read_text(encoding='utf-8')
        start = js.index('class="empty scope-placeholder vca-stage"')
        hero = js[start:js.index('</footer>', start)]
        for w in self.JARGON:
            self.assertNotIn(w, hero, f'首页还露着「{w}」')
        self.assertIn('数据只存在你这台电脑上', hero)

    def test_settings_health_rows_in_plain_words(self):
        items = [
            {'key': 'ffmpeg', 'status': 'ok', 'summary': 'ffmpeg version 9.0.2', 'hint': ''},
            {'key': 'asr', 'status': 'error', 'summary': '尚未安装本地转写依赖', 'hint': '请进入 tools/local-asr 目录运行 npm ci'},
            {'key': 'douyin', 'status': 'warn', 'has_runtime': True, 'has_cookie': False, 'summary': '同步组件已就绪，尚未粘贴抖音登录 Cookie', 'hint': '粘贴浏览器 Cookie'},
            {'key': 'llm', 'status': 'warn', 'summary': '未配置 API Key（仅保存口播逐字稿）', 'hint': '在下方「分析模型」填写'},
            {'key': 'vault', 'status': 'warn', 'summary': '目录尚未创建：/Users/x/Documents/ObsidianVault', 'hint': 'Obsidian Vault'},
        ]
        script = ("import { forBoss, missingForBoss } from " + json.dumps((HERE / 'js' / 'health.js').as_uri()) + ";"
                  "const items = JSON.parse(process.argv[1]);"
                  "console.log(JSON.stringify({ rows: items.map(forBoss), missing: missingForBoss(items), ready: missingForBoss(items.map(i => ({ ...i, status: 'ok', has_cookie: true }))) }));")
        out = subprocess.run(['node', '--input-type=module', '-e', script, json.dumps(items, ensure_ascii=False)],
                             capture_output=True, text=True, encoding='utf-8', check=True).stdout
        d = json.loads(out)
        for row in d['rows']:
            shown = row['label'] + row['summary'] + row.get('hint', '')
            for w in self.JARGON + ('Cookie', '/Users', 'version'):
                self.assertNotIn(w, shown, f'{row["key"]} 这行还露着「{w}」')
        self.assertEqual(next(r for r in d['rows'] if r['key'] == 'douyin')['status'], 'error', '没登录抖音算没弄好')
        self.assertEqual(d['missing'], ['还没登录抖音', '扒口播要用的组件没装好'])
        self.assertEqual(d['ready'], [], '都好了就不出黄条')

    def test_douyin_first_and_youtube_last(self):
        intel = (HERE / 'js' / 'intel.js').read_text(encoding='utf-8')
        self.assertIn("[['all', '全部平台'], ['douyin', '抖音'], ['channels', '视频号']]", intel)
        js = (HERE / 'integration.js').read_text(encoding='utf-8')
        for line in [x for x in js.splitlines() if 'YouTube' in x]:
            self.assertLess(line.index('抖音'), line.index('YouTube'), line[:80])

    def test_qr_first_manual_paste_folded(self):
        html = (HERE / 'workspace.html').read_text(encoding='utf-8')
        sec = html[html.index('<section id="douyinSection">'):]
        sec = sec[:sec.index('</section>')]
        self.assertLess(sec.index('扫码登录抖音'), sec.index('<details id="douyinManual"'))
        self.assertIn('<summary>高级：手动粘贴</summary>', sec)
        self.assertNotIn('<details id="douyinManual" open', sec, '手动粘贴默认收起')
        self.assertLess(sec.index('<details id="douyinManual"'), sec.index('<textarea id="cookie"'), '贴 Cookie 的框在高级里面')

    def test_channels_row_hidden_until_turned_on(self):
        js = (HERE / 'js' / 'health.js').read_text(encoding='utf-8')
        self.assertIn("item.key === 'channels' && !wxOn", js)

    def test_stealth_script_shipped(self):
        self.assertTrue((HERE / 'stealth.min.js').is_file())
        self.assertIn('extract-stealth-evasions', (HERE / 'stealth.min.js').read_text(encoding='utf-8')[:400])
        spec = (HERE.parent / 'packaging' / 'videohot.spec').read_text(encoding='utf-8')
        self.assertIn('(str(WEBAPP / "stealth.min.js"), "webapp")', spec, '安装包要带上它')

    def test_sidebar_name_one_line(self):
        css = (HERE / 'workspace.css').read_text(encoding='utf-8')
        self.assertRegex(css, r'\.aside-meta-dot \{ white-space: nowrap;')


if __name__ == '__main__':
    unittest.main()
