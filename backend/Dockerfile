FROM python:3.12-slim

WORKDIR /app

# 依赖单独一层，便于缓存
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 应用代码 + 模型产物
COPY app/ ./app/
COPY ml/artifacts/ ./ml/artifacts/

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
