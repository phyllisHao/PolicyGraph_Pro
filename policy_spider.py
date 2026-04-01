import os
import re
import time
import random
import logging
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.common.exceptions import TimeoutException, WebDriverException

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger("PolicyExpansion")


class PolicyExpansionSpider:
    def __init__(self, save_dir="data/raw"):
        """
        初始化扩充爬虫，引入多关键词和深翻页策略
        """
        self.save_dir = save_dir
        if not os.path.exists(self.save_dir):
            os.makedirs(self.save_dir)

        self.visited_ids = self._get_existing_ids()
        logger.info(f"检测到本地已存在 {len(self.visited_ids)} 篇政策，将自动跳过重复项。")
        self.driver = self._init_driver()

    def _init_driver(self):
        """初始化驱动程序，强化指纹伪装"""
        chrome_options = Options()
        user_agents = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
        ]
        chrome_options.add_argument(f'user-agent={random.choice(user_agents)}')
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")

        # 隐藏头部
        # chrome_options.add_argument("--headless") # 如果需要观察过程请注释掉此行

        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=chrome_options)

        driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
            "source": """
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            """
        })
        return driver

    def _get_existing_ids(self):
        """获取本地已存在的政策 ID"""
        ids = set()
        if not os.path.exists(self.save_dir): return ids
        for f in os.listdir(self.save_dir):
            match = re.search(r'_(\d+)\.txt$', f)
            if match:
                ids.add(match.group(1))
        return ids

    def navigate_to_page(self, page_num, keyword):
        """
        导航至指定页面的搜索结果
        """
        max_retries = 3
        # 使用更加通用的搜索接口
        search_api_url = f"https://sousuo.www.gov.cn/zcwjk/policyDocumentLibrary?t=zhengcelibrary&q={keyword}&p={page_num}"

        for attempt in range(max_retries):
            try:
                # 每翻 5 页模拟一次首页访问刷新 Session
                if page_num % 5 == 0 and attempt == 0:
                    self.driver.get("https://www.gov.cn/zhengce/zhengceku/index.htm")
                    time.sleep(2)

                logger.info(f"【关键词: {keyword}】加载第 {page_num} 页 (尝试 {attempt + 1}/{max_retries})")
                self.driver.get(search_api_url)

                wait = WebDriverWait(self.driver, 20)
                wait.until(lambda d: d.execute_script("return document.readyState") == "complete")

                # 随机等待数据加载完成
                time.sleep(random.uniform(5, 8))

                if "content_" in self.driver.page_source:
                    return True

                # 滚动补偿
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight/2);")
                time.sleep(2)

                if "content_" in self.driver.page_source:
                    return True

            except Exception as e:
                logger.warning(f"页面加载超时，重试中... {e}")
                time.sleep(3)
        return False

    def get_links_from_current_page(self):
        """提取链接并过滤已存在的 ID"""
        try:
            soup = BeautifulSoup(self.driver.page_source, 'html.parser')
            links = []
            all_a = soup.find_all('a', href=True)
            for a in all_a:
                url = a['href'].split('?')[0]
                if "content_" in url:
                    # 规范化 URL
                    if url.startswith('./'):
                        url = "https://www.gov.cn/zhengce/" + url[2:]
                    elif url.startswith('/'):
                        url = "https://www.gov.cn" + url
                    elif not url.startswith('http'):
                        url = "https://www.gov.cn/zhengce/content/" + url

                    if "sousuo.www.gov.cn" in url: continue

                    id_match = re.search(r'content_(\d+)', url)
                    if id_match:
                        content_id = id_match.group(1)
                        if content_id not in self.visited_ids:
                            links.append(url)
            return list(set(links))
        except Exception as e:
            logger.error(f"提取链接失败: {e}")
            return []

    def parse_policy_detail(self, url):
        """解析详情页内容"""
        try:
            self.driver.get(url)
            time.sleep(random.uniform(3, 5))
            soup = BeautifulSoup(self.driver.page_source, 'html.parser')

            # 标题提取 (适配多种模板)
            title = ""
            selectors = [('h1', {}), ('div', {'class': 'pages_title'}), ('td', {'class': 'Title'})]
            for tag, attr in selectors:
                node = soup.find(tag, attr)
                if node:
                    title = node.get_text(strip=True)
                    break

            if not title: title = soup.title.string if soup.title else "未命名政策"
            title = re.sub(r'(_中国政府网|_最新政策| - .*)$', '', title).strip()

            # 内容提取
            content = ""
            content_selectors = [('div', {'id': 'UCAP-CONTENT'}), ('div', {'id': 'content'}),
                                 ('div', {'class': 'pages_content'})]
            for tag, attr in content_selectors:
                node = soup.find(tag, attr)
                if node:
                    for s in node(["script", "style"]): s.decompose()
                    content = node.get_text(separator='\n', strip=True)
                    break

            return {"title": title, "content": content, "url": url}
        except Exception as e:
            logger.error(f"解析详情页出错 {url}: {e}")
            return None

    def save_to_file(self, data):
        """存储政策文本"""
        if not data or len(data.get('content', '')) < 150: return False

        id_match = re.search(r'content_(\d+)', data['url'])
        cid = id_match.group(1) if id_match else str(hash(data['url']))[-8:]

        # 清洗文件名
        safe_title = re.sub(r'[\\/:*?"<>|]', '_', data['title'])[:50]
        file_path = os.path.join(self.save_dir, f"{safe_title}_{cid}.txt")

        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(f"SOURCE_URL: {data['url']}\nTITLE: {data['title']}\n" + "=" * 30 + "\n\n" + data['content'])
            self.visited_ids.add(cid)
            return True
        except Exception as e:
            logger.error(f"文件保存异常: {e}")
            return False

    def close(self):
        if self.driver: self.driver.quit()


if __name__ == "__main__":
    # 扩展关键词池，增加覆盖面
    keywords = ["科技创新", "人工智能", "算力基础设施", "专精特新", "成果转化", "关键核心技术", "科技金融"]

    spider = PolicyExpansionSpider()
    total_new = 0

    try:
        for kw in keywords:
            logger.info(f"开始抓取关键词: {kw}")
            # 每个关键词尝试抓取 30 页
            for p in range(30):
                if spider.navigate_to_page(p, kw):
                    links = spider.get_links_from_current_page()
                    if not links:
                        logger.info(f"关键词 {kw} 在第 {p} 页已无更多新内容，跳过该词。")
                        break

                    logger.info(f"发现 {len(links)} 条未采集链接")
                    for link in links:
                        detail = spider.parse_policy_detail(link)
                        if spider.save_to_file(detail):
                            total_new += 1
                            logger.info(f"【新增 {total_new}】{detail['title'][:20]}...")
                        # 细粒度间隔，防止触发频率限制
                        time.sleep(random.uniform(2, 4))
                else:
                    logger.warning(f"无法获取关键词 {kw} 的第 {p} 页数据。")

    except KeyboardInterrupt:
        logger.info("用户手动中止。")
    finally:
        spider.close()
        logger.info(f"本次任务总计新增政策: {total_new} 篇。")
