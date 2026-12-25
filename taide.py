from flask import Flask, request, jsonify
from flask_cors import CORS
from transformers import AutoModelForCausalLM, AutoTokenizer
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sentence_transformers import SentenceTransformer
import pdfplumber
import chromadb
import re
import os

app = Flask(__name__)
CORS(app, origins=[r"chrome-extension://[a-p]{32}$"])
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
collection = None

@app.route('/test', methods=['GET'])
def test():
    return "hello"

@app.route('/upload_pdf', methods=['POST'])
def upload_pdf():
    global collection
    pdf_file = request.files.get('pdf_file')    # 獲取上傳的 PDF 檔案
    if not pdf_file:
        return jsonify({'error': 'No file uploaded'}), 400
    
    if not pdf_file.filename.lower().endswith(".pdf"):
        return jsonify(error="Expected a PDF"), 400
    try:
        pdf_text = extract_text_from_pdf(pdf_file.stream)
    except Exception:
        app.logger.exception("PDF extraction failed")
        return jsonify(error="Cannot read PDF"), 400
    if not pdf_text.strip():
        return jsonify(error="No extractable text"), 422
    splitter = RecursiveCharacterTextSplitter(chunk_size=50, chunk_overlap=20)
    chunks = splitter.split_text(pdf_text)

    # 生成嵌入并保存到 Chroma
    embeddings = embeddings_model.encode(chunks)
    collection = add_embedding_to_chroma(embeddings, chunks)

    # 返回 JSON 响应
    return jsonify({'message': 'PDF uploaded and processed successfully'}), 200



@app.route('/chat', methods=['POST'])
def chat():
    user_input = request.form.get('user_input')  # 獲取使用者輸入

    if not user_input or not user_input.strip():
        return jsonify(response="未提供使用者輸入。"), 400
    if collection is None:
        return jsonify(response="請先上傳 PDF。"), 409
    try:
        count = collection.count()
        if count:
            vectors = embeddings_model.encode([user_input]).tolist()
            results = collection.query(query_embeddings=vectors, n_results=min(2, count))
            groups = results.get("documents") or []
            if groups and groups[0]:
                context = "\n\n".join(groups[0])
                return jsonify(response=TAIDEchat(
                    f"使用者提問: {user_input}\n根據以下內容回答問題：{context}"
                ))
        return jsonify(response="未找到相關資訊。")
    except Exception:
        app.logger.exception("Chat failed")
        return jsonify(error="無法回答問題。"), 500


# 用 TAIDE 模型生成回應
def TAIDEchat(sInput):
    device = "cuda"  # 如果你使用的是 CUDA，加速推理

    messages = [
        {"role": "system", "content": "你是一位助手"},
        {"role": "user", "content": sInput}
    ]

    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    model_inputs = tokenizer([text], return_tensors="pt").to(device)

    generated_ids = model.generate(
        model_inputs.input_ids,
        attention_mask=model_inputs['attention_mask'],
        max_new_tokens=256,
        pad_token_id=tokenizer.eos_token_id
    )

    generated_ids = [output_ids[len(input_ids):] for input_ids, output_ids in zip(model_inputs.input_ids, generated_ids)]
    response = tokenizer.batch_decode(generated_ids, skip_special_tokens=True)[0]
    print(response)
    
    return response

# PDF 提取文本
def extract_text_from_pdf(pdf_data):
    text = ""
    with pdfplumber.open(pdf_data) as pdf:
        for page in pdf.pages:
            text += (page.extract_text(x_tolerance=1, y_tolerance=1) or "") + "\n"
    
    # 清理空格、換行
    text = re.sub(r'\s+', ' ', text)
    return text

# 初始化 LLM 模型
model = AutoModelForCausalLM.from_pretrained("taide/TAIDE-LX-7B-Chat", load_in_4bit=True)
tokenizer = AutoTokenizer.from_pretrained("taide/TAIDE-LX-7B-Chat", use_fast=False)

# 初始化嵌入模型
embeddings_model = SentenceTransformer('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2')

# 添加嵌入到 Chroma DB
def add_embedding_to_chroma(embeddings, chunks):
    # 連接到 Chroma DB
    db_path = os.path.join("..", "Embedding_DB.db") # 請根據實際路徑進行調整
    chroma_client = chromadb.PersistentClient(path=db_path)
    print('Connected to Chroma')

    collection = chroma_client.get_or_create_collection(
        name="collection", embedding_function=None,
        metadata={"hnsw:space": "cosine"}
    )
    docs = collection.get(include=["documents"])
    seen = set(docs["documents"] or [])
    pairs = []
    for i, chunk in enumerate(chunks):
        if chunk not in seen:
            seen.add(chunk)
            pairs.append((chunk, embeddings[i].tolist()))
    if pairs:
        from uuid import uuid4
        collection.add(
            documents=[text for text, _ in pairs],
            embeddings=[vector for _, vector in pairs],
            ids=[str(uuid4()) for _ in pairs],
        )
    return collection



if __name__ == '__main__':
    app.run(port=5000)
