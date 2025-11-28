import os
import fitz  # 用于读取PDF内容
from openai import OpenAI
from langchain_neo4j import Neo4jGraph
from dotenv import load_dotenv

# 加载环境变量（确保包含Neo4j配置）
load_dotenv(dotenv_path=r'E:\Graph_Chat_KAG-main\Graph_Chat_KAG-main\example.env')

# 初始化豆包客户端
client = OpenAI(
    base_url="https://ark.cn-beijing.volces.com/api/v3",
    api_key="cf395264-4eb1-4bc0-9887-549339db5c8a"
)

# 初始化Neo4j连接
def get_neo4j_graph():
    return Neo4jGraph(
        url=os.getenv("NEO4J_URI"),
        username=os.getenv("NEO4J_USERNAME"),
        password=os.getenv("NEO4J_PASSWORD")
    )

# 读取PDF内容（仅处理目标文件）
def extract_text_from_pdf(pdf_path):
    """从培养方案PDF中提取文本"""
    text = ""
    with fitz.open(pdf_path) as doc:
        for page in doc[:50]:  # 处理前50页核心内容
            text += page.get_text() + "\n"
    return text

# 调用豆包模型提取实体和关系
def extract_entities_relations(text):
    """提取培养方案中的专业、课程、学分等实体及关系"""
    prompt = f"""
    从以下桂林电子科技大学人工智能学院培养方案中提取实体和关系，严格按格式输出：
    ## 必须提取的实体类型
    - 专业：机器人工程、数据科学与大数据技术、人工智能
    - 课程：如“思想道德与法治”“人工智能基础”
    - 课程类别：通识必修课、专业核心课、实践教学课程等
    - 学分：如“145学分”“6学分”（带单位）
    - 实践环节：生产实习、毕业设计等
    
    ## 关系类型（必须使用）
    - INCLUDE：专业包含课程
    - BELONGS_TO：课程属于某类别
    - REQUIRES_CREDITS：要求学分
    - TOTAL_CREDITS：毕业总学分
    
    ## 输出格式
    仅输出三元组，每行一个：实体1,关系类型,实体2
    
    ## 培养方案文本
    {text[:4000]}
    """
    
    response = client.chat.completions.create(
        model="ep-20250709002620-6lmcw",
        messages=[{"role": "user", "content": prompt}]
    )
    content = response.choices[0].message.content.strip()
    
    # 解析三元组
    triples = []
    for line in content.split("\n"):
        line = line.strip()
        if line and "," in line:
            parts = line.split(",", 2)
            if len(parts) == 3:
                triples.append((parts[0].strip(), parts[1].strip(), parts[2].strip()))
    return triples

# 保存到Neo4j（修正Cypher语法）
def save_to_neo4j(graph, triples):
    """将提取的实体和关系存入Neo4j，修复语法错误"""
    for subj, rel, obj in triples:
        # 创建主体实体（修正CASE语句格式）
        graph.query("""
            MERGE (s:__Entity__ {id: $subj})
            SET s.type = 
                CASE 
                WHEN $subj IN ['机器人工程', '数据科学与大数据技术', '人工智能'] THEN '专业'
                WHEN $subj ENDS WITH '课程' THEN '课程类别'
                WHEN $subj ENDS WITH '学分' THEN '学分要求'
                ELSE '课程'
                END
        """, {"subj": subj})
        
        # 创建客体实体（修正CASE语句格式）
        graph.query("""
            MERGE (o:__Entity__ {id: $obj})
            SET o.type = 
                CASE 
                WHEN $obj IN ['机器人工程', '数据科学与大数据技术', '人工智能'] THEN '专业'
                WHEN $obj ENDS WITH '课程' THEN '课程类别'
                WHEN $obj ENDS WITH '学分' THEN '学分要求'
                ELSE '课程'
                END
        """, {"obj": obj})
        
        # 创建关系
        graph.query("""
            MATCH (s:__Entity__ {id: $subj}), (o:__Entity__ {id: $obj})
            MERGE (s)-[r:RELATION {type: $rel}]->(o)
        """, {"subj": subj, "rel": rel, "obj": obj})

# 主函数
def main():
    # 目标PDF路径（替换为你的文件路径）
    pdf_path = r"E:\2023-13-人工智能学院-培养方案-印刷版-20230923-页面 (1).pdf"
    
    # 提取文本
    pdf_text = extract_text_from_pdf(pdf_path)
    print("已提取PDF文本，长度：", len(pdf_text))
    
    # 提取实体和关系
    triples = extract_entities_relations(pdf_text)
    print("提取到三元组数量：", len(triples))
    for t in triples[:5]:  # 打印前5条
        print(t)
    
    # 保存到Neo4j
    graph = get_neo4j_graph()
    save_to_neo4j(graph, triples)
    print("已成功保存到Neo4j")

if __name__ == "__main__":
    main()