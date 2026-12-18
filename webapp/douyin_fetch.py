"""Run F2 in its own environment. Stdout carries only JSON page/account events."""
import asyncio
import contextlib
import json
import os
import random
import re
import sys
from urllib.parse import parse_qs, urljoin, urlparse

from sync_policy import PagePolicy

# ---- 抖店对标雷达（12-18）：链接解析单独兜住，链接不对就说链接不对，不再往 Cookie 上带 ----
LINK_HINT = '请在抖音里打开对方主页，点右上角分享，复制链接再贴进来'
NOT_PROFILE_MSG = f'这条链接不是账号主页。{LINK_HINT}'
SHOP_LINK_NOTE = '（抖店店铺链接、商品链接不行）'
VIDEO_SWITCHED_NOTE = '已换成这条视频的作者'
LOGIN_EXPIRED_MSG = '抖音登录过期了：到「连接与设置 → 抖音」点「扫码登录抖音」重新扫一次'
PROFILE_UNREADABLE_MSG = '链接没问题，登录也正常，但这次没读到这个号的名字（抖音临时没返回）。过一会儿再点「识别名称」，或者直接手动填「账号名称 / 备注」再保存'
GENERIC_FAIL_MSG = '抖音这次没取到数据（网络或抖音临时出错），过一会儿再试。'


class DouyinLinkError(ValueError):
    """贴进来的东西不是能用的账号主页链接。和登录无关。"""
    code = 'bad_link'


class DouyinLoginError(ValueError):
    """真测过登录（test_cookie 没过），要重新扫码。"""
    code = 'login_expired'


# 只认 ASCII 可见字符（去掉引号和尖括号），分享文字里链接后面紧跟中文也能切开。
# 不能写成 re.I + [^\u0080-\uffff]：忽略大小写时 İ、K（开尔文）会折叠成 i、k，链接在 douy|in 处被截断
_URL_RE = re.compile(r'(?i:https?)://[\x21\x23-\x26\x28-\x3b\x3d\x3f-\x7e]+')
_SHORT_HOSTS = {'v.douyin.com'}
_PAGE_HOSTS = {'douyin.com', 'www.douyin.com', 'm.douyin.com', 'iesdouyin.com', 'www.iesdouyin.com'}
_USER_PATH_RE = re.compile(r'^/(?:share/)?user/([^/?#]+)')  # 和上游一样宽松：已存的账号同步时也走这里
_WORK_PATH_RE = re.compile(r'^/(?:share/)?(video|note|slides)/(\d{6,})')
_ROUTER_DATA_RE = re.compile(r'window\._ROUTER_DATA\s*=\s*(\{.*?\})\s*</script>', re.S)
_MOBILE_UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 '
              '(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1')


def _host(url: str) -> str:
    return (urlparse(url).hostname or '').lower()


def _not_profile(url: str) -> DouyinLinkError:
    shop = any(k in _host(url) for k in ('jinritemai', 'fxg.', 'haohuo', 'ecombdapi'))
    return DouyinLinkError(NOT_PROFILE_MSG + (SHOP_LINK_NOTE if shop else ''))


def classify_douyin_url(url: str):
    """只看一条抖音网址本身（不联网）：('user', sec_uid) | ('short', url) | ('work', (类型, 作品ID))。"""
    host = _host(url)
    if host in _SHORT_HOSTS:
        return 'short', url
    if host not in _PAGE_HOSTS:
        raise _not_profile(url)
    parsed = urlparse(url)
    found = _USER_PATH_RE.match(parsed.path or '')
    if found and found.group(1).lower() != 'self':  # user/self 是「我」的主页，不是对方
        return 'user', found.group(1)
    work = _WORK_PATH_RE.match(parsed.path or '')
    if work:
        return 'work', (work.group(1), work.group(2))
    modal = (parse_qs(parsed.query).get('modal_id') or [''])[0]  # 电脑版首页/搜索页点开的视频
    if re.fullmatch(r'\d{6,}', modal):
        return 'work', ('video', modal)
    raise _not_profile(url)


def classify_douyin_link(text: str):
    """从用户贴的整段文字里挑出抖音链接并分类（不联网）。贴的不对直接抛 DouyinLinkError。"""
    raw = str(text or '').strip()
    if not raw:
        raise DouyinLinkError(f'还没贴链接。{LINK_HINT}')
    urls = _URL_RE.findall(raw)
    if not urls:
        raise DouyinLinkError(f'只填抖音号或名字找不到人。{LINK_HINT}')
    url = next((u for u in urls if _host(u) in _SHORT_HOSTS | _PAGE_HOSTS), urls[0])
    return classify_douyin_url(url)


def _http_client():
    """测试里换成 httpx.MockTransport。httpx 是 f2 的依赖，有 f2 的地方就有它。"""
    import httpx
    return httpx.AsyncClient(follow_redirects=False, timeout=12,
                             headers={'User-Agent': _MOBILE_UA, 'Accept-Language': 'zh-CN,zh;q=0.9'})


async def _follow_short_link(url: str):
    """v.douyin.com 自己跟跳转（最多 4 跳），只认路径里的 sec_uid。
    跳转地址里 ecom_share_track_params 也带一个 secuid，那是分享人自己的，不能拿。"""
    current = url
    async with _http_client() as client:
        for _ in range(4):
            try:
                resp = await asyncio.wait_for(client.get(current), timeout=15)
            except Exception as exc:
                raise DouyinLinkError(f'这条分享链接没打开：可能链接过期了，也可能网络不通。{LINK_HINT}') from exc
            location = resp.headers.get('location')
            if not location:
                break
            current = urljoin(current, location)
            if _host(current) in _SHORT_HOSTS:
                continue
            try:
                return classify_douyin_url(current)
            except DouyinLinkError:
                if _host(current) not in _PAGE_HOSTS:
                    raise
    raise _not_profile(current)


def _author_from_share_page(html: str) -> str:
    """iesdouyin.com/share/video/<ID> 的页面里自带作者，不用登录。"""
    found = _ROUTER_DATA_RE.search(html or '')
    if not found:
        return ''
    try:
        data = json.loads(found.group(1))
    except ValueError:
        return ''
    for page in (data.get('loaderData') or {}).values():
        if not isinstance(page, dict):
            continue
        for item in ((page.get('videoInfoRes') or {}).get('item_list') or []):
            sec_uid = str(((item or {}).get('author') or {}).get('sec_uid') or '')
            if sec_uid.startswith('MS4'):
                return sec_uid
    return ''


def _f2_options(cookie: str) -> dict:
    return {'cookie': cookie, 'timeout': 15, 'max_retries': 1, 'headers': {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
        'Referer': 'https://www.douyin.com/'}}


async def _author_via_f2(aweme_id: str, cookie: str) -> str:
    from f2.apps.douyin.crawler import DouyinCrawler
    from f2.apps.douyin.model import PostDetail
    async with DouyinCrawler(_f2_options(cookie)) as crawler:
        raw = await asyncio.wait_for(crawler.fetch_post_detail(PostDetail(aweme_id=aweme_id)), timeout=15)
    sec_uid = str((((raw or {}).get('aweme_detail') or {}).get('author') or {}).get('sec_uid') or '')
    return sec_uid if sec_uid.startswith('MS4') else ''


async def _author_of_work(kind: str, aweme_id: str, cookie: str = '') -> str:
    async with _http_client() as client:
        for page_kind in dict.fromkeys((kind if kind in ('video', 'note') else 'video', 'video')):
            try:
                resp = await asyncio.wait_for(
                    client.get(f'https://www.iesdouyin.com/share/{page_kind}/{aweme_id}/'), timeout=15)
                sec_uid = _author_from_share_page(resp.text)
            except Exception:
                sec_uid = ''
            if sec_uid:
                return sec_uid
    if cookie:
        try:
            return await _author_via_f2(aweme_id, cookie)
        except Exception:
            return ''
    return ''


async def resolve_douyin_target(url_or_text: str, cookie: str = ''):
    """返回 (sec_uid, 提示)。贴的是单条视频就换成作者主页，提示「已换成这条视频的作者」。"""
    kind, value = classify_douyin_link(url_or_text)
    if kind == 'short':
        kind, value = await _follow_short_link(value)
    if kind == 'user':
        return value, ''
    sec_uid = await _author_of_work(*value, cookie=cookie)
    if not sec_uid:
        raise DouyinLinkError(f'这是单条视频的链接，没读到作者主页。{LINK_HINT}')
    return sec_uid, VIDEO_SWITCHED_NOTE


async def resolve_sec_user_id(url_or_text: str) -> str:
    return (await resolve_douyin_target(url_or_text))[0]


def _pick_avatar(user: dict) -> str:
    if not isinstance(user, dict):
        return ''
    for key in ('avatar_thumb', 'avatar_medium', 'avatar_larger'):
        urls = (user.get(key) or {}).get('url_list') or []
        if urls:
            return str(urls[0])
    return ''


async def fetch_profile(crawler, cfg):
    from f2.apps.douyin.model import UserPost, UserProfile
    uid = await resolve_sec_user_id(cfg.get('url', ''))
    user = {}
    try:
        raw = await asyncio.wait_for(
            crawler.fetch_user_profile(UserProfile(sec_user_id=uid)), timeout=20
        )
        if isinstance(raw, dict) and not raw.get('status_code', 0):
            user = raw.get('user') or {}
    except Exception:
        user = {}

    nickname = str(user.get('nickname') or '').strip()
    avatar = _pick_avatar(user)
    if not nickname:
        raw_post = await asyncio.wait_for(
            crawler.fetch_user_post(UserPost(sec_user_id=uid, max_cursor=0, count=5)), timeout=25
        )
        if not isinstance(raw_post, dict) or raw_post.get('status_code', 0) or not isinstance(raw_post.get('aweme_list'), list):
            raise ValueError('抖音没有返回有效账号信息，请检查 Cookie 是否有效或主页链接是否正确')
        for item in raw_post.get('aweme_list') or []:
            author = item.get('author') or item.get('user_info') or {}
            nickname = str(author.get('nickname') or '').strip()
            avatar = avatar or _pick_avatar(author)
            if nickname:
                break
    if not nickname:
        raise ValueError('未能读取到抖音账号昵称，请检查 Cookie 是否有效后重试')
    return {
        'ok': True,
        'remote_id': uid,
        'source': f'https://www.douyin.com/user/{uid}',
        'name': nickname,
        'avatar': avatar,
        'unique_id': str(user.get('unique_id') or '').strip(),
        'follower_count': user.get('follower_count'),
        'aweme_count': user.get('aweme_count'),
    }


async def test_cookie_health(crawler, cfg):
    from f2.apps.douyin.model import UserPost, UserProfile
    uid = await resolve_sec_user_id(cfg.get('url', ''))
    profile_ok = False
    try:
        raw_profile = await asyncio.wait_for(
            crawler.fetch_user_profile(UserProfile(sec_user_id=uid)), timeout=15
        )
        profile_ok = bool(isinstance(raw_profile, dict) and not raw_profile.get('status_code', 0)
                          and (raw_profile.get('user') or {}).get('nickname'))
    except Exception:
        profile_ok = False
    try:
        raw_post = await asyncio.wait_for(
            crawler.fetch_user_post(UserPost(sec_user_id=uid, max_cursor=0, count=5)), timeout=20
        )
        if isinstance(raw_post, dict) and not raw_post.get('status_code', 0) and isinstance(raw_post.get('aweme_list'), list):
            return {'ok': True, 'valid': True}
    except Exception:
        pass
    if profile_ok:
        raise ValueError('当前 Cookie 已部分失效（能识别账号名，但无法拉取作品列表），请按下方步骤重新登录抖音并复制完整 Cookie 覆盖保存')
    raise ValueError('当前 Cookie 已失效或无效，请按下方步骤重新登录抖音并复制完整 Cookie 保存')


async def fetch_account(crawler, model, cfg, emit):
    uid = await resolve_sec_user_id(cfg['url'])
    policy = PagePolicy(cfg.get('mode','incremental'), cfg.get('known_ids',[]),
                        cfg.get('max_pages'), cfg.get('stop_after_known',6))
    items, cursor, cursors, seen = [], 0, set(), set()
    for page in range(1, policy.limit+1):
        for attempt in range(3):
            try:
                raw = await asyncio.wait_for(crawler.fetch_user_post(
                    model(sec_user_id=uid,max_cursor=cursor,count=20)), timeout=35)
                if not isinstance(raw,dict) or raw.get('status_code',0) or not isinstance(raw.get('aweme_list'),list):
                    raise ValueError('抖音没有返回有效作品数据，请检查平台访问状态')
                break
            except Exception:
                if attempt == 2:
                    raise
                await asyncio.sleep(2**attempt + random.uniform(.8,1.2))
        batch = raw['aweme_list']
        if not batch and raw.get('has_more'):
            raise ValueError('平台仍有后续分页但返回空列表')
        ids = list(dict.fromkeys(str(x['aweme_id']) for x in batch if x.get('aweme_id')))
        fresh = [wid for wid in ids if wid not in seen]
        if batch and not fresh:
            raise ValueError('平台重复返回相同作品')
        seen.update(fresh)
        if emit and batch:
            emit({'id':cfg.get('id'), 'page_items':batch})
        elif not emit:
            items.extend(batch)
        if not raw.get('has_more'):
            return {'items':items,'exhausted':True}
        if policy.stop(fresh) or (page == policy.limit and (cfg.get('max_pages') or policy.mode == 'recent')):
            return {'items':items,'exhausted':False,'limited':True}
        cursor = raw.get('max_cursor')
        if cursor is None or cursor in cursors:
            raise ValueError('分页标记重复')
        cursors.add(cursor)
        if page < policy.limit:
            await asyncio.sleep(random.uniform(.8,1.2))
    raise ValueError('超过分页上限')


async def _fetch_profile_fast(cfg, uid):
    from f2.apps.douyin.crawler import DouyinCrawler
    from f2.apps.douyin.model import UserProfile
    async with DouyinCrawler(_f2_options(cfg['cookie'])) as crawler:
        raw = await asyncio.wait_for(
            crawler.fetch_user_profile(UserProfile(sec_user_id=uid)), timeout=15
        )
    if not isinstance(raw, dict) or raw.get('status_code', 0):
        return None
    user = raw.get('user') or {}
    nickname = str(user.get('nickname') or '').strip()
    if not nickname:
        return None
    return {
        'ok': True,
        'remote_id': uid,
        'source': f'https://www.douyin.com/user/{uid}',
        'name': nickname,
        'avatar': _pick_avatar(user),
        'unique_id': str(user.get('unique_id') or '').strip(),
        'follower_count': user.get('follower_count'),
        'aweme_count': user.get('aweme_count'),
    }


def _is_captcha(exc) -> bool:
    return '安全验证' in str(exc)


async def _profile(cfg, uid, note):
    try:
        fast = await _fetch_profile_fast(cfg, uid)
        if fast:
            return {**fast, 'note': note}
    except Exception:
        pass
    from douyin_browser import DouyinBrowserSession
    async with DouyinBrowserSession(cfg['cookie']) as session:
        try:
            return {**(await session.fetch_profile(uid)), 'note': note}
        except Exception as exc:
            if _is_captcha(exc):
                raise
        # 链接没问题、名字没读到：真测一次登录。test_cookie 不过才叫人重新扫码
        try:
            await session.test_cookie(uid)
        except ValueError as exc:
            if _is_captcha(exc):
                raise
            raise DouyinLoginError(LOGIN_EXPIRED_MSG) from exc
        except Exception:
            pass
    raise ValueError(PROFILE_UNREADABLE_MSG)


async def fetch(cfg, emit=None):
    action = cfg.get('action')
    if action == 'qr_login':  # 抖店对标雷达：弹浏览器扫码登录，不需要事先有 Cookie
        from douyin_browser import qr_login, QR_LOGIN_TIMEOUT
        return await qr_login(int(cfg.get('timeout') or QR_LOGIN_TIMEOUT))
    if action in ('resolve_url', 'profile'):
        # 先把链接解析单独做完：链接不对就说链接不对，跟登录无关
        uid, note = await resolve_douyin_target(cfg.get('url', ''), cfg.get('cookie') or '')
        if action == 'resolve_url':
            return {'ok': True, 'remote_id': uid, 'source': f'https://www.douyin.com/user/{uid}', 'note': note}
    if not cfg.get('cookie'):
        raise ValueError('需要抖音登录 Cookie')

    if action == 'profile':
        return await _profile(cfg, uid, note)

    from douyin_browser import DouyinBrowserSession
    async with DouyinBrowserSession(cfg['cookie']) as session:
        if action == 'test_cookie':
            uid = await resolve_sec_user_id(cfg.get('url', ''))
            try:
                return await session.test_cookie(uid)
            except ValueError as exc:
                if _is_captcha(exc):
                    raise
                raise DouyinLoginError(str(exc)) from exc
        if 'accounts' not in cfg:
            uid = await resolve_sec_user_id(cfg.get('url', ''))
            return await session.fetch_account(uid, cfg, emit)
        results = []
        for idx, account in enumerate(cfg['accounts']):
            if idx > 0:
                await asyncio.sleep(random.uniform(1.0, 2.0))
            try:
                uid = await resolve_sec_user_id(account.get('url', ''))
                result = await session.fetch_account(uid, account, emit)
            except BrokenPipeError:
                raise
            except ValueError as exc:
                result = {'error': str(exc), 'error_code': getattr(exc, 'code', '')}
            except Exception as exc:
                result = unexpected_error_result(exc, 'sync')
            event = {'id': account['id'], 'done': True, **result}
            if emit:
                event.pop('items', None)
                emit(event)
            else:
                results.append(event)
        return {'accounts': results}


# ---- 12-18 真因：双击打开的软件工作目录是 /（Windows 装在 Program Files 也不可写），
# f2 一导入就往 ./logs 建目录，抛 OSError，以前被兜底说成「检查 Cookie」 ----
LOCAL_FAIL_MSG = '软件自己出错了，不是登录或链接的问题。关掉软件重新打开再试一次。'
_NETWORK_OS_ERRORS = (ConnectionError, TimeoutError)


def _writable(path) -> bool:
    try:
        return os.path.isdir(path) and os.access(path, os.W_OK | os.X_OK)
    except OSError:
        return False


def worker_data_dir() -> str:
    """软件自己的数据目录（Mac：~/Library/Application Support/VideoHot；Windows：%APPDATA%\\VideoHot；
    免安装版：程序旁的 data）。拿不到或不可写就用系统临时目录。"""
    try:
        import app_paths
        target = str(app_paths.data_dir())
        if _writable(target):
            return target
    except Exception:
        pass
    import tempfile
    return tempfile.gettempdir()


def enter_data_dir() -> str:
    """worker 一开头就切到可写的数据目录，再导入 f2。"""
    target = worker_data_dir()
    try:
        os.chdir(target)
    except OSError:
        import tempfile
        target = tempfile.gettempdir()
        os.chdir(target)
    return target


def is_local_error(exc) -> bool:
    """本机文件出错（只读目录、没权限、磁盘满、文件不见了），不是网络、不是抖音、不是登录。"""
    import errno
    import socket
    import ssl
    if isinstance(exc, _NETWORK_OS_ERRORS + (ssl.SSLError, socket.gaierror, socket.herror)):
        return False
    if isinstance(exc, (PermissionError, FileNotFoundError, IsADirectoryError, NotADirectoryError, FileExistsError)):
        return True
    return isinstance(exc, OSError) and exc.errno in (errno.EROFS, errno.EACCES, errno.EPERM, errno.ENOSPC)


_SECRET_RE = re.compile(r'(sessionid\w*|sid_guard|sid_tt|uid_tt\w*|passport_\w+|ttwid|odin_tt|msToken|cookie)(["\']?\s*[=:]\s*)[^;\s&,"\']+', re.I)


def log_worker_error(exc, action: str = '') -> str:
    """错误类型和堆栈写进数据目录下 logs/douyin-worker.log，界面上不露。登录信息打码。"""
    import datetime
    import traceback
    path = os.path.join(worker_data_dir(), 'logs', 'douyin-worker.log')
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path) and os.path.getsize(path) > 512 * 1024:
            os.replace(path, path + '.old')
        detail = ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))[-4000:]
        line = f'[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] action={action or "-"} cwd={os.getcwd()} {type(exc).__name__}\n{detail}\n'
        with open(path, 'a', encoding='utf-8') as fh:
            fh.write(_SECRET_RE.sub(lambda m: m.group(1) + m.group(2) + '***', line))
    except Exception:
        return ''
    return path


def unexpected_error_result(exc, action: str = '') -> dict:
    log_worker_error(exc, action)
    local = is_local_error(exc)
    return {'error': LOCAL_FAIL_MSG if local else GENERIC_FAIL_MSG,
            'error_type': type(exc).__name__, 'error_code': 'app_error' if local else 'temporary'}


def main() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, 'reconfigure'):
            try:
                stream.reconfigure(encoding='utf-8')
            except Exception:
                pass
    enter_data_dir()
    cfg = json.loads(sys.stdin.read())
    output = sys.stdout

    def emit(data):
        print(json.dumps(data, ensure_ascii=False), file=output, flush=True)

    try:
        try:
            with contextlib.redirect_stdout(sys.stderr):
                result = asyncio.run(fetch(cfg, emit if cfg.get('stream') else None))
        except BrokenPipeError:
            raise
        except ValueError as exc:
            result = {'error': str(exc), 'error_type': type(exc).__name__, 'error_code': getattr(exc, 'code', '')}
        except Exception as exc:
            result = unexpected_error_result(exc, cfg.get('action') or ('sync' if 'accounts' in cfg else ''))
        if cfg.get('stream') and not result.get('error'):
            result = {'done': True, 'exhausted': result.get('exhausted', False)}
        emit(result)
    except BrokenPipeError:
        with open(os.devnull, 'w') as sink:
            os.dup2(sink.fileno(), output.fileno())


if __name__ == '__main__':
    main()
