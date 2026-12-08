import { request as httpRequest } from "node:http";

export const name = "dsh-trialguild-proxy";
export const inject = ["webServer"];

const TARGET_HOST = "127.0.0.1";
const TARGET_PORT = 3000;

// 反向代理：把 DSH webserver(3080) 的 /medagent/* 转发到 Next.js(3000)
function proxy(req, res) {
  const headers = { ...req.headers };
  headers.host = `${TARGET_HOST}:${TARGET_PORT}`;
  // 去掉 hop-by-hop 头，避免污染上游
  delete headers.connection;
  delete headers["keep-alive"];
  delete headers["proxy-connection"];
  delete headers["transfer-encoding"];
  delete headers.upgrade;

  const upstream = httpRequest(
    {
      host: TARGET_HOST,
      port: TARGET_PORT,
      path: req.url, // 完整路径，含 /medagent 前缀
      method: req.method,
      headers,
    },
    (upRes) => {
      res.writeHead(upRes.statusCode ?? 200, upRes.headers);
      upRes.pipe(res);
    },
  );

  upstream.on("error", (err) => {
    if (!res.headersSent) {
      res.writeHead(502, { "content-type": "text/plain; charset=utf-8" });
    }
    res.end(`medagent proxy error: ${err.message}`);
  });

  req.pipe(upstream);
}

export function apply(ctx) {
  ctx.effect(() => {
    return ctx.webServer.register({
      kind: "prefix",
      path: "/medagent",
      handler: proxy,
    });
  }, "dsh-trialguild-proxy: /medagent reverse proxy");
}
