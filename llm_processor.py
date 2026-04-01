import logging
import json
import requests
from tenacity import retry, stop_after_attempt, wait_exponential

# 设置日志
logger = logging.getLogger("PolicyProcessor")


class LLMProcessor:
    def __init__(self, api_key, api_url="https://api.deepseek.com/chat/completions"):
        """
        初始化 DeepSeek 处理器
        api_url: 默认为 DeepSeek 官方 Chat Completion 接口
        """
        self.api_key = api_key
        self.api_url = api_url
        logger.info(f"LLMProcessor 已切换至 DeepSeek 模式，端点: {self.api_url}")

    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=1, min=2, max=16),
        reraise=True
    )
    def extract_triplets(self, text_content):
        """
        利用 DeepSeek 模型从政策文本中提取三元组
        """
        # 定义系统提示词，明确要求 JSON 格式
        system_prompt = """
        你是一个专业的政务数据分析师。请从提供的政策文本中提取实体和关系。
        必须以 JSON 数组格式返回，严禁任何解释性文字或 Markdown 标签。

        期望的格式示例：
        [
          {"subject": "工信部", "relation": "发布", "object": "工业互联网计划"},
          {"subject": "研究院", "relation": "负责", "object": "标准制定"}
        ]
        """

        # DeepSeek/OpenAI 兼容的请求头
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }

        # 构建 Payload (DeepSeek 官方推荐参数)
        payload = {
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"请处理以下文本：\n\n{text_content[:2000]}"}
            ],
            "response_format": {"type": "json_object"},  # 强制 DeepSeek 返回 JSON 结构
            "stream": False,
            "temperature": 0.1
        }

        try:
            logger.info("发送 DeepSeek API 请求中...")
            response = requests.post(self.api_url, json=payload, headers=headers, timeout=60)

            if response.status_code != 200:
                logger.error(f"DeepSeek 请求失败: {response.status_code} - {response.text}")

            response.raise_for_status()
            result = response.json()

            # 提取模型生成的文本内容
            raw_content = result['choices'][0]['message']['content']

            # 解析并返回结果
            return self._parse_json(raw_content)

        except Exception as e:
            logger.error(f"提取过程异常: {str(e)}")
            raise e

    def _parse_json(self, content):
        """
        清洗并解析模型返回的 JSON 字符串，增强鲁棒性
        """
        clean_text = content.strip()

        # 处理可能被 Markdown 代码块包裹的情况
        if "```" in clean_text:
            if "```json" in clean_text:
                clean_text = clean_text.split("```json")[1].split("```")[0]
            else:
                clean_text = clean_text.split("```")[1].split("```")[0]

        clean_text = clean_text.strip()

        try:
            data = json.loads(clean_text)
            # 容错：处理模型返回 {"data": [...]} 的情况
            if isinstance(data, dict):
                for key in ["triplets", "data", "results", "items"]:
                    if key in data and isinstance(data[key], list):
                        return data[key]
                return [data]  # 单个对象包裹成列表
            return data
        except json.JSONDecodeError:
            # 兜底方案：正则匹配最外层数组
            import re
            match = re.search(r'\[.*\]', clean_text, re.DOTALL)
            if match:
                return json.loads(match.group())
            raise