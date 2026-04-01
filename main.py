import logging
from core.llm_processor import LLMProcessor
from database.neo4j_handler import Neo4jHandler

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("MainApp")


def main():
    # === DeepSeek 配置区 ===
    # 请在 https://platform.deepseek.com/ 创建 API KEY
    # --- 读取 API 配置 ---
    self.api_key = os.getenv("DEEPSEEK_API_KEY")
    self.api_url = os.getenv("DEEPSEEK_API_URL", "https://api.deepseek.com/chat/completions")

    # --- 读取 Neo4j 配置 ---
    self.neo4j_uri = os.getenv("NEO4J_URI")
    self.neo4j_user = os.getenv("NEO4J_USER")
    self.neo4j_pwd = os.getenv("NEO4J_PASSWORD")

    try:
        # 初始化
        processor = LLMProcessor(API_KEY, API_URL)
        db_handler = Neo4jHandler(NEO4J_URI, NEO4J_USER, NEO4J_PWD)

        # 测试文本
        sample_text = """
        工信部发布了《工业互联网高质量发展计划》。
        该计划明确由中国工业互联网研究院负责标准制定。
        """

        logger.info("开始处理测试流程...")

        # 提取
        triplets = processor.extract_triplets(sample_text)

        if triplets:
            logger.info(f"成功提取 {len(triplets)} 个三元组")
            # 存储
            db_handler.save_triplets(triplets)
            logger.info("DeepSeek 提取与 Neo4j 存储流程完成！")
        else:
            logger.warning("未提取到内容")

    except Exception as e:
        logger.error(f"程序运行中断: {e}")


if __name__ == "__main__":
    main()