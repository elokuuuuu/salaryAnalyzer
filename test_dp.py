"""DrissionPage + BOSS直聘API测试"""
from DrissionPage import ChromiumPage, ChromiumOptions
import requests, time, json
from urllib.parse import quote

# 1. 启动DrissionPage，注入指纹
co = ChromiumOptions()
co.set_browser_path(r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
co.set_argument('--no-sandbox')
co.set_argument('--window-size', '1920,1080')
page = ChromiumPage(co)
page.run_cdp('Page.addScriptToEvaluateOnNewDocument', source='''
    Object.defineProperty(navigator, 'deviceMemory', {value: 8});
    Object.defineProperty(navigator, 'hardwareConcurrency', {value: 8});
''')

# 2. 打开搜索页
keyword = 'Java开发'
city_code = '101010100'  # 北京
start_url = f'https://www.zhipin.com/web/geek/jobs?city={city_code}&query={keyword}'
page.get(start_url)
time.sleep(3)
print(f'当前URL: {page.url[:120]}')

if 'passport' in page.url or 'web/user' in page.url:
    print('请在浏览器窗口中完成登录（手机号+验证码）')
    input('登录完成后按 Enter 继续...')
    page.get(start_url)
    time.sleep(3)
    print(f'登录后URL: {page.url[:120]}')

# 3. 提取Cookie
cookies_list = page.cookies()
cookies_dict = {}
for c in cookies_list:
    cookies_dict[c.get('name', '')] = c.get('value', '')

print(f'\n提取到 {len(cookies_dict)} 个Cookie')
for k in cookies_dict:
    if 'zp' in k.lower() or 'token' in k.lower() or 'stoken' in k.lower():
        print(f'  {k}={cookies_dict[k][:60]}...')

print(f'\n提取到 {len(cookies_dict)} 个Cookie')
for k in cookies_dict:
    if 'zp' in k.lower() or 'token' in k.lower() or 'stoken' in k.lower():
        print(f'  {k}={cookies_dict[k][:60]}...')

# 4. 用raw socket发请求，绕过Python http.client的latin-1限制
import socket, ssl

cookie_str = '; '.join(f'{k}={v}' for k, v in cookies_dict.items())
body = f'page=1&pageSize=30&city={city_code}&query={keyword}&scene=1'
host = 'www.zhipin.com'

# 构建原始HTTP请求
raw = f'''POST /wapi/zpgeek/search/joblist.json HTTP/1.1\r
Host: {host}\r
User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36\r
Content-Type: application/x-www-form-urlencoded\r
Referer: {start_url}\r
Cookie: {cookie_str}\r
Content-Length: {len(body.encode())}\r
Connection: close\r
\r
{body}'''

print(f'\n发送raw HTTP请求...')
sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
ctx = ssl.create_default_context()
ssock = ctx.wrap_socket(sock, server_hostname=host)
ssock.connect((host, 443))
ssock.sendall(raw.encode())

# 读取响应
response = b''
while True:
    chunk = ssock.recv(4096)
    if not chunk:
        break
    response += chunk
ssock.close()

# 解析响应
header_end = response.find(b'\r\n\r\n')
resp_body = response[header_end+4:].decode()
status_line = response[:response.find(b'\r\n')].decode()
print(f'Status: {status_line}')

result = json.loads(resp_body)
print(f'code={result.get("code")}, message={result.get("message", "")}')

if result.get('code') == 0:
    jobs = result['zpData']['jobList']
    print(f'\n获取到 {len(jobs)} 个岗位:')
    for j in jobs[:10]:
        print(f'  {j["jobName"]} | {j["salaryDesc"]} | {j["brandName"]}')
    print(f'\n=== BOSS直聘DrissionPage方案验证成功！===')
else:
    print(f'\nAPI返回错误 code={result.get("code")}')

page.quit()
