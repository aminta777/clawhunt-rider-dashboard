# 管理驾驶舱（任务 4/5 MVP）前端

React 18 + Vite 5 + Ant Design 5（均为 MIT 协议），仅用 `fetch` 调用后端，无 axios，
并发曲线为手写 SVG（未引入图表库）。

## 运行

```bash
cp .env.example .env   # 按需修改 VITE_API_BASE_URL / VITE_STAFF_TOKEN
npm install
npm run dev            # http://localhost:5173
npm run build          # 产物在 dist/
npm run preview        # http://localhost:4173
```

## API

- 后端地址：`VITE_API_BASE_URL`，默认 `http://localhost:8000`（绝对地址，**不走 dev proxy**，
  因此 `vite preview` 与 Docker 镜像同样可用）。
- 每个请求带 `Authorization: Bearer <VITE_STAFF_TOKEN>`（默认 `demo-staff-token`）。
- 后端错误体 `{"code": "...", "message": "..."}`：非 2xx 时在页面顶部以 Alert + message
  展示 `message`，不崩溃。
- 接口只返回聚合指标，不含个人信息；页面只展示 API 返回的内容。

## Docker

```bash
docker build -t clawhunt-dashboard . \
  --build-arg VITE_API_BASE_URL=http://localhost:8000
docker run -p 8080:80 clawhunt-dashboard
```

注意：`VITE_*` 在构建时固化进产物，换后端地址需重新构建。
