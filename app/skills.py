"""Skill names and the different ways people write them.

Used to read skills from resumes and job posts the same way,
so "LLMs" in a resume matches "Large Language Models" in a job.
"""
import re

SKILLS = {
    # AI
    "LLMs": ["llm", "llms", "large language model", "large language models", "llm apis", "llm api"],
    "Generative AI": ["generative ai", "genai", "gen ai"],
    "AI agents": ["ai agent", "ai agents", "agentic", "agentic ai", "multi-agent", "multi agent", "multi-agent systems", "agent orchestration"],
    "RAG": ["rag", "retrieval augmented generation", "retrieval-augmented generation", "graphrag"],
    "LangChain": ["langchain"], "LangGraph": ["langgraph"], "CrewAI": ["crewai"], "LlamaIndex": ["llamaindex"],
    "MCP": ["mcp", "model context protocol"], "Prompt engineering": ["prompt engineering", "prompting"],
    "Fine-tuning": ["fine-tuning", "fine tuning", "finetuning", "fine-tune", "lora", "qlora", "llm fine-tuning"],
    "Vector databases": ["vector database", "vector databases", "faiss", "pinecone", "chroma", "chromadb", "weaviate", "qdrant", "pgvector", "milvus"],
    "LLM evaluation": ["evals", "llm evaluation", "ragas", "llm-as-judge"],
    "Machine learning": ["machine learning", "ml", "ml algorithms"], "Deep learning": ["deep learning", "neural networks"],
    "NLP": ["nlp", "natural language processing"], "Computer vision": ["computer vision", "opencv", "image processing", "object detection"],
    "Speech AI": ["speech recognition", "text-to-speech", "tts", "stt", "asr"],
    "PyTorch": ["pytorch"], "TensorFlow": ["tensorflow", "keras"], "Hugging Face": ["hugging face", "huggingface", "transformers"],
    "scikit-learn": ["scikit-learn", "sklearn", "scikit learn"], "MLOps": ["mlops", "mlflow", "model serving", "kubeflow"],
    "Reinforcement learning": ["reinforcement learning", "rlhf"], "Medical imaging": ["medical imaging", "monai", "dicom"],
    "Healthcare AI": ["healthcare ai", "clinical ai", "health informatics", "fhir"],
    # Data
    "Python": ["python"], "SQL": ["sql", "mysql", "postgresql", "postgres"], "R": ["r programming", "rstudio"],
    "Pandas": ["pandas"], "NumPy": ["numpy"], "Statistics": ["statistics", "statistical modelling", "statistical modeling", "a/b testing"],
    "Data science": ["data science", "data scientist"], "Data analysis": ["data analysis", "data analytics", "exploratory data analysis"],
    "Data engineering": ["data engineering", "etl", "data pipelines", "data pipeline"],
    "Spark": ["spark", "pyspark"], "Databricks": ["databricks"], "Airflow": ["airflow"], "Kafka": ["kafka"], "Snowflake": ["snowflake"],
    "Power BI": ["power bi", "powerbi"], "Tableau": ["tableau"], "Excel": ["excel"],
    # Software
    "JavaScript": ["javascript"], "TypeScript": ["typescript"], "React": ["react", "reactjs", "react.js"], "Next.js": ["next.js", "nextjs"],
    "Angular": ["angular"], "Vue": ["vue", "vue.js"], "Node.js": ["node.js", "nodejs", "node js"], "HTML and CSS": ["html", "css", "tailwind"],
    "Java": ["java"], "Spring Boot": ["spring boot", "springboot"], "C++": ["c++"], "C#": ["c#", ".net", "asp.net"], "Go": ["golang"], "Rust": ["rust"],
    "PHP": ["php", "laravel"], "Kotlin": ["kotlin"], "Swift": ["swift", "swiftui"], "Flutter": ["flutter"], "React Native": ["react native"],
    "FastAPI": ["fastapi"], "Django": ["django"], "Flask": ["flask"], "Streamlit": ["streamlit"],
    "REST APIs": ["rest api", "rest apis", "restful", "restful apis", "api development", "apis"], "GraphQL": ["graphql"],
    "Backend engineering": ["backend", "back-end", "backend engineering", "backend development"],
    "Frontend engineering": ["frontend", "front-end", "frontend development"],
    "Full-stack development": ["full stack", "full-stack", "fullstack", "full stack development"],
    "Distributed systems": ["distributed systems", "microservices"], "System design": ["system design", "software architecture"],
    "MongoDB": ["mongodb"], "Redis": ["redis"], "Data structures": ["data structures", "dsa", "algorithms"],
    # Cloud
    "AWS": ["aws", "amazon web services", "sagemaker", "bedrock"], "Azure": ["azure", "azure openai", "azure ai foundry"],
    "Google Cloud": ["gcp", "google cloud", "vertex ai"], "Docker": ["docker"], "Kubernetes": ["kubernetes", "k8s"],
    "CI/CD": ["ci/cd", "github actions", "jenkins"], "Terraform": ["terraform"], "Git": ["git", "github"], "Linux": ["linux"],
    # Other work
    "Product management": ["product management", "product manager", "product roadmap"], "Project management": ["project management"],
    "UX design": ["ux design", "ui/ux", "product design", "figma", "user research"], "Technical writing": ["technical writing"],
    "Digital marketing": ["growth marketing", "digital marketing", "paid marketing", "seo"], "Sales": ["sales", "business development"],
    "Customer communication": ["stakeholder management", "client communication", "customer-facing", "customer facing"],
    "Forward deployed engineering": ["forward deployed", "forward-deployed", "forward deployed engineering"],
    "Test automation": ["selenium", "test automation", "playwright", "cypress"], "Cybersecurity": ["cybersecurity", "penetration testing"],
}

_name_of = {alias: name for name, aliases in SKILLS.items() for alias in aliases + [name.lower()]}
# Longest first, so "react native" is read before "react".
_pattern = re.compile(
    r"(?<![\w+#.])(" + "|".join(re.escape(a) for a in sorted(_name_of, key=len, reverse=True)) + r")(?![\w+#])", re.I
)
_pattern_go = re.compile(r"\bGo\b(?=[,/)]|\s+(?:and|or)\s+(?:Python|Rust|Java))")


def find_skills(text: str) -> list[str]:
    """Every known skill named in a text, in order, without repeats."""
    names = [_name_of[m.group(1).lower()] for m in _pattern.finditer(text)]
    if _pattern_go.search(text):  # "Go" is also an ordinary word, so it needs a list around it
        names.append("Go")
    return list(dict.fromkeys(names))


# Knowing the first means knowing the ones after it. LangGraph is a tool for building agents, for example.
IMPLIES = {
    "LangGraph": ["AI agents", "LLMs", "Generative AI"], "CrewAI": ["AI agents", "LLMs", "Generative AI"],
    "LangChain": ["LLMs", "Generative AI"], "RAG": ["LLMs", "Generative AI"], "AI agents": ["LLMs", "Generative AI"],
    "LLMs": ["Generative AI"], "PyTorch": ["Deep learning", "Machine learning"], "TensorFlow": ["Deep learning", "Machine learning"],
    "Deep learning": ["Machine learning"], "Computer vision": ["Machine learning"], "NLP": ["Machine learning"],
    "scikit-learn": ["Machine learning"], "Pandas": ["Data analysis"], "FastAPI": ["REST APIs", "Backend engineering"],
    "Django": ["Backend engineering"], "Spring Boot": ["Java", "Backend engineering"], "Next.js": ["React", "JavaScript"],
    "React": ["JavaScript", "Frontend engineering"], "TypeScript": ["JavaScript"],
}


def with_implied(skills: list[str]) -> set[str]:
    """The skills plus the ones they imply, in lower case for matching."""
    return {name.lower() for s in skills for name in [s, *IMPLIES.get(s, [])]}


def standard_name(skill: str) -> str:
    """The one name we use for a skill. Unknown skills are kept as written."""
    return _name_of.get(skill.strip().lower(), skill.strip())
