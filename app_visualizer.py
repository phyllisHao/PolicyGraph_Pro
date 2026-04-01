import streamlit as st
import os
from dotenv import load_dotenv
from neo4j import GraphDatabase
import pandas as pd
import json
import requests
import streamlit.components.v1 as components

# --- 1. 环境配置加载 ---
# 自动寻找项目根目录下的 .env 文件并加载
load_dotenv()

# 从环境变量中读取配置，如果读取不到则留空
NEO4J_URI = os.getenv("NEO4J_URI")
NEO4J_USER = os.getenv("NEO4J_USER")
NEO4J_PWD = os.getenv("NEO4J_PASSWORD")

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
DEEPSEEK_API_URL = os.getenv("DEEPSEEK_API_URL", "https://api.deepseek.com/chat/completions")

class GraphApp:
    def __init__(self):
        # 检查基础配置是否存在
        if not all([NEO4J_URI, NEO4J_USER, NEO4J_PWD]):
            self.driver = None
            st.error("❌ 环境变量加载失败：请检查 .env 文件是否包含 NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD")
            return

        try:
            self.driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PWD))
            self.driver.verify_connectivity()
        except Exception as e:
            self.driver = None
            st.error(f"数据库连接失败: {e}")

    def get_stats(self):
        if not self.driver: return 0, 0, []
        try:
            with self.driver.session() as session:
                nodes = session.run("MATCH (n) RETURN count(n) AS c").single()["c"]
                rels = session.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
                labels = session.run("MATCH (n) RETURN labels(n)[0] as label, count(*) as count")
                label_stats = [dict(record) for record in labels]
                return nodes, rels, label_stats
        except:
            return 0, 0, []

    def get_all_node_names(self):
        """获取部分节点名用于搜索建议"""
        if not self.driver: return []
        try:
            with self.driver.session() as session:
                result = session.run("MATCH (n) RETURN n.name as name LIMIT 100")
                return [r['name'] for r in result]
        except:
            return []

    def search_relations(self, keyword):
        query = """
        MATCH (n)
        WHERE n.name CONTAINS $keyword
        MATCH (n)-[r]-(m)
        RETURN n.name AS source, type(r) AS rel, m.name AS target, 
               labels(n)[0] AS s_label, labels(m)[0] AS o_label,
               r.type AS detail
        LIMIT 300
        """
        if not self.driver: return pd.DataFrame()
        with self.driver.session() as session:
            result = session.run(query, keyword=keyword)
            return pd.DataFrame([dict(record) for record in result])

    def get_path_exploration(self, start_node, end_node):
        """
        路径发现增强：最短路径算法
        """
        query = """
        MATCH (n {name: $start}), (m {name: $end})
        MATCH p = shortestPath((n)-[*..6]-(m))
        RETURN p
        """
        if not self.driver: return None
        with self.driver.session() as session:
            record = session.run(query, start=start_node, end=end_node).single()
            if not record: return None

            path = record['p']
            steps = []

            nodes_list = list(path.nodes)
            rels_list = list(path.relationships)

            for i in range(len(nodes_list)):
                steps.append(nodes_list[i]['name'])
                if i < len(rels_list):
                    rel_type = rels_list[i].type
                    steps.append(f" --({rel_type})--> ")

            path_viz_data = []
            for i in range(len(rels_list)):
                path_viz_data.append({
                    "source": nodes_list[i]['name'],
                    "rel": rels_list[i].type,
                    "target": nodes_list[i + 1]['name'],
                    "s_label": list(nodes_list[i].labels)[0] if nodes_list[i].labels else "Entity",
                    "o_label": list(nodes_list[i + 1].labels)[0] if nodes_list[i + 1].labels else "Entity"
                })

            return steps, pd.DataFrame(path_viz_data)


def ask_graph_rag(question, app):
    """
    GraphRAG 增强：支持多级关联检索
    """
    if not DEEPSEEK_API_KEY:
        return "错误：未在环境变量中配置 DEEPSEEK_API_KEY。"

    search_query = """
    MATCH (n)-[r]->(m)
    WHERE n.name CONTAINS $q OR m.name CONTAINS $q
    WITH n, r, m
    OPTIONAL MATCH (m)-[r2]->(m2)
    RETURN n.name + ' --' + type(r) + '--> ' + m.name + 
           CASE WHEN m2 IS NOT NULL THEN ' (延伸: --' + type(r2) + '--> ' + m2.name + ')' ELSE '' END as info
    LIMIT 20
    """
    context = ""
    if app.driver:
        with app.driver.session() as session:
            res = session.run(search_query, q=question[:4])
            context = "\n".join([r['info'] for r in res])

    prompt = f"""你是一个资深的政策情报分析专家。请利用以下从 Neo4j 知识图谱中检索到的结构化关联数据，严谨地回答用户问题。

    【检索到的图谱背景】：
    {context}

    【用户问题】：
    {question}

    【回答要求】：
    1. 优先使用图谱中的实体和关系。
    2. 如果存在路径关联，请清晰描述逻辑链条。
    3. 若数据不足，请指明缺失的部分。
    """

    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {DEEPSEEK_API_KEY}"}
    payload = {
        "model": "deepseek-chat",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1
    }
    try:
        response = requests.post(DEEPSEEK_API_URL, json=payload, headers=headers, timeout=30)
        return response.json()['choices'][0]['message']['content']
    except Exception as e:
        return f"智能问答暂时不可用：{str(e)}"


def render_network_pro(df, height=600, is_path=False):
    """
    D3.js 高级渲染
    """
    nodes = {}
    links = []
    color_map = {
        "Policy": "#E63946",
        "Organization": "#1D3557",
        "Field": "#457B9D",
        "Task": "#A8DADC",
        "Entity": "#6C757D"
    }
    degree = {}
    for _, row in df.iterrows():
        degree[row['source']] = degree.get(row['source'], 0) + 1
        degree[row['target']] = degree.get(row['target'], 0) + 1

    for _, row in df.iterrows():
        s, t = str(row['source']), str(row['target'])
        if s not in nodes:
            nodes[s] = {
                "id": s,
                "color": color_map.get(row['s_label'], "#6C757D"),
                "size": min(12 + degree.get(s, 1) * 3, 40),
                "label": row['s_label']
            }
        if t not in nodes:
            nodes[t] = {
                "id": t,
                "color": color_map.get(row['o_label'], "#6C757D"),
                "size": min(12 + degree.get(t, 1) * 3, 40),
                "label": row['o_label']
            }
        links.append({"source": s, "target": t, "label": row['rel']})

    graph_data = {"nodes": list(nodes.values()), "links": links}

    html_content = f"""
    <div id="viz" style="height: {height}px; width: 100%; background: #ffffff; border-radius: 12px; border: 1px solid #e0e0e0; position: relative; overflow: hidden;">
        <div style="position: absolute; top: 12px; left: 12px; z-index: 10; font-family: sans-serif;">
            <div style="font-size: 12px; font-weight: bold; color: #333;">图谱交互模式</div>
            <div style="font-size: 10px; color: #888;">滚轮缩放 | 拖拽节点 | 悬停查看</div>
        </div>
    </div>
    <script src="https://cdn.jsdelivr.net/npm/d3@7"></script>
    <script>
        (function() {{
            const data = {json.dumps(graph_data)};
            const container = document.getElementById('viz');
            const width = container.clientWidth, height = {height};
            const svg = d3.select("#viz").append("svg").attr("width", "100%").attr("height", height);

            const defs = svg.append("defs");
            const filter = defs.append("filter").attr("id", "drop-shadow").attr("height", "130%");
            filter.append("feGaussianBlur").attr("in", "SourceAlpha").attr("stdDeviation", 3);
            filter.append("feOffset").attr("dx", 2).attr("dy", 2).attr("result", "offsetblur");
            filter.append("feComponentTransfer").append("feFuncA").attr("type", "linear").attr("slope", 0.2);
            const feMerge = filter.append("feMerge");
            feMerge.append("feMergeNode");
            feMerge.append("feMergeNode").attr("in", "SourceGraphic");

            const g = svg.append("g");
            svg.call(d3.zoom().scaleExtent([0.2, 5]).on("zoom", (e) => g.attr("transform", e.transform)));

            const sim = d3.forceSimulation(data.nodes)
                .force("link", d3.forceLink(data.links).id(d => d.id).distance(150))
                .force("charge", d3.forceManyBody().strength(-400))
                .force("center", d3.forceCenter(width / 2, height / 2))
                .force("collision", d3.forceCollide().radius(50));

            const link = g.append("g").selectAll("line").data(data.links).join("line")
                .attr("stroke", "{'#457B9D' if is_path else '#cbd5e0'}")
                .attr("stroke-opacity", 0.6)
                .attr("stroke-width", {2 if is_path else 1.5});

            const node = g.append("g").selectAll("g").data(data.nodes).join("g")
                .style("cursor", "pointer")
                .call(d3.drag()
                    .on("start", (e,d)=>{{if(!e.active)sim.alphaTarget(0.3).restart();d.fx=d.x;d.fy=d.y;}})
                    .on("drag",(e,d)=>{{d.fx=e.x;d.fy=e.y;}})
                    .on("end",(e,d)=>{{if(!e.active)sim.alphaTarget(0);d.fx=null;d.fy=null;}}));

            node.append("circle")
                .attr("r", d => d.size)
                .attr("fill", d => d.color)
                .style("filter", "url(#drop-shadow)");

            node.append("text")
                .attr("dx", d => d.size + 8)
                .attr("dy", 4)
                .text(d => d.id)
                .style("font-size", "12px")
                .style("fill", "#2d3748");

            sim.on("tick", () => {{
                link.attr("x1", d => d.source.x).attr("y1", d => d.source.y)
                    .attr("x2", d => d.target.x).attr("y2", d => d.target.y);
                node.attr("transform", d => `translate(${{d.x}},${{d.y}})`);
            }});
        }})();
    </script>
    """
    components.html(html_content, height=height + 20)


# --- UI 界面 ---
st.set_page_config(page_title="政策审计情报系统 Pro+", layout="wide")
app = GraphApp()

with st.sidebar:
    st.markdown("### 🛡️ 政策审计数字化看板")
    n, r, l_stats = app.get_stats()

    col_stat1, col_stat2 = st.columns(2)
    with col_stat1:
        st.metric("核心实体", n)
    with col_stat2:
        st.metric("合规路径", r)

    if l_stats:
        stats_df = pd.DataFrame(l_stats)
        st.write("📊 审计对象分布")
        st.bar_chart(stats_df.set_index('label'), color="#1D3557")

    st.divider()
    st.caption("🚀 **核心价值**")
    st.info("通过图谱技术识别政策间的隐藏关联，为审计溯源提供数字化支撑。")

tab1, tab2, tab3 = st.tabs(["🔍 关联探查", "🤖 审计大脑 (GraphRAG)", "🌉 逻辑链条挖掘"])

with tab1:
    c_l, c_r = st.columns([1, 4])
    with c_l:
        kw = st.text_input("审计搜索", placeholder="搜索机构、政策、关键词...")
        if kw:
            df = app.search_relations(kw)
            if not df.empty:
                st.success(f"找到 {len(df)} 组关联记录")
                csv = df.to_csv(index=False).encode('utf-8')
                st.download_button("📥 导出审计证据", csv, "audit_evidence.csv", "text/csv")
            else:
                st.warning("暂无关联记录")

    with c_r:
        if kw and not df.empty:
            render_network_pro(df)
            with st.expander("📝 关联详情列表"):
                st.table(df[['source', 'rel', 'target', 'detail']])

with tab2:
    st.markdown("### 🤖 政策审计 AI 助手")
    st.markdown("_基于 GraphRAG 技术，结合图谱拓扑进行深度推理回答。_")

    q = st.text_input("审计咨询提问", placeholder="例如：工业互联网安全标准的监管主体是谁？")
    if q:
        with st.status("正在进行审计溯源与知识对齐...", expanded=True) as status:
            st.write("1. 识别实体锚点...")
            st.write("2. 扫描多级拓扑关联...")
            st.write("3. 生成合规性分析报告...")
            ans = ask_graph_rag(q, app)
            status.update(label="分析完毕", state="complete", expanded=False)

        st.markdown(f"""
        <div style="background-color: #f8fafc; padding: 25px; border-radius: 12px; border: 1px solid #e2e8f0; line-height: 1.6; color: #1e293b;">
            <div style="font-weight: bold; margin-bottom: 10px; color: #1D3557; border-bottom: 1px solid #cbd5e0; padding-bottom: 5px;">📜 智能分析报告</div>
            {ans}
        </div>
        """, unsafe_allow_html=True)

with tab3:
    st.markdown("### 🌉 政策间隐藏逻辑挖掘")
    st.caption("利用图算法发现两个政策点之间的最优穿透路径。")

    sample_nodes = app.get_all_node_names()

    col_path1, col_path2 = st.columns(2)
    with col_path1:
        start_n = st.selectbox("起始审计点", options=sample_nodes if sample_nodes else [""])
    with col_path2:
        end_n = st.selectbox("目标审计点", options=reversed(sample_nodes) if sample_nodes else [""])

    if st.button("🚀 开启关联追踪", use_container_width=True):
        if start_n and end_n:
            result = app.get_path_exploration(start_n, end_n)
            if result:
                steps, path_df = result
                st.write("---")
                path_str = " → ".join([f"**{s.strip()}**" for s in "".join(steps).split("-->")])
                st.markdown(f"🚩 **挖掘路径：** {path_str}")
                render_network_pro(path_df, height=400, is_path=True)
            else:
                st.error("❌ 两个审计点之间暂无直接或间接逻辑链条。")