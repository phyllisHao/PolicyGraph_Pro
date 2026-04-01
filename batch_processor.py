import os
import logging
import time
from dotenv import load_dotenv  # 需要安装: pip install python-dotenv
from core.llm_processor import LLMProcessor
from database.neo4j_handler import Neo4jHandler
from processor.aligner import EntityAligner

# 1. 加载环境变量
# 默认读取当前目录下名为 .env 的文件
load_dotenv()

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("BatchProcessor")


class BatchProcessor:
    def __init__(self):
        """
        初始化处理器。
        所有敏感配置和路径信息均通过 os.getenv 从 .env 文件中动态读取。
        """
        # --- 读取 API 配置 ---
        self.api_key = os.getenv("DEEPSEEK_API_KEY")
        self.api_url = os.getenv("DEEPSEEK_API_URL", "https://api.deepseek.com/chat/completions")

        # --- 读取 Neo4j 配置 ---
        self.neo4j_uri = os.getenv("NEO4J_URI")
        self.neo4j_user = os.getenv("NEO4J_USER")
        self.neo4j_pwd = os.getenv("NEO4J_PASSWORD")

        # --- 读取目录配置 ---
        self.raw_dir = os.getenv("RAW_DATA_DIR", "data/raw")
        self.log_file = os.getenv("PROCESSED_LOG", "processed_files.log")

        # 核心参数安全性校验
        if not self.api_key:
            logger.error("❌ 启动失败: 未能从环境变量中获取 DEEPSEEK_API_KEY，请检查 .env 文件。")
            raise EnvironmentError("Missing DEEPSEEK_API_KEY")

        if not self.neo4j_uri:
            logger.error("❌ 启动失败: 未能从环境变量中获取 NEO4J_URI。")
            raise EnvironmentError("Missing NEO4J_URI")

        # 确保原始数据存放目录存在
        if not os.path.exists(self.raw_dir):
            try:
                os.makedirs(self.raw_dir)
                logger.info(f"已自动创建数据存储目录: {self.raw_dir}")
            except Exception as e:
                logger.error(f"无法创建目录 {self.raw_dir}: {e}")

        # --- 核心组件初始化 ---
        self.processor = LLMProcessor(self.api_key, self.api_url)
        self.aligner = EntityAligner(threshold=85)

        try:
            # 初始化数据库连接
            self.db_handler = Neo4jHandler(self.neo4j_uri, self.neo4j_user, self.neo4j_pwd)
            logger.info("✅ 数据库连接已通过环境变量成功初始化")
        except Exception as e:
            logger.error(f"❌ 数据库初始化异常，请检查网络或 .env 中的账号密码: {e}")
            self.db_handler = None

    def get_processed_files(self):
        """
        获取已处理过的文件列表，实现断点续传。
        """
        if not os.path.exists(self.log_file):
            return set()
        with open(self.log_file, "r", encoding="utf-8") as f:
            return set(line.strip() for line in f if line.strip())

    def mark_as_processed(self, file_name):
        """
        记录当前文件已处理完毕。
        """
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(file_name + "\n")

    def get_all_existing_entities(self):
        """
        从数据库查询当前所有实体名称，用于做相似度对齐分析。
        """
        if not self.db_handler:
            return []
        try:
            # 执行 Cypher 查询获取现有节点名
            # 注意：这里假设你的 Neo4jHandler 暴露了 graph 对象或类似的查询接口
            query = "MATCH (n:Entity) RETURN n.name as name"
            result = self.db_handler.graph.run(query)
            return [record['name'] for record in result]
        except Exception as e:
            logger.debug(f"尝试获取现有实体时发生提示（可能数据库为空或连接受限）: {e}")
            return []

    def process_all(self):
        """
        批量处理流程主函数。
        """
        if not self.db_handler:
            logger.error("数据库未连接，无法开始任务。")
            return

        # 检查待处理文件
        processed_files = self.get_processed_files()
        try:
            if not os.path.exists(self.raw_dir):
                logger.warning(f"目录 {self.raw_dir} 不存在，请放入待处理的 .txt 文件。")
                return

            all_files = [f for f in os.listdir(self.raw_dir) if f.endswith(".txt")]
        except Exception as e:
            logger.error(f"无法读取目录 {self.raw_dir}: {e}")
            return

        pending_files = [f for f in all_files if f not in processed_files]

        if not pending_files:
            logger.info("✨ 没有发现新的待处理文件。")
            return

        logger.info(f"🚀 开始执行批量处理，剩余任务数: {len(pending_files)}")

        for index, file_name in enumerate(pending_files):
            file_path = os.path.join(self.raw_dir, file_name)
            logger.info(f"[{index + 1}/{len(pending_files)}] 正在解析: {file_name}")

            try:
                # 1. 加载文本内容
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read().strip()

                if not content:
                    logger.warning(f"跳过空文件: {file_name}")
                    continue

                # 2. 调用 LLM 抽取三元组 (截取前 2500 字防止上下文过长)
                raw_triplets = self.processor.extract_triplets(content[:2500])

                if raw_triplets:
                    # 3. 实时实体对齐
                    existing_entities = self.get_all_existing_entities()
                    aligned_triplets = self.aligner.align_triplets(raw_triplets, existing_entities)

                    # 4. 执行 Neo4j 入库
                    self.db_handler.save_triplets(aligned_triplets)

                    # 5. 记录进度
                    self.mark_as_processed(file_name)
                    logger.info(f"✔ 成功入库: {file_name}")

                # 限制请求频率，保护 API
                time.sleep(1.0)

            except Exception as e:
                logger.error(f"❌ 解析文件 {file_name} 时发生错误: {e}")
                continue

        logger.info("🏁 任务流水线执行结束。")


if __name__ == "__main__":
    try:
        # 实例化并运行
        batch_runner = BatchProcessor()
        batch_runner.process_all()
    except KeyboardInterrupt:
        logger.info("用户主动停止了处理程序。")
    except Exception as e:
        logger.critical(f"程序因未捕获的严重异常退出: {e}")