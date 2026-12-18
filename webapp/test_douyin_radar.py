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


# ======== 12-18 Leon 卡住：「我添加对标账号……他说抖音采集失败，检查 Cookie，我登上了都」 ========
# 真因：双击打开的软件工作目录是 /，f2 一导入就往 ./logs 写 → OSError → 兜底说成「检查 Cookie」。
# 顺带：链接解析单独兜住，链接不对说链接不对；只有 test_cookie 真没过才叫人重新扫码。

import errno  # noqa: E402
import os  # noqa: E402
import sys  # noqa: E402

import douyin_fetch  # noqa: E402

TARGET = 'MS4wLjABAAAAkiKwiTargetUser'  # 带 i、k：防「re.I + 非 ASCII 反向字符类」把链接截断
SHARER = 'MS4wLjABAAAAsharerSelf'
AUTHOR = 'MS4wLjABAAAAvideoAuthor'
VIDEO_ID = '7698981941239975218'
PHONE_SHARE = f'8- 长按复制此条消息，打开抖音搜索，查看TA的更多作品。 https://v.douyin.com/ltYVXpRHNMM/ 9@5.com :3pm'
SHARE_USER_LOCATION = (f'https://www.iesdouyin.com/share/user/{TARGET}?iid=x&from_ssr=1&sec_uid={TARGET}'
                       f'&ecom_share_track_params=%7B%22secuid%22:%22{SHARER}%22,%22is_ec_shopping%22:%221%22%7D')
SHARE_PAGE = ('<html><script>window._ROUTER_DATA = ' + json.dumps({'loaderData': {'video_layout': None, 'video_(id)/page': {
    'videoInfoRes': {'item_list': [{'aweme_id': VIDEO_ID, 'author': {'nickname': '作者', 'sec_uid': AUTHOR}}]}}}})
    + '</script></html>')


def fake_http(test, routes):
    """把 douyin_fetch 的联网换成假返回。routes: {(host, path 前缀): httpx.Response 或 异常}。"""
    import httpx
    seen = []

    def handler(request):
        seen.append(str(request.url))
        for (host, prefix), answer in routes.items():
            if request.url.host == host and request.url.path.startswith(prefix):
                if isinstance(answer, Exception):
                    raise answer
                return answer
        raise AssertionError(f'不该去请求 {request.url}')

    test.enterContext(patch.object(douyin_fetch, '_http_client',
                                   lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False)))
    return seen


def redirect(location):
    import httpx
    return httpx.Response(302, headers={'Location': location})


def resolve(text, cookie=''):
    import asyncio
    return asyncio.run(douyin_fetch.resolve_douyin_target(text, cookie))


class LinkResolveTests(unittest.TestCase):
    """四种链接各一条：电脑版主页、手机分享整段文字、单条视频、解析不了的（含抖店链接）。"""

    def assert_link_error(self, text, *must):
        with self.assertRaises(douyin_fetch.DouyinLinkError) as ctx:
            resolve(text)
        msg = str(ctx.exception)
        self.assertEqual(ctx.exception.code, 'bad_link')
        self.assertNotIn('Cookie', msg, '链接不对跟登录无关，不许往 Cookie 上带')
        self.assertIn(douyin_fetch.LINK_HINT, msg, '要教人怎么复制主页链接')
        for word in must:
            self.assertIn(word, msg)
        return msg

    def test_1_desktop_profile_link_needs_no_network(self):
        fake_http(self, {})  # 一联网就报错
        self.assertEqual(resolve(f'https://www.douyin.com/user/{TARGET}?from_tab_name=main&vid={VIDEO_ID}'), (TARGET, ''))

    def test_2_phone_share_text_follows_one_hop_and_skips_sharer_secuid(self):
        seen = fake_http(self, {('v.douyin.com', '/'): redirect(SHARE_USER_LOCATION)})
        self.assertEqual(resolve(PHONE_SHARE), (TARGET, ''), '只认路径里的号，ecom 参数里的是分享人自己')
        self.assertEqual(len(seen), 1, '跳一次就够，不去请求主页本身')
        seen.clear()
        self.assertEqual(resolve('https://v.douyin.com/AbCkI9/复制此链接，打开抖音'), (TARGET, ''), '链接后面紧跟中文也要切开')
        self.assertEqual(seen, ['https://v.douyin.com/AbCkI9/'])

    def test_3_single_video_link_switches_to_author(self):
        import httpx
        fake_http(self, {('v.douyin.com', '/'): redirect(f'https://www.iesdouyin.com/share/video/{VIDEO_ID}/?from_ssr=1&sec_uid={SHARER}'),
                         ('www.iesdouyin.com', f'/share/video/{VIDEO_ID}'): httpx.Response(200, text=SHARE_PAGE)})
        for text in (f'https://www.douyin.com/video/{VIDEO_ID}', 'https://v.douyin.com/5iWDBlJGS68/',
                     f'https://www.douyin.com/jingxuan?modal_id={VIDEO_ID}'):
            self.assertEqual(resolve(text), (AUTHOR, douyin_fetch.VIDEO_SWITCHED_NOTE), text)
        self.assertEqual(douyin_fetch.VIDEO_SWITCHED_NOTE, '已换成这条视频的作者')

    def test_3b_video_without_author_gets_link_hint(self):
        import httpx
        fake_http(self, {('www.iesdouyin.com', '/share/'): httpx.Response(200, text='<html>没有数据</html>')})
        self.assert_link_error(f'https://www.douyin.com/video/{VIDEO_ID}', '单条视频')

    def test_4_unresolvable_links_say_not_a_profile(self):
        import httpx
        fake_http(self, {('v.douyin.com', '/shop'): redirect('https://haohuo.jinritemai.com/ecommerce/trade/detail/index.html?id=1'),
                         ('v.douyin.com', '/dead'): httpx.Response(200, text='<html>链接已失效</html>'),
                         ('v.douyin.com', '/down'): httpx.ConnectError('network down')})
        self.assert_link_error('https://v.douyin.com/shop1/', '不是账号主页', '抖店店铺链接、商品链接不行')
        self.assert_link_error('https://v.douyin.com/dead1/', '不是账号主页')
        self.assert_link_error('https://v.douyin.com/down1/', '没打开')
        self.assert_link_error('https://haohuo.jinritemai.com/views/product/item2?id=3', '抖店店铺链接、商品链接不行')
        self.assert_link_error('dy_shop_123', '只填抖音号')
        self.assert_link_error(f'https://www.douyin.com/user/self', '不是账号主页')

    def test_worker_reports_link_error_with_code_not_cookie(self):
        import asyncio
        import httpx
        fake_http(self, {('v.douyin.com', '/'): httpx.Response(200, text='')})
        with patch.object(douyin_fetch, '_fetch_profile_fast', side_effect=AssertionError('链接没过不该去拉资料')):
            with self.assertRaises(douyin_fetch.DouyinLinkError):
                asyncio.run(douyin_fetch.fetch({'action': 'profile', 'url': 'https://v.douyin.com/x1/', 'cookie': 'sessionid=a'}))


class _FakeSession:
    test_cookie_error = None

    def __init__(self, cookie):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def fetch_profile(self, uid):
        raise ValueError('未能读取到抖音账号昵称，请检查 Cookie 是否有效或主页链接是否正确')

    async def test_cookie(self, uid):
        if self.test_cookie_error:
            raise self.test_cookie_error
        return {'ok': True, 'valid': True}


class LoginDecisionTests(unittest.TestCase):
    """只有 test_cookie 真没过才叫人重新扫码。"""

    def run_profile(self, test_cookie_error):
        import asyncio
        import douyin_browser

        async def no_fast(cfg, uid):
            return None

        session = type('S', (_FakeSession,), {'test_cookie_error': test_cookie_error})
        with patch.object(douyin_fetch, '_fetch_profile_fast', no_fast), patch.object(douyin_browser, 'DouyinBrowserSession', session):
            return asyncio.run(douyin_fetch.fetch({'action': 'profile', 'url': f'https://www.douyin.com/user/{TARGET}', 'cookie': 'sessionid=a'}))

    def test_login_really_broken_says_scan_again(self):
        with self.assertRaises(douyin_fetch.DouyinLoginError) as ctx:
            self.run_profile(ValueError('抖音登录过期了'))
        self.assertEqual(ctx.exception.code, 'login_expired')
        self.assertIn('扫码登录抖音', str(ctx.exception))

    def test_login_fine_does_not_mention_login(self):
        with self.assertRaises(ValueError) as ctx:
            self.run_profile(None)
        self.assertNotIsInstance(ctx.exception, douyin_fetch.DouyinLoginError)
        self.assertNotIn('扫码', str(ctx.exception))
        self.assertNotIn('Cookie', str(ctx.exception))
        self.assertIn('手动填', str(ctx.exception))


class ReadOnlyCwdTests(unittest.TestCase):
    """真因那条：工作目录不可写（双击打开是 /，Windows 装在 Program Files），短链接那条路不能因为写文件失败报错。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name) / 'data'
        self.data.mkdir()
        self.ro = Path(tmp.name) / 'readonly'
        self.ro.mkdir()
        self.ro.chmod(0o555)
        self.addCleanup(self.ro.chmod, 0o755)
        if os.access(self.ro, os.W_OK):
            self.skipTest('当前用户无视只读权限（root），测不了')

    def run_worker(self, body):
        script = (
            'import sys, json, httpx\n'
            f'sys.path.insert(0, {str(HERE)!r})\n'
            'import douyin_fetch\n' + body)
        env = {**os.environ, 'VCA_DATA_DIR': str(self.data)}
        proc = subprocess.run([sys.executable, '-c', script], cwd=self.ro, env=env, input='', text=True,
                              capture_output=True, encoding='utf-8', timeout=60)
        return proc, [json.loads(x) for x in proc.stdout.splitlines() if x.startswith('{')]

    def test_short_link_resolves_in_read_only_cwd(self):
        body = (
            'def handler(req):\n'
            f'    return httpx.Response(302, headers={{"Location": {SHARE_USER_LOCATION!r}}})\n'
            'douyin_fetch._http_client = lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False)\n'
            'import io\n'
            f'sys.stdin = io.StringIO(json.dumps({{"action": "resolve_url", "url": {PHONE_SHARE!r}}}))\n'
            'douyin_fetch.main()\n'
            'import importlib.util\n'
            'if importlib.util.find_spec("f2"):\n'
            '    import f2.log.logger  # f2 一导入就往 ./logs 写；切到数据目录后不能再炸\n'
            'import os\n'
            'print(json.dumps({"cwd": os.getcwd(), "f2_logs_in_data": os.path.isdir("logs")}))\n')
        proc, lines = self.run_worker(body)
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
        self.assertEqual(lines[0].get('remote_id'), TARGET, lines)
        self.assertEqual(Path(lines[1]['cwd']).resolve(), self.data.resolve(), 'worker 自己切到数据目录')

    def test_f2_import_really_breaks_in_read_only_cwd(self):
        """反证：不切目录时 f2 确实会炸——证明上一条测到了真问题。"""
        import importlib.util
        if not importlib.util.find_spec('f2'):
            self.skipTest('没装 f2')
        proc, _ = self.run_worker('import f2.log.logger\n')
        self.assertNotEqual(proc.returncode, 0)
        self.assertRegex(proc.stderr, r'(PermissionError|OSError|Read-only)')

    def test_douyin_call_and_events_get_writable_cwd(self):
        seen = {}

        def fake_run(cmd, **kw):
            seen['run'] = kw.get('cwd')
            return subprocess.CompletedProcess(cmd, 0, stdout='{"ok": true}', stderr='')

        def fake_popen(cmd, **kw):
            seen['popen'] = kw.get('cwd')
            raise RuntimeError('stop')

        old = os.getcwd()
        os.chdir(self.ro)  # 模拟双击打开：主进程工作目录不可写
        self.addCleanup(os.chdir, old)
        with patch.dict(os.environ, {'VCA_DATA_DIR': str(self.data)}), \
                patch.object(accounts, 'douyin_command', return_value=['worker']), \
                patch.object(accounts.subprocess, 'run', fake_run), patch.object(accounts.subprocess, 'Popen', fake_popen):
            accounts.douyin_call({'action': 'resolve_url', 'url': 'x'})
            with self.assertRaises(RuntimeError):
                next(accounts.douyin_events({'accounts': [{'id': 1}]}))
        for key in ('run', 'popen'):
            self.assertTrue(seen.get(key), f'{key} 没指定 cwd')
            self.assertTrue(os.access(seen[key], os.W_OK), f'{key} 的 cwd 不可写：{seen[key]}')
            self.assertEqual(Path(seen[key]).resolve(), self.data.resolve())

    def test_local_errors_never_blamed_on_cookie_and_go_to_log(self):
        with patch.dict(os.environ, {'VCA_DATA_DIR': str(self.data)}):
            res = douyin_fetch.unexpected_error_result(OSError(errno.EROFS, 'Read-only file system: logs sessionid=SECRET9'), 'resolve_url')
            self.assertEqual(res['error'], douyin_fetch.LOCAL_FAIL_MSG)
            self.assertEqual(res['error_code'], 'app_error')
            self.assertNotIn('Cookie', res['error'])
            self.assertNotIn('OSError', res['error'], '错误类型只进日志，不给用户看')
            for exc in (PermissionError(13, 'denied'), FileNotFoundError(2, 'x')):
                self.assertEqual(douyin_fetch.unexpected_error_result(exc)['error_code'], 'app_error')
            for exc in (TimeoutError(), ConnectionResetError(54, 'reset')):
                net = douyin_fetch.unexpected_error_result(exc)
                self.assertEqual(net['error'], douyin_fetch.GENERIC_FAIL_MSG, '网络超时不算软件坏了')
                self.assertNotIn('Cookie', net['error'])
        log = (self.data / 'logs' / 'douyin-worker.log').read_text(encoding='utf-8')
        self.assertIn('OSError', log)
        self.assertIn('action=resolve_url', log)
        self.assertNotIn('SECRET9', log, '登录信息打码')


class ApiErrorCodeTests(unittest.TestCase):
    """前端按错误类别出「去扫码登录」按钮，不再看文字里有没有 Cookie。"""

    def setUp(self):
        DouyinRadarTests.setUp(self)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.dict(os.environ, {'VCA_DATA_DIR': tmp.name}))  # worker 日志别写进源码目录

    def test_bad_link_rejected_before_login_check(self):
        with patch.object(accounts, 'douyin_call', side_effect=AssertionError('不联网就能判')):
            r = self.client.post('/api/library/douyin/resolve', json={'url': 'https://haohuo.jinritemai.com/views/product/item2?id=3'})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.get_json()['error_code'], 'bad_link')
        self.assertNotIn('Cookie', r.get_json()['error'])

    def test_not_logged_in_points_to_qr_login(self):
        r = self.client.post('/api/library/douyin/resolve', json={'url': f'https://www.douyin.com/user/{TARGET}'})
        self.assertEqual(r.get_json()['error_code'], 'not_logged_in')
        self.assertIn('扫码登录抖音', r.get_json()['error'])

    def test_worker_error_code_reaches_page(self):
        self.client.post('/api/library/settings', json={'douyin_cookie': 'sessionid=demo'})
        out = json.dumps({'error': douyin_fetch.LOGIN_EXPIRED_MSG, 'error_code': 'login_expired'}, ensure_ascii=False)
        with patch.object(accounts, 'douyin_command', return_value=['worker']), \
                patch.object(accounts.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, stdout=out, stderr='')):
            r = self.client.post('/api/library/douyin/resolve', json={'url': PHONE_SHARE})
        self.assertEqual(r.get_json()['error_code'], 'login_expired')
        with patch.object(accounts, 'douyin_command', return_value=['worker']), \
                patch.object(accounts.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1, stdout='', stderr='Traceback OSError')):
            r = self.client.post('/api/library/douyin/resolve', json={'url': PHONE_SHARE})
        self.assertEqual(r.get_json()['error_code'], 'app_error', 'worker 崩了是软件的错')
        self.assertNotIn('Cookie', r.get_json()['error'])

    def test_manual_name_with_video_link_saves_author_and_says_so(self):
        with patch.object(accounts, 'douyin_call', return_value={'ok': True, 'remote_id': AUTHOR, 'note': douyin_fetch.VIDEO_SWITCHED_NOTE}):
            r = self.client.post('/api/library/accounts', json={'platform': 'douyin', 'name': '对标A', 'source': f'https://www.douyin.com/video/{VIDEO_ID}'})
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(r.get_json()['note'], '已换成这条视频的作者')
        item = next(x for x in self.client.get('/api/library/accounts').get_json()['items'] if x['platform'] == 'douyin')
        self.assertEqual(item['source'], f'https://www.douyin.com/user/{AUTHOR}')

    def test_add_dialog_shows_examples_and_login_button_by_code(self):
        html = (HERE / 'workspace.html').read_text(encoding='utf-8')
        dlg = html[html.index('<dialog id="addDialog"'):]
        dlg = dlg[:dlg.index('</dialog>')]
        tip = dlg[dlg.index('id="dySourceExamples"'):]
        tip = tip[:tip.index('</small>')]
        for word in ('能贴', '主页分享出来的整段文字', 'douyin.com/user/', '不能贴', '抖店店铺链接', '商品链接'):
            self.assertIn(word, tip)
        self.assertNotIn("msg.includes('Cookie')", html, '不再看文字里有没有 Cookie')
        self.assertIn("['login_expired','not_logged_in'].includes(e.code)", html)
        self.assertIn("err.code=data.error_code||''", html)


class PackagingScriptTests(unittest.TestCase):
    """出包脚本的坑：12-18 重打 v1.1.1 时实踩。"""
    ROOT = HERE.parent

    def test_shell_vars_next_to_chinese_are_braced(self):
        # bash 在 UTF-8 下会把紧跟的中文字节吃进变量名：「$aid，」→ 变量「aid\xef」未定义，脚本直接退出
        import re
        pat = re.compile(r'\$[A-Za-z_][A-Za-z0-9_]*(?=[^\x00-\x7f])')
        for sh in sorted((self.ROOT / 'packaging').glob('*.sh')):
            for no, line in enumerate(sh.read_text(encoding='utf-8').splitlines(), 1):
                if line.lstrip().startswith('#'):
                    continue
                self.assertIsNone(pat.search(line), f'{sh.name}:{no} 变量紧跟中文要写成 ${{变量}}：{line.strip()[:80]}')

    def test_acceptance_opens_like_a_double_click(self):
        sh = (self.ROOT / 'packaging' / 'accept_macos_dmg.sh').read_text(encoding='utf-8')
        code = '\n'.join(x for x in sh.splitlines() if not x.lstrip().startswith('#'))
        self.assertIn('open -n --env VCA_DATA_DIR=', code, '要像客户一样双击打开（工作目录是 /）')
        self.assertNotIn('Contents/MacOS/VideoHot', code, '不许从终端直接跑二进制')
        self.assertNotIn('osascript', code, '不许按应用名退出：会把用户开着的正式版一起关掉')
        self.assertIn('https://v.douyin.com/ltYVXpRHNMM/', code, '用真分享链接')
        doc = (self.ROOT / '给AI-怎么重打.md').read_text(encoding='utf-8')
        self.assertIn('accept_macos_dmg.sh', doc)
        self.assertIn('没在真 Windows 上装过', doc)


class LlmFriendlyErrorTests(unittest.TestCase):
    """AI 接口：DeepSeek 余额为 0 回 402，不许把英文 JSON 甩给用户。不真调付费接口。"""

    def call(self, status, body, provider='deepseek'):
        import llm
        fake = SimpleNamespace(status_code=status, text=body, json=lambda: json.loads(body))
        with patch.object(llm.requests, 'post', return_value=fake) as post:
            res = llm.test_connection({'provider': provider, 'api_key': 'sk-test'})
        post.assert_called()
        return res

    def test_402_no_balance_in_plain_words(self):
        res = self.call(402, '{"error":{"message":"Insufficient Balance","type":"unknown_error","param":null,"code":"invalid_request_error"}}')
        self.assertFalse(res['ok'])
        self.assertIn('这把钥匙没余额了', res['msg'])
        for w in ('{', 'Insufficient', 'HTTP', 'invalid_request_error'):
            self.assertNotIn(w, res['msg'])

    def test_other_vendors_no_balance_and_bad_key(self):
        zhipu = self.call(429, '{"error":{"code":"1113","message":"余额不足或无可用资源包,请充值。"}}', 'zhipu')
        self.assertIn('这把钥匙没余额了', zhipu['msg'])
        bad = self.call(401, '{"error":{"message":"Authentication Fails, Your api key is invalid"}}')
        self.assertIn('钥匙用不了', bad['msg'])
        self.assertNotIn('{', bad['msg'])


if __name__ == '__main__':
    unittest.main()
